"""Модуль просмотра источников (этап 6 — скелет).

Назначение: извлекать фрагмент текста или страницу локального файла для предпросмотра.

Интерфейс для реализации:
    get_fragment(doc_id, section_ref, page_num) -> str
    open_document_page(file_path, page_num) -> str
"""

from __future__ import annotations


def get_fragment(doc_id: str, section_ref: str | None, page_num: int | None) -> str:
    """Вернуть текст фрагмента для отображения в карточке цитаты."""
    raise NotImplementedError("Реализация на этапе 6")


def open_document_page(file_path: str, page_num: int | None) -> str:
    """Вернуть путь/URI для открытия локальной копии документа на нужной странице."""
    raise NotImplementedError("Реализация на этапе 6")
