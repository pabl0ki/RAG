"""Командный интерфейс локального бэкенда."""
import argparse
import json
import sys
from dataclasses import asdict

from backend.main import rag_backend
from backend.prepare_corpus import prepare
from backend.schemas import SearchQuery, TraceStatus


def create_app():
    rag_backend.initialize()
    return rag_backend


def shutdown_app():
    rag_backend.shutdown()


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command")
    build = sub.add_parser("ingest")
    build.add_argument("--full", action="store_true")
    ask = sub.add_parser("ask")
    ask.add_argument("question")
    ask.add_argument("--date")
    sub.add_parser("serve-fragments")
    args = parser.parse_args()
    app = create_app()
    try:
        if args.command == "ingest":
            prepare()
            report = app.ingest(force=args.full)
            print(json.dumps(asdict(report), ensure_ascii=False, indent=2))
            return int(bool(report.errors))
        if args.command == "serve-fragments":
            from backend.modules.viewer import serve_fragments
            serve_fragments(app.index_db.db_path)
            return 0
        if args.command == "ask":
            answer = app.ask(SearchQuery(question=args.question, check_date=args.date))
            print(answer.model_dump_json(indent=2))
            return int(answer.status == TraceStatus.ERROR)
        print(f"Документов в индексе: {len(app.list_documents())}")
        return 0
    except (ImportError, OSError, ValueError) as exc:
        print(f"Ошибка бэкенда: {exc}", file=sys.stderr)
        return 1
    finally:
        shutdown_app()


if __name__ == "__main__":
    raise SystemExit(main())
