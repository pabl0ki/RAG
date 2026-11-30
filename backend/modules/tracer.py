"""Модуль трассировки запросов (этап 6 — скелет).

Назначение: записывать и читать журналы трассировки (вопрос, дата, версия корпуса,
фильтры, ID фрагментов, оценки, длительность, статус, версии моделей).

Интерфейс для реализации:
    start_trace(...) -> TraceRecord
    log_trace_chunk(trace_id, chunk_id, ...) -> None
    finish_trace(trace_id, status) -> None
    get_trace(trace_id) -> dict | None
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class TraceStatus(str, Enum):
    READY = "ready"
    NEEDS_CLARIFICATION = "needs_clarification"
    NO_GROUNDS = "no_grounds"
    CONFLICT = "conflict"
    ERROR = "error"


@dataclass
class TraceRecord:
    trace_id: str
    question: str
    check_date: str
    corpus_ver: str
    status: TraceStatus
    duration_ms: int
    filters_json: str
    cfg_json: str
    created_at: str = field(default_factory=lambda: __import__("datetime").datetime.utcnow().isoformat())


@dataclass
class TraceChunkLink:
    trace_id: str
    chunk_id: str
    doc_id: str
    edition: str
    bm25_score: float | None = None
    vec_score: float | None = None
    rrf_score: float | None = None
    rerank_score: float | None = None
    used_in_ans: bool = False


def start_trace(
    question: str,
    check_date: str,
    corpus_ver: str,
    status: TraceStatus,
    duration_ms: int,
    filters: dict[str, Any],
    cfg: dict[str, Any],
) -> TraceRecord:
    """Создать запись трассировки (FR-9)."""
    raise NotImplementedError("Реализация на этапе 6")


def log_trace_chunk(link: TraceChunkLink) -> None:
    """Записать связь трассировки с найденным фрагментом."""
    raise NotImplementedError("Реализация на этапе 6")


def finish_trace(trace_id: str, status: TraceStatus) -> None:
    """Обновить статус трассировки после завершения обработки."""
    raise NotImplementedError("Реализация на этапе 6")


def get_trace(trace_id: str) -> dict | None:
    """Получить запись трассировки по ID."""
    raise NotImplementedError("Реализация на этапе 6")


def get_trace_chunks(trace_id: str) -> list[dict]:
    """Получить все фрагменты, связанные с трассировкой."""
    raise NotImplementedError("Реализация на этапе 6")
