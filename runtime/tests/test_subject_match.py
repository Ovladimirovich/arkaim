# -*- coding: utf-8 -*-
"""Правила сопоставления события и сущности.

Проверяются правила, закреплённые владельцем:

- полное совпадение нормализованного названия — кандидат;
- полное вхождение названия — кандидат, **но не подтверждение**;
- синонимы — только через явные алиасы или одобренные связи;
- совпадение одного общего слова **не создаёт связь**.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
CORE = REPO_ROOT / "core" / "CORE"
if str(CORE) not in sys.path:
    sys.path.insert(0, str(CORE))

from provenance_standard.subject_match import (  # noqa: E402
    SubjectMatch,
    match_subject,
    normalize_name,
)


# ── 1. Полное совпадение ─────────────────────────────────────────────


def test_exact_match():
    assert (
        match_subject("Пробуждение", ["Пробуждение"]) is SubjectMatch.EXACT
    )


def test_exact_match_ignores_case_and_spacing():
    assert (
        match_subject("  ПРОБУЖДЕНИЕ ", ["пробуждение"]) is SubjectMatch.EXACT
    )


def test_normalization_strips_punctuation():
    assert normalize_name("Космический импульс!") == "космический импульс"
    assert normalize_name("Ёлка") == "елка"


# ── 2. Полное вхождение — кандидат, но не подтверждение ─────────────


def test_title_contained_in_entity_name():
    """«Пробуждение» входит в «Духовное пробуждение» — кандидат."""
    result = match_subject("Пробуждение", ["Духовное пробуждение"])
    assert result is SubjectMatch.CONTAINED
    assert result is not SubjectMatch.EXACT


def test_entity_name_contained_in_title():
    """«Космический импульс» входит в название события — кандидат."""
    result = match_subject(
        "Космический импульс и пробуждение носителя", ["Космический импульс"]
    )
    assert result is SubjectMatch.CONTAINED


def test_containment_is_whole_word():
    """Частичное слово совпадением не считается."""
    assert (
        match_subject("Пробуждение", ["Духовнопробуждение"]) is SubjectMatch.NONE
    )


# ── 3. Одно общее слово связи не создаёт ─────────────────────────────


def test_single_common_word_is_not_a_match():
    """«Пробуждение сердца» и «Духовное пробуждение» — разные предметы."""
    assert (
        match_subject("Пробуждение сердца", ["Духовное пробуждение"])
        is SubjectMatch.NONE
    )


def test_longer_title_with_extra_words_does_not_match():
    assert (
        match_subject(
            "Космический импульс и пробуждение носителя", ["Духовное пробуждение"]
        )
        is SubjectMatch.NONE
    )


def test_unrelated_names_do_not_match():
    assert match_subject("Пробуждение", ["Аркаим"]) is SubjectMatch.NONE
    assert match_subject("Потоп", ["Аркаим"]) is SubjectMatch.NONE


# ── 4. Алиасы ────────────────────────────────────────────────────────


def test_alias_is_its_own_kind():
    """Совпадение через явный алиас — отдельный вид, не подтверждение."""
    result = match_subject(
        "Пробуждение сердца", ["Духовное пробуждение"], ["пробуждение сердца"]
    )
    assert result is SubjectMatch.ALIAS


def test_alias_without_match_is_ignored():
    assert (
        match_subject("Потоп", ["Аркаим"], ["пробуждение сердца"]) is SubjectMatch.NONE
    )


def test_exact_match_wins_over_alias():
    assert (
        match_subject("Пробуждение", ["Пробуждение"], ["пробуждение сердца"])
        is SubjectMatch.EXACT
    )


# ── 5. Пустые значения ───────────────────────────────────────────────


@pytest.mark.parametrize("title", ["", "   ", None])
def test_empty_title_never_matches(title):
    assert match_subject(title, ["Пробуждение"]) is SubjectMatch.NONE


def test_empty_entity_names_never_match():
    assert match_subject("Пробуждение", []) is SubjectMatch.NONE
    assert match_subject("Пробуждение", ["", "  "]) is SubjectMatch.NONE


# ── 6. Реальные примеры проекта ─────────────────────────────────────


def test_real_project_examples():
    """Примеры из модели мира и реестра связей."""
    assert (
        match_subject("Пробуждение", ["Духовное пробуждение"]) is SubjectMatch.CONTAINED
    )
    assert (
        match_subject(
            "Космический импульс и пробуждение носителя", ["Космический импульс"]
        )
        is SubjectMatch.CONTAINED
    )
    assert (
        match_subject(
            "Космический импульс и пробуждение носителя", ["Духовное пробуждение"]
        )
        is SubjectMatch.NONE
    )
    assert match_subject("Пробуждение", ["Пробуждение"]) is SubjectMatch.EXACT
