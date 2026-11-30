"""Конфигурация прототипа нормативного RAG (этап 2).

Здесь concentriert все настройки: пути к данным, версии моделей,
параметры чанкинга, пороги релевантности, версия корпуса.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Final

# ---------------------------------------------------------------------------
# Корневые пути проекта
# ---------------------------------------------------------------------------
ROOT_DIR: Final[Path] = Path(__file__).resolve().parent.parent
CORPUS_DIR: Final[Path] = ROOT_DIR / "corpus"
DATA_DIR: Final[Path] = ROOT_DIR / "data"
TESTS_DIR: Final[Path] = ROOT_DIR / "tests"

# Файлы данных
REGISTRY_CSV: Final[Path] = DATA_DIR / "registry.csv"
INDEX_DB_PATH: Final[Path] = DATA_DIR / "index.db"
TRACES_DB_PATH: Final[Path] = DATA_DIR / "traces.db"
EMBEDDINGS_PATH: Final[Path] = DATA_DIR / "embeddings.npy"
SCHEMA_SQL_PATH: Final[Path] = ROOT_DIR / "backend" / "db" / "schema.sql"

# Временная директория для атомарной пересборки индекса (NFR-6)
INDEX_TMP_DIR: Final[Path] = DATA_DIR / ".tmp"

# ---------------------------------------------------------------------------
# Версия корпуса (фиксируется для воспроизводимости, NFR-2)
# ---------------------------------------------------------------------------
# Формат: semantic version, например "1.0.0". Изменяется при пересборе корпуса.
CORPUS_VER: Final[str] = "1.0.0"

# ---------------------------------------------------------------------------
# Параметры чанкинга (NFR-2 — фиксируются для воспроизводимого запуска)
# ---------------------------------------------------------------------------
CHUNK_SIZE: Final[int] = 512          # maksimalnyi razmer chanka v simvolakh
CHUNK_OVERLAP: Final[int] = 64        # perekrytiye mezhdu chankami
CHUNK_SEPARATORS: Final[tuple[str, ...]] = ("\n\n", "\n", ". ", " ", "")

# ---------------------------------------------------------------------------
# Пороги релевантности
# ---------------------------------------------------------------------------
BM25_TOP_K: Final[int] = 50           # kolichestvo kandidatov iz FTS5
VECTOR_TOP_K: Final[int] = 50         # kolichestvo kandidatov iz vektornogo poiska
HYBRID_TOP_K: Final[int] = 20         # posle RRF sliyaeniya
RERANK_TOP_K: Final[int] = 10         # posle reranker-a
CITATIONS_TOP_K: Final[int] = 5       # skolko istochnikov pokazyvat v otvete

BM25_SCORE_THRESHOLD: Final[float] = 0.0
VEC_SCORE_THRESHOLD: Final[float] = 0.3
RERANK_SCORE_THRESHOLD: Final[float] = 0.4

# ---------------------------------------------------------------------------
# Версии моделей (NFR-2)
# ---------------------------------------------------------------------------
EMBEDDER_MODEL: Final[str] = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
RERANKER_MODEL: Final[str] = "cross-encoder/ms-marco-MiniLM-L-12-v2"
LLM_MODEL: Final[str] | None = None   # lokalnaia LLM cherez Ollama (optsionalno)

# ---------------------------------------------------------------------------
# Флаги окружения
# ---------------------------------------------------------------------------
FRAGMENT_PORT = int(os.environ.get("RAG_FRAGMENT_PORT", "8765"))
MODEL_PROFILE = os.environ.get("RAG_MODEL_PROFILE", "builtin")
if MODEL_PROFILE not in {"builtin", "neural"}:
    raise ValueError("RAG_MODEL_PROFILE: builtin или neural")
MODEL_DIR = Path(os.environ.get("RAG_MODEL_DIR", str(ROOT_DIR / "models")))

USE_GPU: Final[bool] = False          # GPU ne obiazatelnyi dlia bazovogo proto-tipa (NFR-1)
OFFLINE_MODE: Final[bool] = True      # rabota bez interneta (NFR-1)

# ---------------------------------------------------------------------------
# Вспомогательные функции конфигурации
# ---------------------------------------------------------------------------

def ensure_dirs() -> None:
    """Создаёт необходимые директории, если их нет."""
    for d in (DATA_DIR, CORPUS_DIR, INDEX_TMP_DIR, TESTS_DIR):
        d.mkdir(parents=True, exist_ok=True)


def corpus_hash() -> str:
    """Возвращает текущую версию корпуса (строка для записи в documents.corpus_ver)."""
    return CORPUS_VER


def ingest_cfg_hash() -> str:
    """Хеш настроек чанкинга и версии embedder-а для отслеживания изменений (NFR-6).

    Используется в documents.ingest_cfg_hash, чтобы при изменении
    параметров чанкинга или модели переиндексировать документы.
    """
    import hashlib

    cfg = f"{CHUNK_SIZE}|{CHUNK_OVERLAP}|{CHUNK_SEPARATORS}|{EMBEDDER_MODEL}|{CORPUS_VER}"
    return hashlib.sha256(cfg.encode("utf-8")).hexdigest()[:16]
