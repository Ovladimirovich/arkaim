# -*- coding: utf-8 -*-
"""Единый шлюз допуска: одна точка, через которую знание становится опорой.

Проверяется контракт, общий для Dialogue, Ask, World Gap и Holistic View:
материал **разделяется** по допуску и **не теряется**. Контур сам решает, какие
секции использовать как аргумент, но не может не знать о различии.
"""

from __future__ import annotations

from core.services.knowledge_core_context import (
    admissibility_rank,
    claims_usable_as_support,
    partition_claims_by_admissibility,
)


def test_partition_splits_by_admissibility_without_losing_items() -> None:
    claims = [
        {"text": "а", "admissibility": "ADMISSIBLE"},
        {"text": "б", "admissibility": "CONDITIONAL"},
        {"text": "в", "admissibility": "NOT_ADMISSIBLE"},
        {"text": "г"},
    ]
    sections = partition_claims_by_admissibility(claims)

    assert [c["text"] for c in sections["support"]] == ["а"]
    assert [c["text"] for c in sections["qualified"]] == ["б"]
    assert [c["text"] for c in sections["restricted"]] == ["в"]
    assert [c["text"] for c in sections["unmarked"]] == ["г"]
    assert sum(len(v) for v in sections.values()) == len(claims), "материал потерян"


def test_partition_empty_and_none_inputs() -> None:
    for value in ([], None, ()):
        sections = partition_claims_by_admissibility(value)
        assert set(sections) == {"support", "qualified", "restricted", "unmarked"}
        assert all(v == [] for v in sections.values())


def test_partition_ignores_non_dict_entries() -> None:
    """Мусорный элемент не роняет контур и не заводится в секцию."""
    sections = partition_claims_by_admissibility([{"text": "ок", "admissibility": "ADMISSIBLE"}, None, "строка", 7])

    assert len(sections["support"]) == 1
    assert sum(len(v) for v in sections.values()) == 1


def test_partition_treats_unknown_and_empty_as_unmarked() -> None:
    sections = partition_claims_by_admissibility(
        [
            {"text": "пусто", "admissibility": ""},
            {"text": "нет", "admissibility": None},
            {"text": "чужое", "admissibility": "MYSTERY"},
            {"text": "пробелы", "admissibility": "   "},
        ]
    )

    assert len(sections["unmarked"]) == 4
    assert sections["support"] == [] and sections["qualified"] == [] and sections["restricted"] == []


def test_partition_is_case_and_space_insensitive() -> None:
    """Регистр и пробелы не создают отдельного смысла (данные приходят из JSON)."""
    sections = partition_claims_by_admissibility(
        [
            {"text": "а", "admissibility": "admissible"},
            {"text": "б", "admissibility": " NOT_ADMISSIBLE "},
        ]
    )

    assert len(sections["support"]) == 1
    assert len(sections["restricted"]) == 1


def test_rank_orders_support_over_caveat_over_restriction() -> None:
    assert admissibility_rank("ADMISSIBLE") < admissibility_rank("CONDITIONAL") < admissibility_rank("NOT_ADMISSIBLE")


def test_rank_of_missing_axes_is_conditional_not_support() -> None:
    """Неизвестное не приравнивается ни к подтверждённому, ни к запрещённому."""
    for value in ("", None, "MYSTERY", "   "):
        assert admissibility_rank(value) == admissibility_rank("CONDITIONAL"), value
    assert admissibility_rank(None) != admissibility_rank("ADMISSIBLE")
    assert admissibility_rank(None) != admissibility_rank("NOT_ADMISSIBLE")


def test_usable_as_support_only_returns_admitted() -> None:
    claims = [
        {"text": "а", "admissibility": "ADMISSIBLE"},
        {"text": "б", "admissibility": "CONDITIONAL"},
        {"text": "в", "admissibility": "NOT_ADMISSIBLE"},
        {"text": "г"},
    ]
    support = claims_usable_as_support(claims)

    assert [c["text"] for c in support] == ["а"]


def test_partition_preserves_original_claim_content() -> None:
    """Разделитель копирует тезисы, добавляя метки; исходный объект не изменяется."""
    claim = {"text": "двойное кольцо", "admissibility": "ADMISSIBLE", "source_ref": "book:chunk_1"}
    original = dict(claim)
    sections = partition_claims_by_admissibility([claim])

    # Исходный объект не изменён
    assert claim == original
    # Копия содержит тот же контент
    entry = sections["support"][0]
    assert entry["text"] == claim["text"]
    assert entry["admissibility"] == claim["admissibility"]
    assert entry["source_ref"] == claim["source_ref"]
    # Метки для проверки инвариантов
    assert entry["_id"] == id(claim)
    assert entry["_admissibility_section"] == "support"
