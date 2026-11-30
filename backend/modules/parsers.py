"""Парсеры возвращают физическую страницу PDF или пункт текстового документа."""
from dataclasses import dataclass
from pathlib import Path
import re
from typing import Callable

from backend.config import CHUNK_SIZE, CHUNK_OVERLAP


@dataclass
class ParsedPage:
    page_num: int | None
    section_ref: str | None
    text: str


def parse_pdf(path):
    from pypdf import PdfReader
    with Path(path).open("rb") as stream:
        return [ParsedPage(i, None, text) for i, page in enumerate(PdfReader(stream).pages, 1)
                if (text := page.extract_text().strip())]


def paragraphs(lines):
    result = []
    for i, line in enumerate(lines, 1):
        if line.strip():
            match = re.match(r"^\s*(\d+(?:\.\d+)*)[.)]?\s", line)
            ref = match[1] if match else f"Абзац {i}"
            result.append(ParsedPage(None, ref, line.strip()))
    return result


def parse_docx(path):
    from docx import Document
    from docx.table import Table
    lines = []
    for block in Document(path).iter_inner_content():
        if isinstance(block, Table):
            lines.extend(" ".join(cell.text for cell in row.cells) for row in block.rows)
        else:
            lines.append(block.text)
    return paragraphs(lines)


def parse_txt(path):
    return paragraphs(Path(path).read_text(encoding="utf-8-sig").splitlines())


def detect_parser(path) -> Callable:
    parsers = {".txt": parse_txt, ".pdf": parse_pdf, ".docx": parse_docx}
    suffix = Path(path).suffix.lower()
    if suffix not in parsers:
        raise ValueError(f"Неизвестный формат: {suffix}")
    return parsers[suffix]


def chunks(page):
    text = " ".join(page.text.split())
    start = 0
    while start < len(text):
        stop = min(start + CHUNK_SIZE, len(text))
        if stop < len(text):
            # Предпочитаем полное предложение / элемент перечня.
            boundaries = list(re.finditer(r"[.!?;]\s+", text[start:stop]))
            if boundaries and boundaries[-1].start() > CHUNK_OVERLAP:
                stop = start + boundaries[-1].start() + 1
            else:
                boundary = text.rfind(" ", start + CHUNK_SIZE // 2, stop)
                if boundary > start:
                    stop = boundary
        yield text[start:stop].strip()
        if stop == len(text):
            break
        if text[stop - 1] in ".!?;":
            start = stop
        else:
            start = max(start + 1, stop - CHUNK_OVERLAP)
            space = text.find(" ", start, stop)
            if space >= 0:
                start = space + 1
