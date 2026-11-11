"""Доступ к структурированным авторским намерениям (AUTHOR_INTENT.json).

AUTHOR_INTENT.json — единственный источник авторских намерений. Элементы
World Development ссылаются на записи через ``author_constraints`` в виде
``author_intent:<id>`` и не хранят текст намерения у себя.

Это гарантирует:
- одно намерение — одна запись (нет дублей в разных хранилищах);
- AUTHOR_INTENT не превращается в SOURCE и не переписывает книгу;
- DEVELOPED-предложения могут быть проверены на соответствие намерению.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Optional

_INTENT_PATH = (
    Path(__file__).resolve().parents[3] / "core" / "KNOWLEDGE" / "AUTHOR_INTENT.json"
)
_REF_PREFIX = "author_intent:"


@lru_cache(maxsize=1)
def _load() -> dict:
    """Загрузить AUTHOR_INTENT.json (кешируется на процесс).

    Отсутствующий или повреждённый файл не должен ронять API — возвращается
    пустая структура, намерений просто не будет.
    """
    try:
        with open(_INTENT_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def clear_cache() -> None:
    """Сбросить кеш файла (для тестов и горячих обновлений)."""
    _load.cache_clear()


def list_intents() -> list[dict]:
    """Вернуть все структурированные авторские намерения."""
    return list(_load().get("author_intents", []))


def get_intent(intent_id: str) -> Optional[dict]:
    """Вернуть намерение по стабильному ID или None."""
    for intent in list_intents():
        if intent.get("id") == intent_id:
            return intent
    return None


def make_ref(intent_id: str) -> str:
    """Сформировать ссылку на запись AUTHOR_INTENT."""
    return f"{_REF_PREFIX}{intent_id}"


def parse_ref(ref: str) -> Optional[str]:
    """Извлечь ID из ссылки ``author_intent:<id>``."""
    if isinstance(ref, str) and ref.startswith(_REF_PREFIX):
        return ref[len(_REF_PREFIX):]
    return None


def is_ref(value: str) -> bool:
    """Проверить, что значение — ссылка на AUTHOR_INTENT."""
    return isinstance(value, str) and value.startswith(_REF_PREFIX)


def resolve_ref(ref: str) -> Optional[dict]:
    """Разрешить ссылку в запись AUTHOR_INTENT (или None)."""
    intent_id = parse_ref(ref)
    if intent_id is None:
        return None
    return get_intent(intent_id)


def resolve_texts(refs: list[str]) -> list[str]:
    """Разрешить ссылки в тексты намерений.

    Неизвестные ссылки возвращаются как есть — это защищает от потери данных,
    если запись AUTHOR_INTENT была переименована.
    """
    texts: list[str] = []
    for ref in refs:
        intent = resolve_ref(ref)
        texts.append(intent["text"] if intent else ref)
    return texts


def constraints_of(intent: dict) -> list[str]:
    """Вернуть смысловые ограничения намерения (author_constraints записи)."""
    return list(intent.get("author_constraints", []))


def intents_for_scene(scene_text: str) -> list[dict]:
    """Найти намерения, связанные с текстом сцены.

    Сцена сопоставляется с книгой (точное совпадение абзацев), затем каждый
    абзац сопоставляется с ``related_scenes`` намерений. Возвращаются только
    те намерения, чьи сцены реально присутствуют в тексте.
    """
    # Локальный импорт, чтобы избежать циклической зависимости extractor <-> author_intent.
    from .extractor import _find_book_source

    matches = _find_book_source(scene_text)
    matched = {(m.get("chapter_id"), m.get("id")) for m in matches}

    result: list[dict] = []
    for intent in list_intents():
        for scene in intent.get("related_scenes", []):
            if (scene.get("chapter_id"), scene.get("paragraph_id")) in matched:
                result.append(intent)
                break
    return result


__all__ = [
    "clear_cache",
    "list_intents",
    "get_intent",
    "make_ref",
    "parse_ref",
    "is_ref",
    "resolve_ref",
    "resolve_texts",
    "constraints_of",
    "intents_for_scene",
]
