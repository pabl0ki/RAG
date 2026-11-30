"""Модуль поиска и ранжирования (этап 4 — скелет).

Назначение: фильтровать редакции по дате, выполнять лексический и векторный
поиск, объединять результаты (RRF), удалять дубликаты.

Интерфейс для реализации:
    filter_editions_by_date(documents, check_date) -> list[DocumentRecord]
    hybrid_search(query, check_date, top_k) -> list[SearchResult]
    lexical_search(query, doc_ids, limit) -> list[SearchResult]
    vector_search(query, doc_ids, limit) -> list[SearchResult]
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class SearchResult:
    """Один найденный фрагмент с оценками на каждом этапе."""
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


@dataclass
class RetrievalRequest:
    question: str
    check_date: str | None = None
    top_k: int = 10
    corpus_ver: str | None = None
    filters: dict[str, Any] = field(default_factory=dict)


def filter_editions_by_date(documents: list[dict[str, Any]], check_date: str) -> list[dict[str, Any]]:
    """Отобрать редакции, действующие на check_date (eff_from <= date <= eff_to или NULL)."""
    raise NotImplementedError("Реализация на этапе 4")


def hybrid_search(request: RetrievalRequest) -> list[SearchResult]:
    """Гибридный поиск: лексический (FTS5) + векторный, объединение через RRF."""
    raise NotImplementedError("Реализация на этапе 4")


def lexical_search(query: str, doc_ids: list[str], limit: int = 50) -> list[SearchResult]:
    """Лексический поиск по FTS5 (BM25)."""
    raise NotImplementedError("Реализация на этапе 4")


def vector_search(query: str, doc_ids: list[str], limit: int = 50) -> list[SearchResult]:
    """Векторный поиск (косинусное сходство, embedder + FAISS/numpy)."""
    raise NotImplementedError("Реализация на этапе 4")
