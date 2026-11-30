"""Единый фасад/АPI бэкенда для фронтенда и CLI (этап 2).

Объединяет модули: загрузка, индексация, поиск, reranker, генерация ответа,
трассировка. На этом этапе реализованы базовые операции: инициализация БД,
регистрация документа, чанка, создание и чтение трассировки.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from backend.config import CORPUS_VER, ensure_dirs, ingest_cfg_hash
from backend.core.database import IndexDatabase, TraceDatabase, close_databases, init_databases
from backend.core.hashing import hash_file, hash_config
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
    now_iso,
)


class RAGBackend:
    """Фасад бэкенда: точка входа для всех операций."""

    def __init__(self) -> None:
        self.index_db: IndexDatabase | None = None
        self.trace_db: TraceDatabase | None = None
        self._initialized = False

    # ------------------------------------------------------------------
    # Жизненный цикл
    # ------------------------------------------------------------------
    def initialize(self) -> None:
        """Инициализирует директории и базы данных."""
        ensure_dirs()
        self.index_db, self.trace_db = init_databases()
        self._initialized = True

    def shutdown(self) -> None:
        close_databases()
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
        quote = quote_text or cleaned[:200]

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
    # Поиск (stub — полноценная реализация на этапе 4)
    # ------------------------------------------------------------------
    def search(self, query: SearchQuery) -> list[SearchResult]:
        """Гибридный поиск (FTS5 + векторный) по применимым редакциям.

        На этапе 2 доступен только лексический поиск по FTS5.
        Векторный поиск и RRF — этап 4.
        """
        self._require_init()
        assert self.index_db is not None

        check_date = query.check_date or now_iso()
        rows = self.index_db.search_fts5(
            query=query.question,
            edition_filter=None,
            check_date=check_date,
            limit=query.top_k,
        )

        results: list[SearchResult] = []
        for r in rows:
            results.append(
                SearchResult(
                    chunk_id=r["chunk_id"],
                    doc_id=r["doc_id"],
                    edition=r["edition"],
                    section_ref=r["section_ref"],
                    page_num=r["page_num"],
                    quote_text=r["quote_text"],
                    chunk_text=r["chunk_text"],
                    bm25_score=r.get("bm25_score"),
                )
            )
        return results

    # ------------------------------------------------------------------
    # Трассировка
    # ------------------------------------------------------------------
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
    # Формирование ответа (stub — этап 5)
    # ------------------------------------------------------------------
    def build_answer(self, trace_id: str, question: str) -> RAGAnswer:
        """Формирует ответ по трассировке.

        На этапе 2 возвращает заготовку с данными из трассировки.
        Полноценная генерация — этап 5.
        """
        self._require_init()
        assert self.trace_db is not None
        assert self.index_db is not None

        trace = self.trace_db.get_trace(trace_id)
        if not trace:
            raise ValueError(f"Трассировка не найдена: {trace_id}")

        chunks = self.trace_db.list_trace_chunks(trace_id)
        citations = []
        for tc in chunks:
            chunk = self.index_db.get_chunk(tc["chunk_id"])
            if chunk:
                doc = self.index_db.get_document(chunk["doc_id"])
                citations.append(
                    {
                        "doc_id": chunk["doc_id"],
                        "title": doc["title"] if doc else "",
                        "edition": chunk["edition"],
                        "section_ref": chunk["section_ref"],
                        "page_num": chunk["page_num"],
                        "quote_text": chunk["quote_text"],
                        "file_path": doc["file_path"] if doc else "",
                    }
                )

        return RAGAnswer(
            answer=f"Ответ по запросу: {question} (формирование ответа — этап 5)",
            status=TraceStatus(trace["status"]),
            citations=citations,
            trace_id=trace_id,
            check_date=trace["check_date"],
            corpus_ver=trace["corpus_ver"],
        )


# Единственный экземпляр фасада (Singleton-подобный)
rag_backend = RAGBackend()
