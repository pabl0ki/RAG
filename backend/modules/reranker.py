"""Модуль повторного ранжирования (этап 4 — скелет).

Назначение: повторно ранжировать найденные фрагменты локальным reranker'ом
по релевантности вопросу.

Интерфейс для реализации:
    rerank(query, candidates) -> list[RerankedResult]
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class RerankedResult:
    chunk_id: str
    doc_id: str
    edition: str
    section_ref: str | None
    page_num: int | None
    quote_text: str
    chunk_text: str
    rerank_score: float


def rerank(query: str, candidates: list[dict], top_k: int = 10) -> list[RerankedResult]:
    """Повторное ранжирование кандидатов локальной моделью (cross-encoder)."""
    raise NotImplementedError("Реализация на этапе 4")
