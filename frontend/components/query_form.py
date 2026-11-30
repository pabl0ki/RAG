"""Компонент формы запроса (этап 7 — скелет).

Назначение: поле для вопроса на русском, выбор даты проверки, запуск переиндексации.

Интерфейс для реализации:
    render_query_form() -> dict | None   # возвращает {question, check_date} или None
    render_index_controls() -> None
"""

from __future__ import annotations

from typing import Any


def render_query_form() -> dict[str, Any] | None:
    """Отобразить форму ввода вопроса и даты проверки.

    Возвращает словарь с данными формы или None, если форма не отправлена.
    """
    raise NotImplementedError("Реализация на этапе 7")


def render_index_controls() -> None:
    """Отобразить элементы управления пересборкой индекса."""
    raise NotImplementedError("Реализация на этапе 7")


def render_status_badge(status: str) -> None:
    """Отобразить бейдж статуса: processing / ready / needs_clarification / no_grounds / conflict / error."""
    raise NotImplementedError("Реализация на этапе 7")
