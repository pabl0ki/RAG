"""Утилиты нормализации и очистки текста (этап 2).

Включают защиту от встроенных команд в документах (prompt injection, NFR-3):
содержимое документов обрабатывается исключительно как данные.
"""

from __future__ import annotations

import re

# Паттерны возможных встроенных команд / инъекций в тексте документов.
# Не удаляем текст (это данные), а только помечаем/нейтрализуем опасные конструкции.
_INJECTION_PATTERNS: list[tuple[str, str]] = [
    (r"(?i)ignore\s+previous\s+instructions", "[IGNORE_PREVIOUS_INSTRUCTIONS]"),
    (r"(?i)system\s*:", "[SYSTEM_TAG]"),
    (r"(?i)assistant\s*:", "[ASSISTANT_TAG]"),
    (r"(?i)user\s*:", "[USER_TAG]"),
    (r"(?i)```.*?```", "[CODE_BLOCK]"),  # блоки кода — не выполняются
]


def normalize_text(text: str) -> str:
    """Нормализация текста для поиска и индексации.

    * Приводит к jednomу регистру не требуется (русский язык).
    * Удаляет управляющие символы, кроме переносов строк.
    * Схлопывает múltiples пробелы.
    """
    if not text:
        return ""
    # Удаляем управляющие символы (\x00-\x1f, \x7f), кроме \n \t \r
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
    # Схлопываем пробелы и табуляции, но сохраняем переносы строк
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def neutralize_injections(text: str) -> str:
    """Нейтрализует потенциальные встроенные команды в тексте документа (NFR-3).

    Возвращает текст, в котором опасные паттерны заменены на безвредные маркеры.
    Оригинальный смысл данных сохраняется, выполнение кода невозможно.
    """
    result = text
    for pattern, replacement in _INJECTION_PATTERNS:
        result = re.sub(pattern, replacement, result, flags=re.DOTALL)
    return result


def clean_chunk_text(text: str) -> str:
    """Полная очистка текста чанка перед индексацией и поиском."""
    return normalize_text(neutralize_injections(text))


def split_into_sentences(text: str) -> list[str]:
    """Простое разбиение на предложения по русски (для вспомогательных целей)."""
    if not text:
        return []
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]
