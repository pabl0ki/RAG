"""Протокол контрольных вопросов. Возвращает 1 при нарушении порогов ТЗ."""
import argparse
import json
from pathlib import Path
from statistics import median

from backend import config
from backend.main import RAGBackend
from backend.modules.parsers import detect_parser
from backend.schemas import SearchQuery


def norm(text):
    return " ".join(text.casefold().split())


def evaluate(app):
    questions = json.loads((config.TESTS_DIR / "questions.json").read_text(encoding="utf-8"))
    results = []
    sources = {}
    for i, case in enumerate(questions):
        answer = app.ask(SearchQuery(question=case["question"], check_date=case["check_date"]))
        trace = app.get_trace(answer.trace_id)
        used = {c["chunk_id"] for c in app.get_trace_chunks(answer.trace_id) if c["used_in_ans"]}
        citations = answer.citations
        ok = answer.status.value == case["status"] and used == {c.chunk_id for c in citations}
        for c in citations:
            source = app.get_fragment(c.doc_id, c.section_ref, c.page_num, chunk_id=c.chunk_id)
            ok &= norm(c.quote_text) in norm(source)
            if c.file_path not in sources:
                sources[c.file_path] = detect_parser(c.file_path)(c.file_path)
            ok &= any(part.page_num == c.page_num and part.section_ref == c.section_ref
                      and norm(c.quote_text) in norm(part.text) for part in sources[c.file_path])
        if "doc" in case:
            ok &= any(c.doc_id == case["doc"] and case.get("location") in
                      (None, c.page_num, c.section_ref) and norm(case["expected"]) in norm(c.quote_text)
                      for c in citations)
        if "docs" in case:
            ok &= set(case["docs"]) == {c.doc_id for c in citations}
            ok &= all(norm(v) in norm(answer.answer) for v in case["expected"])
        if "forbidden" in case:
            ok &= case["forbidden"] not in answer.answer.casefold()
        if case["status"] == "needs_clarification":
            ok &= case["expected"] in answer.answer and not citations
        if case["status"] == "no_grounds":
            ok &= not citations and "недостаточно" in answer.answer and "стоимости" in answer.answer
        results.append(dict(case=i+1, passed=bool(ok), status=answer.status.value,
                            ms=trace["duration_ms"], answer=answer.answer, trace_id=answer.trace_id,
                            corpus_ver=answer.corpus_ver,
                            citations=[(c.doc_id, c.page_num or c.section_ref) for c in citations]))
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--index", type=Path, default=config.INDEX_DB_PATH)
    parser.add_argument("--traces", type=Path, default=config.TRACES_DB_PATH)
    args = parser.parse_args()
    app = RAGBackend(args.index, args.traces)
    app.initialize()
    try:
        rows = evaluate(app)
    finally:
        app.shutdown()
    direct = sum(r["passed"] for r in rows[:8])
    special = sum(r["passed"] for r in rows[8:])
    print(json.dumps(dict(direct=direct, special=special, median_ms=median(r["ms"] for r in rows),
                          results=rows), ensure_ascii=False, indent=2))
    return int(direct < 7 or special != 4 or max(r["ms"] for r in rows) > 180000)


if __name__ == "__main__":
    raise SystemExit(main())
