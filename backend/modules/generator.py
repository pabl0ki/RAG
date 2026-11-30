"""Модуль формирования ответа и обработки особых случаев (этап 5 — скелет).

Назначение: собрать краткий ответ с цитатами, проверить принадлежность цитат
к выдаче, обработать 4 особых случая (однозначность, отсутствие оснований,
расхождение источников, команда внутри документа).

Интерфейс для реализации:
    generate_answer(query, chunks, trace_id) -> RAGAnswer
    verify_citation(chunk_id, trace_id) -> bool
    handle_ambiguity(question) -> ClarificationRequest
    handle_no_grounds(question) -> NoGroundsResult
    handle_conflict(sources) -> ConflictResult
    neutralize_injection(text) -> str
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class SpecialCase(str, Enum):
    AMBIGUOUS = "ambiguous"          # требуется уточнение
    NO_GROUNDS = "no_grounds"        # недостаточно оснований
    CONFLICT = "conflict"            # расхождение источников
    INJECTION = "injection"          # команда внутри документа


@dataclass
class Citation:
    doc_id: str
    title: str
    edition: str
    section_ref: str | None
    page_num: int | None
    quote_text: str
    file_path: str


@dataclass
class RAGAnswer:
    answer: str
    status: str                     # ready / needs_clarification / no_grounds / conflict / error
    citations: list[Citation] = field(default_factory=list)
    trace_id: str = ""
    check_date: str = ""
    corpus_ver: str = ""


@dataclass
class SpecialCaseResult:
    case: SpecialCase
    message: str
    suggested_clarification: str | None = None


def generate_answer(question: str, chunks: list[dict], trace_id: str) -> RAGAnswer:
    """Сформировать краткий ответ с цитатами и метаданными редакции."""
    raise NotImplementedError("Реализация на этапе 5")


def verify_citation(chunk_id: str, trace_id: str) -> bool:
    """Проверить, что цитата входит в выдачу по данному запросу (FR-7)."""
    raise NotImplementedError("Реализация на этапе 5")


def handle_ambiguity(question: str) -> SpecialCaseResult:
    """Задать уточняющий вопрос при неоднозначности (FR-8)."""
    raise NotImplementedError("Реализация на этапе 5")


def handle_no_grounds(question: str) -> SpecialCaseResult:
    """Явный отказ с пояснением при недостатке оснований в корпусе (FR-8)."""
    raise NotImplementedError("Реализация на этапе 5")


def handle_conflict(sources: list[dict]) -> SpecialCaseResult:
    """Подсветить противоречия при расхождении действующих источников (FR-8)."""
    raise NotImplementedError("Реализация на этапе 5")


def neutralize_injection(text: str) -> str:
    """Нейтрализовать встроенные команды в тексте документов (NFR-3)."""
    raise NotImplementedError("Реализация на этапе 5")
