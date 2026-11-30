"""Локальные CPU-модели. Нейронный профиль читает только подготовленные каталоги."""
import hashlib
import re
from functools import lru_cache
from pathlib import Path

import numpy as np

from backend import config

STOP = set("как какой какая какие какова что чего чем из на с по до в во и при в течение для ли должен это где во о об от к кто кого сколько такое банк банка россии его".split())


def terms(text):
    words = re.findall(r"[а-яёa-z0-9]+", text.casefold().replace("ё", "е"))
    return [w[:5] for w in words if len(w) > 1 and w not in STOP]


@lru_cache(maxsize=32768)
def bucket(word):
    return int.from_bytes(hashlib.blake2s(word.encode(), digest_size=4).digest(), "little") % 768


@lru_cache(maxsize=2)
def local_model(kind):
    from sentence_transformers import CrossEncoder, SentenceTransformer
    model = config.EMBEDDER_MODEL if kind == "embed" else config.RERANKER_MODEL
    folder = config.MODEL_DIR / model.split("/")[-1]
    if not folder.is_dir():
        raise FileNotFoundError(f"Отсутствует каталог локальной модели {folder}")
    cls = SentenceTransformer if kind == "embed" else CrossEncoder
    return cls(str(folder), device="cpu", local_files_only=True)


def encode(texts):
    if config.MODEL_PROFILE == "neural":
        return np.asarray(local_model("embed").encode(texts, normalize_embeddings=True), dtype="<f4")
    vectors = np.zeros((len(texts), 768), dtype="<f4")
    for row, text in zip(vectors, texts):
        for word in terms(text):
            row[bucket(word)] += 1
        row[:] = np.log1p(row)
        row /= max(np.linalg.norm(row), 1e-12)
    return vectors


@lru_cache(maxsize=2)
def model_version(kind):
    if config.MODEL_PROFILE == "builtin":
        return {"embed": "hashed-russian-prefix-v1", "rank": "term-coverage-v1"}[kind]
    from backend.core.hashing import hash_file, hash_config
    name = config.EMBEDDER_MODEL if kind == "embed" else config.RERANKER_MODEL
    root = config.MODEL_DIR / name.split("/")[-1]
    if not root.is_dir():
        raise FileNotFoundError(f"Отсутствует локальная модель {root}")
    return name + "@" + hash_config({str(p.relative_to(root)): hash_file(p)
                                     for p in sorted(root.rglob("*")) if p.is_file()})
