"""Повторное ранжирование пар вопрос–фрагмент."""
import math
from collections import Counter

from backend import config
from backend.modules.models import local_model, terms
from backend.schemas import SearchResult


def rerank(query, candidates, top_k=10, *, titles=None):
    items = [SearchResult.model_validate(c) for c in candidates]
    if not items:
        return []
    passages = [((titles or {}).get(c.doc_id, "") + " " + c.chunk_text).strip() for c in items]
    if config.MODEL_PROFILE == "neural":
        scores = local_model("rank").predict([(query, text) for text in passages])
        for c, score in zip(items, scores, strict=True):
            c.rerank_score = 1 / (1 + math.exp(-max(-60., min(60., float(score)))))
    else:
        wanted = set(terms(query))
        words = [set(terms(text)) for text in passages]
        frequency = Counter(w for word_set in words for w in wanted & word_set)
        weights = {w: 1 + math.log((len(items) + 1) / (1 + frequency[w])) for w in wanted}
        for c, present in zip(items, words):
            coverage = sum(weights[w] for w in wanted & present) / max(sum(weights.values()), 1)
            c.rerank_score = 0.85 * coverage + 0.15 * max(c.vec_score or 0, 0)
    return sorted(items, key=lambda c: (-c.rerank_score, -(c.rrf_score or 0), c.chunk_id))[:top_k]
