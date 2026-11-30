"""Контракты данных для взаимодействия между модулями бэкенда (этап 2).

Описывает структуры: реестр документов, чанки, поисковый запрос,
результат поиска, трассировку, статусы ответов.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator


# ---------------------------------------------------------------------------
# Статусы обработки запроса (соответствуют NFR-8, query_traces.status)
# ---------------------------------------------------------------------------
class TraceStatus(str, Enum):
    PROCESSING = "processing"
    READY = "ready"               # готовый ответ с цитатами
    NEEDS_CLARIFICATION = "needs_clarification"  # требуется уточнение
    NO_GROUNDS = "no_grounds"     # недостаточно оснований в корпусе
    CONFLICT = "conflict"         # расхождение источников
    ERROR = "error"               # техническая ошибка


# ---------------------------------------------------------------------------
# Реестр документов (таблица documents)
# ---------------------------------------------------------------------------
class DocumentRecord(BaseModel):
    doc_id: str = Field(..., description="Уникальный идентификатор документа/редакции")
    title: str = Field(..., description="Название документа")
    topic: str = Field(..., description="Тема (риск ликвидности, процентный риск и т.д.)")
    source_org: str = Field(..., description="Источник публикации")
    file_path: str = Field(..., description="Относительный путь к локальной копии")
    pub_date: str = Field(..., description="Дата публикации (ISO-8601)")
    edition: str = Field(..., description="Номер или обозначение редакции")
    status: str = Field(..., description="Статус редакции: действующая / утратила силу / не вступила в силу")
    eff_from: str = Field(..., description="Дата вступления редакции в силу (ISO-8601)")
    eff_to: str | None = Field(None, description="Дата окончания действия (ISO-8601), NULL если бессрочная")
    file_sha256: str = Field(..., description="SHA-256 содержимого файла")
    ingest_cfg_hash: str = Field(..., description="Хеш настроек чанкинга и версии embedder-а")
    corpus_ver: str = Field(..., description="Версия корпуса")
    indexed_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


# ---------------------------------------------------------------------------
# Текстовый фрагмент (таблица chunks)
# ---------------------------------------------------------------------------
class ChunkRecord(BaseModel):
    chunk_id: str = Field(..., description="Уникальный идентификатор фрагмента")
    doc_id: str = Field(..., description="Ссылка на документ/редакцию")
    edition: str = Field(..., description="Номер редакции (дублирование для быстрой фильтрации)")
    section_ref: str | None = Field(None, description="Номер или заголовок пункта/раздела")
    page_num: int | None = Field(None, description="Номер страницы (для PDF)")
    quote_text: str = Field(..., description="Точный текст цитаты для вывода в ответе")
    chunk_text: str = Field(..., description="Полный текст фрагмента для поиска и ранжирования")
    embedding_idx: int = Field(..., description="Порядковый индекс вектора в векторном хранилище")


# ---------------------------------------------------------------------------
# Поисковый запрос
# ---------------------------------------------------------------------------
class SearchQuery(BaseModel):
    question: str = Field(..., description="Вопрос пользователя на русском языке")
    check_date: str | None = Field(
        None, description="Дата проверки (ISO-8601). Если None — используется дата запроса."
    )
    top_k: int = Field(default=10, ge=1, description="Максимальное количество фрагментов в ответе")
    corpus_ver: str | None = Field(None, description="Версия корпуса для поиска")


    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Введите вопрос")
        return value.strip()

    @field_validator("check_date")
    @classmethod
    def validate_date(cls, value: str | None) -> str | None:
        if value is not None and date.fromisoformat(value).isoformat() != value:
            raise ValueError("Дата должна быть в формате YYYY-MM-DD")
        return value


# ---------------------------------------------------------------------------
# Найденный фрагмент с оценками (промежуточный результат поиска)
# ---------------------------------------------------------------------------
class SearchResult(BaseModel):
    chunk_id: str
    doc_id: str
    edition: str
    section_ref: str | None
    page_num: int | None
    quote_text: str
    chunk_text: str
    bm25_score: float | None = None
    vec_score: float | None = None
    rrf_score: float | None = None
    rerank_score: float | None = None
    used_in_ans: bool = False


# ---------------------------------------------------------------------------
# Трассировка запроса (таблицы query_traces / trace_chunks)
# ---------------------------------------------------------------------------
class TraceRecord(BaseModel):
    trace_id: str = Field(default_factory=lambda: uuid4().hex)
    question: str
    check_date: str
    corpus_ver: str
    status: TraceStatus
    duration_ms: int
    filters_json: str  # JSON с применёнными фильтрами и списком редакций
    cfg_json: str      # JSON с настройками поиска, версиями моделей
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class TraceChunkRecord(BaseModel):
    trace_id: str
    chunk_id: str
    doc_id: str
    edition: str
    bm25_score: float | None = None
    vec_score: float | None = None
    rrf_score: float | None = None
    rerank_score: float | None = None
    used_in_ans: bool = False


# ---------------------------------------------------------------------------
# Ответ RAG (собирается генератором, возвращается фронтенду)
# ---------------------------------------------------------------------------
class Citation(BaseModel):
    chunk_id: str = ""
    source_uri: str = ""
    doc_id: str
    title: str
    edition: str
    section_ref: str | None
    page_num: int | None
    quote_text: str
    file_path: str


class RAGAnswer(BaseModel):
    answer: str = Field(..., description="Краткий ответ по найденным фрагментам")
    status: TraceStatus
    citations: list[Citation] = Field(default_factory=list)
    trace_id: str
    check_date: str
    corpus_ver: str


# ---------------------------------------------------------------------------
# Вспомогательные функции
# ---------------------------------------------------------------------------

def new_chunk_id(doc_id: str, section_ref: str | None, index_in_doc: int) -> str:
    """Генерация детерминированного идентификатора чанка."""
    import hashlib

    base = f"{doc_id}|{section_ref or ''}|{index_in_doc}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:24]


def new_trace_id() -> str:
    return uuid4().hex


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
