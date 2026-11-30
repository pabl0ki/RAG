"""Отбор редакций, SQLite FTS5, косинусный поиск и reciprocal rank fusion."""
from dataclasses import dataclass, field
from datetime import date

import numpy as np

from backend import config
from backend.core.database import index_db
from backend.modules.models import encode, model_version, terms
from backend.schemas import SearchResult


@dataclass
class RetrievalRequest:
    question: str
    check_date: str | None = None
    top_k: int = 10
    corpus_ver: str | None = None
    filters: dict = field(default_factory=dict)


def filter_editions_by_date(documents, check_date):
    day = date.fromisoformat(check_date)
    return [d for d in documents if d["status"].casefold() not in {"проект", "черновик"}
            and date.fromisoformat(d["eff_from"]) <= day
            and (not d["eff_to"] or day <= date.fromisoformat(d["eff_to"]))]


def lexical_search(query, doc_ids, limit=50, *, database=None):
    tokens = list(dict.fromkeys(terms(query)))
    if not doc_ids or not tokens:
        return []
    expr = "chunk_text : (" + " OR ".join(f'"{word}"*' for word in tokens) + ")"
    conn = (database or index_db).connect()
    slots = ",".join("?" for _ in doc_ids)
    rows = conn.execute(f"""SELECT c.*, bm25(chunks_fts) AS bm25_score FROM chunks_fts
        JOIN chunks c ON c.embedding_idx=chunks_fts.rowid
        WHERE chunks_fts MATCH ? AND c.doc_id IN ({slots})
        ORDER BY bm25_score, c.chunk_id LIMIT ?""", (expr, *doc_ids, limit))
    return [SearchResult(**dict(row)) for row in rows]


def vector_search(query, doc_ids, limit=50, *, database=None):
    if not doc_ids:
        return []
    conn = (database or index_db).connect()
    version = conn.execute("SELECT value FROM index_metadata WHERE key='embedder'").fetchone()
    if not version or version[0] != model_version("embed"):
        raise ValueError("Нужна пересборка индекса для выбранного embedder")
    slots = ",".join("?" for _ in doc_ids)
    query_vec = encode([query])[0]
    scores = []
    for row in conn.execute(f"""SELECT c.chunk_id,v.vector FROM chunks c JOIN chunk_vectors v
             USING(chunk_id) WHERE c.doc_id IN ({slots})""", doc_ids):
        score = float(np.dot(query_vec, np.frombuffer(row["vector"], dtype="<f4")))
        scores.append((score, row["chunk_id"]))
    db = database or index_db
    return [SearchResult(**db.get_chunk(cid), vec_score=score)
            for score, cid in sorted(scores, key=lambda x: (-x[0], x[1]))[:limit]]


def hybrid_search(request, *, database=None, doc_ids=None):
    db = database or index_db
    if doc_ids is None:
        docs = filter_editions_by_date(db.list_documents(request.corpus_ver),
                                      request.check_date or date.today().isoformat())
        doc_ids = [d["doc_id"] for d in docs]
    merged = {}
    for results in (lexical_search(request.question, doc_ids, config.BM25_TOP_K, database=db),
                    vector_search(request.question, doc_ids, config.VECTOR_TOP_K, database=db)):
        for rank, result in enumerate(results, 1):
            item = merged.setdefault(result.chunk_id, result)
            if result.vec_score is not None:
                item.vec_score = result.vec_score
            item.rrf_score = (item.rrf_score or 0) + 1 / (60 + rank)
    return sorted(merged.values(), key=lambda x: (-x.rrf_score, x.chunk_id))[:request.top_k]
