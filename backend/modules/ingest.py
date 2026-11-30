"""Модуль индексации корпуса (этап 3 — скелет).

Назначение: загружать документы из локальной папки, разбивать на фрагменты,
векторизовать и записывать в SQLite + FTS5 + векторное хранилище.

Интерфейс для реализации:
    ingest_corpus(registry_path, corpus_dir) -> IngestionReport
    reindex_document(doc_id) -> bool
    full_rebuild() -> bool
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class IngestionReport:
    """Отчёт о результате индексации."""
    total_documents: int = 0
    indexed_documents: int = 0
    skipped_unchanged: int = 0
    failed_documents: list[str] = field(default_factory=list)
    total_chunks: int = 0
    corpus_version: str = ""
    errors: list[str] = field(default_factory=list)


def ingest_corpus(
    registry_path: str | Path,
    corpus_dir: str | Path,
) -> IngestionReport:
    """Проверить изменения по хэшу, проиндексировать новые/изменённые документы."""
    raise NotImplementedError("Реализация на этапе 3")


def reindex_document(doc_id: str) -> bool:
    """Переиндексировать один документ по doc_id."""
    raise NotImplementedError("Реализация на этапе 3")


def full_rebuild() -> bool:
    """Полная пересборка индекса с нуля (атомарно, NFR-6)."""
    raise NotImplementedError("Реализация на этапе 3")


def needs_reindex(doc: dict[str, Any], ingest_cfg_hash: str) -> bool:
    """Проверить, требуется ли переиндексация документа (хэш файла/конфига)."""
    raise NotImplementedError("Реализация на этапе 3")
