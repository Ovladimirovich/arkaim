"""Правила сопоставления события и сущности.

Сопоставление нужно, чтобы понять: **это то же самое название или нет**.
Ошибка здесь стоит дорого: лишняя связь приписывает сущности чужое
утверждение, а потерянная связь отрезает подтверждённое.

Правила (закреплены владельцем 2026-11-12)
-------------------------------------------

=========================== ==================================================
Совпадение                  Что это значит
=========================== ==================================================
``EXACT``                   Полное совпадение нормализованного названия —
                            **кандидат**.
``CONTAINED``               Полное вхождение названия в название (или
                            названия в название) — **кандидат, но не
                            подтверждение**: совпадение неполное.
``ALIAS``                   Совпадение через **явный алиас** или одобренную
                            связь — кандидат.
``NONE``                    Ничего из перечисленного. В частности,
                            **совпадение одного общего слова связь не
                            создаёт**.
=========================== ==================================================

Разница между ``EXACT`` и ``CONTAINED`` — в том, насколько связь
уверенная: дословное совпадение можно считать тождеством, вхождение —
нельзя.
"""

from __future__ import annotations

import re
import unicodedata
from enum import Enum


class SubjectMatch(str, Enum):
    """Итог сопоставления названий."""

    EXACT = "EXACT"
    """Полное совпадение нормализованного названия."""

    CONTAINED = "CONTAINED"
    """Полное вхождение названия в название. Кандидат, не подтверждение."""

    ALIAS = "ALIAS"
    """Совпадение через явный алиас или одобренную связь."""

    NONE = "NONE"
    """Связи нет. Одно общее слово — не совпадение."""


def normalize_name(value: str) -> str:
    """Нормализовать название: регистр, пробелы, пунктуация, ё."""
    text = unicodedata.normalize("NFKC", str(value or "")).strip().lower()
    text = text.replace("ё", "е")
    text = re.sub(r"[^\w\s]", " ", text, flags=re.UNICODE)
    return " ".join(text.split())


def _contains(haystack: str, needle: str) -> bool:
    """Вхождение как **целых слов**, а не подстроки."""
    if not haystack or not needle:
        return False
    pattern = r"(?<!\w)" + re.escape(needle) + r"(?!\w)"
    return bool(re.search(pattern, haystack))


def match_subject(
    title: str,
    entity_names: list[str],
    aliases: list[str] | None = None,
) -> SubjectMatch:
    """Сопоставить название события с названиями сущности.

    Порядок проверки: дословное совпадение → явный алиас → вхождение.
    Вхождение проверяется последним, чтобы «Духовное пробуждение» не
    перехватывало «Пробуждение» по одному общему слову.
    """
    normalized_title = normalize_name(title)
    if not normalized_title:
        return SubjectMatch.NONE

    names = [normalize_name(name) for name in entity_names if normalize_name(name)]
    for name in names:
        if name and name == normalized_title:
            return SubjectMatch.EXACT

    for alias in aliases or []:
        normalized_alias = normalize_name(alias)
        if normalized_alias and normalized_alias == normalized_title:
            return SubjectMatch.ALIAS

    for name in names:
        if not name:
            continue
        if _contains(normalized_title, name) or _contains(name, normalized_title):
            return SubjectMatch.CONTAINED

    return SubjectMatch.NONE


__all__ = ["SubjectMatch", "match_subject", "normalize_name"]
