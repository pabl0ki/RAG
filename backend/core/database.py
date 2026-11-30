"""Работа с SQLite: инициализация схемы, CRUD, атомарная пересборка индекса (этап 2).

Реализует NFR-6:
  * реестр, чанки и индексы соответствуют одной версии корпуса (corpus_ver);
  * незавершённая пересборка не подменяет рабочий индекс (запись во временный файл + замена);
  * обработка ошибок отдельных файлов не останавливает индексацию всего корпуса.
"""

from __future__ import annotations

import os
import re
import tempfile
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Any, Iterator

from backend.config import (
    INDEX_DB_PATH,
    SCHEMA_SQL_PATH,
    TRACES_DB_PATH,
)
from backend.schemas import (
    ChunkRecord,
    DocumentRecord,
    TraceChunkRecord,
    TraceRecord,
    TraceStatus,
)


class IndexDatabase:
    """Обёртка над SQLite для индекса (documents, chunks, chunks_fts)."""

    def __init__(self, db_path: Path = INDEX_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: sqlite3.Connection | None = None

    # ------------------------------------------------------------------
    # Подключение / инициализация
    # ------------------------------------------------------------------
    def connect(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(str(self.db_path))
            self._conn.execute("PRAGMA foreign_keys = ON")
            self._conn.row_factory = sqlite3.Row
            self._init_schema()
        return self._conn

    def _init_schema(self) -> None:
        conn = self.connect()
        schema_sql = SCHEMA_SQL_PATH.read_text(encoding="utf-8")
        # executescript корректно обрабатывает триггеры с BEGIN...END и ;
        conn.executescript(schema_sql)
        conn.commit()

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        conn = self.connect()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    # ------------------------------------------------------------------
    # CRUD: documents
    # ------------------------------------------------------------------
    def upsert_document(self, doc: DocumentRecord) -> None:
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO documents (
                    doc_id, title, topic, source_org, file_path, pub_date,
                    edition, status, eff_from, eff_to, file_sha256,
                    ingest_cfg_hash, corpus_ver, indexed_at
                ) VALUES (:doc_id, :title, :topic, :source_org, :file_path, :pub_date,
                          :edition, :status, :eff_from, :eff_to, :file_sha256,
                          :ingest_cfg_hash, :corpus_ver, :indexed_at)
                ON CONFLICT(doc_id) DO UPDATE SET
                    title=excluded.title,
                    topic=excluded.topic,
                    source_org=excluded.source_org,
                    file_path=excluded.file_path,
                    pub_date=excluded.pub_date,
                    edition=excluded.edition,
                    status=excluded.status,
                    eff_from=excluded.eff_from,
                    eff_to=excluded.eff_to,
                    file_sha256=excluded.file_sha256,
                    ingest_cfg_hash=excluded.ingest_cfg_hash,
                    corpus_ver=excluded.corpus_ver,
                    indexed_at=excluded.indexed_at
                """,
                doc.model_dump(),
            )

    def get_document(self, doc_id: str) -> dict[str, Any] | None:
        conn = self.connect()
        row = conn.execute(
            "SELECT * FROM documents WHERE doc_id = ?", (doc_id,)
        ).fetchone()
        return dict(row) if row else None

    def list_documents(self, corpus_ver: str | None = None) -> list[dict[str, Any]]:
        conn = self.connect()
        if corpus_ver:
            rows = conn.execute(
                "SELECT * FROM documents WHERE corpus_ver = ? ORDER BY title", (corpus_ver,)
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM documents ORDER BY title").fetchall()
        return [dict(r) for r in rows]

    def delete_document(self, doc_id: str) -> None:
        with self.transaction() as conn:
            conn.execute("DELETE FROM chunks WHERE doc_id = ?", (doc_id,))
            conn.execute("DELETE FROM documents WHERE doc_id = ?", (doc_id,))

    # ------------------------------------------------------------------
    # CRUD: chunks
    # ------------------------------------------------------------------
    def insert_chunk(self, chunk: ChunkRecord) -> None:
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO chunks (
                    chunk_id, doc_id, edition, section_ref, page_num,
                    quote_text, chunk_text, embedding_idx
                ) VALUES (:chunk_id, :doc_id, :edition, :section_ref, :page_num,
                          :quote_text, :chunk_text, :embedding_idx)
                ON CONFLICT(chunk_id) DO UPDATE SET doc_id=excluded.doc_id,
                    edition=excluded.edition, section_ref=excluded.section_ref,
                    page_num=excluded.page_num, quote_text=excluded.quote_text,
                    chunk_text=excluded.chunk_text, embedding_idx=excluded.embedding_idx
                """,
                chunk.model_dump(),
            )

    def get_chunk(self, chunk_id: str) -> dict[str, Any] | None:
        conn = self.connect()
        row = conn.execute(
            "SELECT * FROM chunks WHERE chunk_id = ?", (chunk_id,)
        ).fetchone()
        return dict(row) if row else None

    def list_chunks_by_doc(self, doc_id: str) -> list[dict[str, Any]]:
        conn = self.connect()
        rows = conn.execute(
            "SELECT * FROM chunks WHERE doc_id = ? ORDER BY embedding_idx", (doc_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    def delete_chunks_by_doc(self, doc_id: str) -> None:
        with self.transaction() as conn:
            conn.execute("DELETE FROM chunks WHERE doc_id = ?", (doc_id,))

    # ------------------------------------------------------------------
    # Гибридный поиск (FTS5 + векторный) — stub для этапа 4, сигнатура этапа 2
    # ------------------------------------------------------------------
    def search_fts5(
        self,
        query: str,
        edition_filter: str | None = None,
        check_date: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """Лексический поиск по FTS5 с фильтрацией по редакции/дате.

        Реализация полноценного гибридного поиска — этап 4.
        Здесь — подготовленная база с фильтрацией по документам.
        """
        conn = self.connect()
        sql = """
            SELECT c.chunk_id, c.doc_id, c.edition, c.section_ref, c.page_num,
                   c.quote_text, c.chunk_text, c.embedding_idx,
                   bm25(chunks_fts) AS bm25_score
            FROM chunks_fts
            JOIN chunks c ON c.embedding_idx = chunks_fts.rowid
            JOIN documents d ON d.doc_id = c.doc_id
            WHERE chunks_fts MATCH ?
        """
        tokens = re.findall(r"[^\W_]+", query, re.UNICODE)
        if not tokens:
            return []
        params: list[Any] = ["chunk_text : (" + " OR ".join(f'"{t}"' for t in tokens) + ")"]

        if edition_filter:
            sql += " AND c.edition = ?"
            params.append(edition_filter)

        # Фильтрация по дате проверки: редакция должна быть действительна на check_date
        if check_date:
            sql += """
                AND date(d.eff_from) <= date(?)
                AND (d.eff_to IS NULL OR date(d.eff_to) >= date(?))
            """
            params.extend([check_date, check_date])

        sql += " ORDER BY bm25_score LIMIT ?"
        params.append(limit)

        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Атомарная пересборка индекса (NFR-6)
    # ------------------------------------------------------------------
    def atomic_replace_index(self, new_db_path: Path) -> None:
        """Атомарно заменяет рабочий индекс новым (запись во временный файл + os.replace).

        Если пересборка прервана, рабочий индекс остаётся нетронутым.
        """
        new_db_path = Path(new_db_path)
        if not new_db_path.exists():
            raise FileNotFoundError(f"Новый индекс не найден: {new_db_path}")

        with closing(sqlite3.connect(new_db_path)) as candidate:
            if candidate.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("Повреждённый индекс")
            candidate.execute("SELECT embedding_idx FROM chunks LIMIT 1")
            candidate.execute("SELECT corpus_ver FROM documents LIMIT 1")
            candidate.execute("SELECT rowid FROM chunks_fts LIMIT 1")
            if candidate.execute("PRAGMA foreign_key_check").fetchone():
                raise ValueError("Нарушена связность индекса")
        self.close()
        os.replace(new_db_path, self.db_path)

    def begin_rebuild(self) -> Path:
        """Каждая сборка получает собственный файл на том же томе, что и индекс."""
        with tempfile.NamedTemporaryFile(dir=self.db_path.parent, suffix=".db", delete=False) as f:
            path = Path(f.name)
        tmp = IndexDatabase(path)
        try:
            tmp.connect()
        finally:
            tmp.close()
        return path

    def commit_rebuild(self, tmp_db_path: Path) -> None:
        """Завершает пересборку: атомарно заменяет рабочий индекс."""
        self.atomic_replace_index(tmp_db_path)


class TraceDatabase:
    """Обёртка над SQLite для журнала трассировок (query_traces, trace_chunks)."""

    def __init__(self, db_path: Path = TRACES_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: sqlite3.Connection | None = None

    def connect(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(str(self.db_path))
            self._conn.execute("PRAGMA foreign_keys = ON")
            self._conn.row_factory = sqlite3.Row
            self._init_schema()
        return self._conn

    def _init_schema(self) -> None:
        conn = self.connect()
        schema_sql = SCHEMA_SQL_PATH.read_text(encoding="utf-8")
        # executescript корректно обрабатывает триггеры с BEGIN...END и ;
        conn.executescript(schema_sql)
        conn.commit()

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        conn = self.connect()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    # ------------------------------------------------------------------
    # CRUD: query_traces / trace_chunks
    # ------------------------------------------------------------------
    def insert_trace(self, trace: TraceRecord) -> None:
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO query_traces (
                    trace_id, question, check_date, corpus_ver, status,
                    duration_ms, filters_json, cfg_json, created_at
                ) VALUES (:trace_id, :question, :check_date, :corpus_ver, :status,
                          :duration_ms, :filters_json, :cfg_json, :created_at)
                """,
                trace.model_dump(),
            )

    def update_trace_status(self, trace_id: str, status: TraceStatus) -> None:
        with self.transaction() as conn:
            conn.execute(
                "UPDATE query_traces SET status = ? WHERE trace_id = ?",
                (status.value, trace_id),
            )

    def insert_trace_chunk(self, tc: TraceChunkRecord) -> None:
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO trace_chunks (
                    trace_id, chunk_id, doc_id, edition,
                    bm25_score, vec_score, rrf_score, rerank_score, used_in_ans
                ) VALUES (:trace_id, :chunk_id, :doc_id, :edition,
                          :bm25_score, :vec_score, :rrf_score, :rerank_score, :used_in_ans)
                """,
                tc.model_dump(),
            )

    def get_trace(self, trace_id: str) -> dict[str, Any] | None:
        conn = self.connect()
        row = conn.execute(
            "SELECT * FROM query_traces WHERE trace_id = ?", (trace_id,)
        ).fetchone()
        return dict(row) if row else None

    def list_traces(self, limit: int = 50) -> list[dict[str, Any]]:
        conn = self.connect()
        rows = conn.execute(
            "SELECT * FROM query_traces ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

    def list_trace_chunks(self, trace_id: str) -> list[dict[str, Any]]:
        conn = self.connect()
        rows = conn.execute(
            "SELECT * FROM trace_chunks WHERE trace_id = ? ORDER BY id",
            (trace_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def mark_chunk_used_in_answer(self, trace_id: str, chunk_id: str) -> None:
        with self.transaction() as conn:
            conn.execute(
                "UPDATE trace_chunks SET used_in_ans = 1 WHERE trace_id = ? AND chunk_id = ?",
                (trace_id, chunk_id),
            )


# ------------------------------------------------------------------
# Фабричные экземпляры (одно подключение на экземпляр класса)
# ------------------------------------------------------------------
index_db = IndexDatabase()
trace_db = TraceDatabase()


def init_databases() -> tuple[IndexDatabase, TraceDatabase]:
    """Инициализирует обе базы данных (вызывается при старте приложения)."""
    index_db.connect()
    trace_db.connect()
    return index_db, trace_db


def close_databases() -> None:
    index_db.close()
    trace_db.close()
