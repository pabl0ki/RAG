"""Фасад локального поиска, индексации, ответов и трассировки."""

from __future__ import annotations

import json
from time import perf_counter

from backend import config
from backend.modules import generator, ingest, retriever, tracer, viewer
from backend.modules.models import model_version, terms
from backend.modules.reranker import rerank
from datetime import date
from typing import Any

from backend.config import CORPUS_VER, ingest_cfg_hash
from backend.core.database import IndexDatabase, TraceDatabase
from backend.core.hashing import hash_file
from backend.core.text_utils import clean_chunk_text
from backend.schemas import (
    ChunkRecord,
    DocumentRecord,
    RAGAnswer,
    SearchQuery,
    SearchResult,
    TraceChunkRecord,
    TraceRecord,
    TraceStatus,
    new_chunk_id,
    new_trace_id,
)


class RAGBackend:
    """Фасад бэкенда: точка входа для всех операций."""

    def __init__(self, index_path=config.INDEX_DB_PATH, trace_path=config.TRACES_DB_PATH):
        self.index_db = IndexDatabase(index_path)
        self.trace_db = TraceDatabase(trace_path)
        self._initialized = False

    def initialize(self) -> None:
        self.index_db.connect()
        self.trace_db.connect()
        self._initialized = True

    def shutdown(self) -> None:
        self.index_db.close()
        self.trace_db.close()
        self._initialized = False

    def _require_init(self) -> None:
        if not self._initialized or self.index_db is None or self.trace_db is None:
            raise RuntimeError("Backend не инициализирован. Вызовите initialize().")

    # ------------------------------------------------------------------
    # Корпус / реестр
    # ------------------------------------------------------------------
    def register_document(
        self,
        *,
        doc_id: str,
        title: str,
        topic: str,
        source_org: str,
        file_path: str,
        pub_date: str,
        edition: str,
        status: str,
        eff_from: str,
        eff_to: str | None,
        file_sha256: str | None = None,
    ) -> DocumentRecord:
        """Регистрирует документ в реестре (таблица documents)."""
        self._require_init()
        assert self.index_db is not None
        if file_sha256 is None:
            file_sha256 = hash_file(file_path)

        doc = DocumentRecord(
            doc_id=doc_id,
            title=title,
            topic=topic,
            source_org=source_org,
            file_path=file_path,
            pub_date=pub_date,
            edition=edition,
            status=status,
            eff_from=eff_from,
            eff_to=eff_to,  # None хранится как NULL в SQLite
            file_sha256=file_sha256,
            ingest_cfg_hash=ingest_cfg_hash(),
            corpus_ver=CORPUS_VER,
        )
        self.index_db.upsert_document(doc)
        return doc

    def list_documents(self, corpus_ver: str | None = None) -> list[dict[str, Any]]:
        self._require_init()
        assert self.index_db is not None
        return self.index_db.list_documents(corpus_ver)

    # ------------------------------------------------------------------
    # Чанки
    # ------------------------------------------------------------------
    def add_chunk(
        self,
        *,
        doc_id: str,
        edition: str,
        chunk_text: str,
        quote_text: str | None = None,
        section_ref: str | None = None,
        page_num: int | None = None,
        embedding_idx: int,
        index_in_doc: int,
    ) -> ChunkRecord:
        """Добавляет чанк с нормализацией текста (NFR-3 — содержимое как данные)."""
        self._require_init()
        assert self.index_db is not None

        cleaned = clean_chunk_text(chunk_text)
        quote = quote_text or chunk_text[:200]

        chunk = ChunkRecord(
            chunk_id=new_chunk_id(doc_id, section_ref, index_in_doc),
            doc_id=doc_id,
            edition=edition,
            section_ref=section_ref,
            page_num=page_num,
            quote_text=quote,
            chunk_text=cleaned,
            embedding_idx=embedding_idx,
        )
        self.index_db.insert_chunk(chunk)
        return chunk

    def get_chunk(self, chunk_id: str) -> dict[str, Any] | None:
        self._require_init()
        assert self.index_db is not None
        return self.index_db.get_chunk(chunk_id)

    # ------------------------------------------------------------------
    # Индексация, поиск и обработка запроса
    # ------------------------------------------------------------------
    def ingest(self, registry_path=config.REGISTRY_CSV, corpus_dir=config.CORPUS_DIR, *, force=False):
        self._require_init()
        return ingest.ingest_corpus(registry_path, corpus_dir, database=self.index_db, force=force)

    def _applicable(self, query, day):
        docs = retriever.filter_editions_by_date(self.index_db.list_documents(query.corpus_ver), day)
        words = set(terms(query.question))
        named = [doc for doc in docs if doc["doc_id"].casefold() in query.question.casefold().split()
                 or (len(title := set(terms(doc["title"]))) >= 2 and title <= words)]
        return named or docs

    def _retrieve(self, query, doc_ids):
        hybrid = retriever.hybrid_search(query.model_copy(update={"top_k": config.HYBRID_TOP_K}),
                                         database=self.index_db, doc_ids=doc_ids)
        titles = {d["doc_id"]: d["title"] for d in self.list_documents() if d["doc_id"] in doc_ids}
        return rerank(query.question, hybrid, len(hybrid), titles=titles)

    def search(self, query: SearchQuery) -> list[SearchResult]:
        self._require_init()
        docs = self._applicable(query, query.check_date or date.today().isoformat())
        return self._retrieve(query, [d["doc_id"] for d in docs])[:query.top_k]

    def ask(self, query: SearchQuery) -> RAGAnswer:
        self._require_init()
        started = perf_counter()
        day = query.check_date or date.today().isoformat()
        conn = self.index_db.connect()
        conn.execute("BEGIN")
        try:
            meta = dict(conn.execute("SELECT key,value FROM index_metadata"))
            version = meta.get("version", config.CORPUS_VER)
            docs = self._applicable(query, day)
            selected = {d["doc_id"]: d for d in docs}
            cfg = dict(profile=config.MODEL_PROFILE, embedder=meta.get("embedder"),
                       reranker=config.RERANKER_MODEL if config.MODEL_PROFILE == "neural" else model_version("rank"),
                       top_k=query.top_k, bm25_k=config.BM25_TOP_K, vector_k=config.VECTOR_TOP_K,
                       hybrid_k=config.HYBRID_TOP_K, threshold=config.RERANK_SCORE_THRESHOLD,
                       chunk_size=config.CHUNK_SIZE, overlap=config.CHUNK_OVERLAP, rrf_k=60)
            trace = tracer.start_trace(query.question, day, version, filters={"doc_ids": list(selected),
                                       "corpus_ver": query.corpus_ver}, cfg=cfg, database=self.trace_db)
            try:
                if config.MODEL_PROFILE == "neural":
                    cfg["reranker"] = model_version("rank")
                    with self.trace_db.transaction() as log:
                        log.execute("UPDATE query_traces SET cfg_json=? WHERE trace_id=?",
                                    (json.dumps(cfg, ensure_ascii=False), trace.trace_id))
                if not meta:
                    raise ValueError("Индекс не подготовлен. Выполните индексацию корпуса.")
                ranked = self._retrieve(query, list(selected))
                chunks = []
                for item in ranked:
                    self.trace_db.insert_trace_chunk(TraceChunkRecord(trace_id=trace.trace_id, **item.model_dump()))
                    chunks.append({**selected[item.doc_id], **item.model_dump()})
                answer = generator.generate_answer(query.question, chunks[:query.top_k], trace.trace_id,
                                                   database=self.trace_db, index=self.index_db)
            except Exception as exc:
                answer = RAGAnswer(answer=f"Ошибка обработки: {exc}", status=TraceStatus.ERROR,
                                   trace_id=trace.trace_id, check_date=day, corpus_ver=version)
            tracer.finish_trace(trace.trace_id, answer.status, database=self.trace_db, answer=answer,
                                elapsed_ms=round((perf_counter() - started) * 1000),
                                used=[c.chunk_id for c in answer.citations])
            return answer
        finally:
            conn.rollback()

    def get_fragment(self, doc_id, section_ref=None, page_num=None, *, chunk_id=None):
        self._require_init()
        return viewer.get_fragment(doc_id, section_ref, page_num, chunk_id=chunk_id, database=self.index_db)

    def create_trace(
        self,
        *,
        question: str,
        check_date: str,
        corpus_ver: str,
        status: TraceStatus,
        duration_ms: int,
        filters: dict[str, Any],
        cfg: dict[str, Any],
    ) -> TraceRecord:
        """Создаёт запись трассировки запроса (FR-9)."""
        self._require_init()
        assert self.trace_db is not None

        trace = TraceRecord(
            trace_id=new_trace_id(),
            question=question,
            check_date=check_date,
            corpus_ver=corpus_ver,
            status=status,
            duration_ms=duration_ms,
            filters_json=json.dumps(filters, ensure_ascii=False),
            cfg_json=json.dumps(cfg, ensure_ascii=False),
        )
        self.trace_db.insert_trace(trace)
        return trace

    def add_trace_chunk(
        self,
        *,
        trace_id: str,
        chunk_id: str,
        doc_id: str,
        edition: str,
        bm25_score: float | None = None,
        vec_score: float | None = None,
        rrf_score: float | None = None,
        rerank_score: float | None = None,
        used_in_ans: bool = False,
    ) -> TraceChunkRecord:
        self._require_init()
        assert self.trace_db is not None

        tc = TraceChunkRecord(
            trace_id=trace_id,
            chunk_id=chunk_id,
            doc_id=doc_id,
            edition=edition,
            bm25_score=bm25_score,
            vec_score=vec_score,
            rrf_score=rrf_score,
            rerank_score=rerank_score,
            used_in_ans=used_in_ans,
        )
        self.trace_db.insert_trace_chunk(tc)
        return tc

    def get_trace(self, trace_id: str) -> dict[str, Any] | None:
        self._require_init()
        assert self.trace_db is not None
        return self.trace_db.get_trace(trace_id)

    def get_trace_chunks(self, trace_id: str) -> list[dict[str, Any]]:
        self._require_init()
        assert self.trace_db is not None
        return self.trace_db.list_trace_chunks(trace_id)

    # ------------------------------------------------------------------
    # Восстановление ответа по трассировке
    # ------------------------------------------------------------------
    def build_answer(self, trace_id: str, question: str) -> RAGAnswer:
        """Возвращает сохранённый ответ либо собирает его для прежней трассировки."""
        self._require_init()
        assert self.trace_db is not None
        assert self.index_db is not None

        trace = self.trace_db.get_trace(trace_id)
        if not trace:
            raise ValueError(f"Трассировка не найдена: {trace_id}")

        if trace["question"] != question:
            raise ValueError("Вопрос не соответствует трассировке")
        row = self.trace_db.connect().execute("SELECT answer_json FROM trace_answers WHERE trace_id=?",
                                              (trace_id,)).fetchone()
        if row:
            return RAGAnswer.model_validate_json(row[0])
        chunks = []
        for link in self.get_trace_chunks(trace_id):
            chunk = self.get_chunk(link["chunk_id"])
            doc = self.index_db.get_document(link["doc_id"])
            if chunk and doc and doc["corpus_ver"] == trace["corpus_ver"]:
                chunks.append({**doc, **chunk, **link})
        return generator.generate_answer(question, chunks, trace_id, database=self.trace_db, index=self.index_db)


# Единственный экземпляр фасада (Singleton-подобный)
rag_backend = RAGBackend()
