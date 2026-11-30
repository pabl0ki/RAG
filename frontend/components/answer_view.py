"""Компонент отображения ответа и цитат (этап 7 — скелет).

Назначение: показать краткий ответ, карточки цитат с метаданными редакции,
ссылкой на локальную копию.

Интерфейс для реализации:
    render_answer(answer) -> None
    render_citation_card(citation) -> None
"""

from __future__ import annotations

from typing import Any


def render_answer(answer_text: str, status: str) -> None:
    """Отобразить краткий ответ и статус обработки."""
    raise NotImplementedError("Реализация на этапе 7")


def render_citation_card(citation: dict[str, Any]) -> None:
    """Отобразить карточку цитаты: текст, документ, редакция, пункт, страница, ссылка."""
    raise NotImplementedError("Реализация на этапе 7")


def render_sources_list(citations: list[dict[str, Any]]) -> None:
    """Отобразить список всех источников (открываемые ссылки на локальные копии)."""
    raise NotImplementedError("Реализация на этапе 7")
