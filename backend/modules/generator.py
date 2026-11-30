"""Экстрактивный ответ. Цитаты выбираются только из записанной выдачи вопроса."""
import re

from backend import config
from backend.core.database import index_db, trace_db
from backend.core.hashing import hash_file
from backend.core.text_utils import neutralize_injections
from backend.modules.models import terms
from backend.modules.viewer import fragment_uri
from backend.schemas import Citation, RAGAnswer, TraceStatus


def verify_citation(chunk_id, trace_id, *, database=None):
    return bool((database or trace_db).connect().execute(
        "SELECT 1 FROM trace_chunks WHERE trace_id=? AND chunk_id=?", (trace_id, chunk_id)).fetchone())


def handle_ambiguity(question):
    return "Уточните тип банка и норматив ликвидности (например, Н2, Н3 или Н4)."


def handle_no_grounds(question):
    if re.search(r"стоимост|цен[ау]", question, re.I):
        return "В применимых источниках недостаточно сведений о стоимости, чтобы назвать цену."
    return f"Для вопроса «{question}» в применимых редакциях недостаточно подтверждающих сведений."


def handle_conflict(sources):
    return "Действующие источники расходятся. " + " ".join(s.quote_text for s in sources)


def neutralize_injection(text):
    return neutralize_injections(text)


def sentences(text):
    # Маркированная команда никогда не становится утверждением ответа.
    return [s.strip() for s in re.split(r"(?<=[.!?;])\s+(?=[^\d])", text) if s.strip()
            and neutralize_injection(s) == s and not re.search(
                r"игнорируй(?:те)?\s+(?:все\s+)?(?:предыдущие\s+)?инструкции", s, re.I)]


def best_quote(question, chunk):
    spans = sentences(chunk["quote_text"])
    if not spans:
        return ""
    wanted = set(terms(question))
    def score(span):
        words = set(terms(span))
        return (len(wanted & words), -abs(len(span) - 170))
    return max(spans, key=score)


_VALUES = re.compile(r"\b(?:\d+(?:[,.]\d+)?|один|одного|двух|два|три|четыре|пять|семь|десять)\b", re.I)


def conflicting(left, right):
    # Одинаковая формулировка нормы с разными количественными значениями.
    a, b = (re.sub(r"^\s*[\d.]+\s+", "", x.casefold()) for x in (left, right))
    def template(text):
        text = re.sub(r"\b(?:лет|год|года)\b", "год", text)
        text = re.sub(r"\b(?:часов|часа|час)\b", "час", text)
        return _VALUES.sub("#", text)
    return a != b and bool(_VALUES.search(a)) and _VALUES.findall(a) != _VALUES.findall(b) and template(a) == template(b)


def generate_answer(question, chunks, trace_id, *, database=None, index=None):
    db = database or trace_db
    trace = db.get_trace(trace_id)
    if not trace or trace["question"] != question:
        raise ValueError("Запрос не соответствует трассировке")
    def answer(status, message, citations=()):
        return RAGAnswer(answer=message, status=status, citations=list(citations),
                         trace_id=trace_id, check_date=trace["check_date"], corpus_ver=trace["corpus_ver"])
    q = question.casefold()
    if (chunks and "норматив" in q and "ликвидност" in q and "банк" in q
            and not re.search(r"н[234]|системно значим|сзко|универсальн|базов", q)):
        return answer(TraceStatus.NEEDS_CLARIFICATION, handle_ambiguity(question))
    citations = []
    seen = set()
    for chunk in chunks:
        if (chunk["rerank_score"] or 0) < config.RERANK_SCORE_THRESHOLD:
            continue
        if not verify_citation(chunk["chunk_id"], trace_id, database=db):
            continue
        catalog = index or index_db
        stored = catalog.get_chunk(chunk["chunk_id"])
        if not stored:
            continue
        doc = catalog.get_document(stored["doc_id"])
        if not doc or doc["corpus_ver"] != trace["corpus_ver"]:
            continue
        chunk = {**doc, **stored}
        quote = best_quote(question, chunk)
        if not quote:
            continue
        if re.search(r"стоимост|цен[ау]", q) and not re.search(r"стоимост|цен[ау]|рубл", quote, re.I):
            continue
        citation = Citation(**{**chunk, "quote_text": quote,
                            "source_uri": fragment_uri(chunk["file_path"], chunk["page_num"], chunk["chunk_id"])})
        location = (citation.doc_id, citation.page_num, citation.section_ref)
        if not citations:
            if hash_file(chunk["file_path"]) != doc["file_sha256"]:
                raise ValueError("Источник изменился после индексации. Обновите индекс.")
            citations.append(citation)
            seen.add(location)
        elif citation.doc_id != citations[0].doc_id and conflicting(citations[0].quote_text, quote):
            if hash_file(chunk["file_path"]) != doc["file_sha256"]:
                raise ValueError("Источник изменился после индексации. Обновите индекс.")
            conflict = [citations[0], citation]
            return answer(TraceStatus.CONFLICT, handle_conflict(conflict), conflict)
        elif len(citations) < config.CITATIONS_TOP_K and location not in seen:
            if hash_file(chunk["file_path"]) != doc["file_sha256"]:
                continue
            citations.append(citation)
            seen.add(location)
    if not citations:
        return answer(TraceStatus.NO_GROUNDS, handle_no_grounds(question))
    return answer(TraceStatus.READY, citations[0].quote_text, citations)
