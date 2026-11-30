"""Компонент просмотра фрагмента/страницы документа (этап 7 — скелет).

Назначение: открыть процитированный пункт или страницу локальной копии одним действием.

Интерфейс для реализации:
    render_source_modal(file_path, page_num, section_ref) -> None
"""

from __future__ import annotations


def render_source_modal(file_path: str, page_num: int | None, section_ref: str | None) -> None:
    """Отобразить модальное окно с фрагментом текста или страницей документа."""
    raise NotImplementedError("Реализация на этапе 7")
