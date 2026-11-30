"""Точка входа / API бэкенда для фронтенда (скелет).

Назначение: единая точка входа, связующая фронтенд (Streamlit) с backend/main.py.
На этом этапе — только скелет для передачи на реализацию.

Варианты использования:
    streamlit run app.py          # если фронтенд на Streamlit
    uvicorn backend.app:app       # если будет FastAPI-обёртка
"""

from __future__ import annotations

from backend.main import rag_backend


def create_app():
    """Создать и инициализировать приложение.

    Вызывается при запуске. Инициализирует бэкенд (базы данных, директории).
    """
    rag_backend.initialize()
    return rag_backend


def shutdown_app() -> None:
    """Освободить ресурсы (закрыть БД)."""
    rag_backend.shutdown()


# Для запуска напрямую: python -m backend.app
if __name__ == "__main__":
    app = create_app()
    print("Backend initialized. Corpus version:", app.list_documents()[:1])
    shutdown_app()
