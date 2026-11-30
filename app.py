"""Точка входа приложения (запуск Streamlit и связка с backend).

Запуск:
    streamlit run app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

# Добавляем корень проекта в sys.path, чтобы импорты backend.* работали
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.main import rag_backend  # noqa: E402


def main() -> None:
    rag_backend.initialize()
    try:
        # Здесь будет Streamlit UI (этап 7). Пока — вывод заглушки.
        print("RAG backend initialized. Corpus version:", rag_backend.list_documents()[:1])
    finally:
        rag_backend.shutdown()


if __name__ == "__main__":
    main()
