"""Управление состоянием сессии интерфейса (этап 7)."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class UIState:
    question: str = ""
    check_date: str = ""
    answer: str = ""
    status: str = "idle"  # idle / processing / ready / needs_clarification / no_grounds / conflict / error
    citations: list[dict] = field(default_factory=list)
    trace_id: str = ""
    trace: dict | None = None
    error_message: str = ""
    is_indexing: bool = False


ui_state = UIState()
