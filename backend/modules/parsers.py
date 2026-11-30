"""Модуль чтения источников (этап 3 — скелет).

Назначение: извлекать текст из исходных документов (PDF, DOCX, TXT)
с привязкой к страницам и пунктам.

Интерфейс для реализации:
    parse_pdf(path) -> list[ParsedPage]
    parse_docx(path) -> list[ParsedPage]
    parse_txt(path) -> list[ParsedPage]
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass
class ParsedPage:
    """Один фрагмент текста с привязкой к месту в документе."""
    page_num: int
    section_ref: str | None       # номер/заголовок пункта или раздела
    text: str                     # извлечённый текст страницы/пункта


class ParserProtocol(Protocol):
    """Протокол парсера — для замены реализации без переписывания модулей (NFR-5)."""

    def parse(self, path: str | Path) -> list[ParsedPage]:
        ...


def parse_pdf(path: str | Path) -> list[ParsedPage]:
    """Извлечь текст из PDF с текстовым слоем (PyMuPDF)."""
    raise NotImplementedError("Реализация на этапе 3")


def parse_docx(path: str | Path) -> list[ParsedPage]:
    """Извлечь текст из DOCX (python-docx)."""
    raise NotImplementedError("Реализация на этапе 3")


def parse_txt(path: str | Path) -> list[ParsedPage]:
    """Извлечь текст из TXT."""
    raise NotImplementedError("Реализация на этапе 3")


def detect_parser(path: str | Path) -> ParserProtocol:
    """Выбрать парсер по расширению файла."""
    raise NotImplementedError("Реализация на этапе 3")
