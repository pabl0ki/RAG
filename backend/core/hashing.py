"""Утилиты хэширования файлов и конфигурации (этап 2).

Используются для отслеживания изменений документов при переиндексации
(NFR-6) и контроля версий корпуса (NFR-2).
"""

from __future__ import annotations

import hashlib
from pathlib import Path


def hash_file(path: str | Path, algorithm: str = "sha256") -> str:
    """Вычисляет хеш содержимого файла.

    Читает файл по частям, чтобы не загружать большие файлы полностью в память.
    """
    h = hashlib.new(algorithm)
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def hash_config(config: dict[str, object]) -> str:
    """Вычисляет хеш словаря настроек ( чанкинг, версия embedder, версия corpora).

    Используется в documents.ingest_cfg_hash. При изменении любого ключа
    хеш меняется — это триггерит переиндексацию изменённых документов.
    """
    import json

    canonical = json.dumps(config, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def hash_text(text: str, algorithm: str = "sha256") -> str:
    """Хеш произвольной строки (для кратких идентификаторов)."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
