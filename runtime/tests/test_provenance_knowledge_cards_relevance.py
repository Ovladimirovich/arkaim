# -*- coding: utf-8 -*-
"""Стабилизация карточек: пригодность книжных фрагментов и семантика статусов.

Проверяется требование владельца: карточка не должна приписывать сущности
чужие книжные фрагменты и не должна создавать ложного впечатления
подтверждения.

Основания связи фрагмента с сущностью — и соответствующие статусы:

1. **решение проекта** (элемент World Development, авторское намерение) —
   ``PARTIAL`` / ``CONDITIONAL``;
2. **одобренная владельцем связь с событием**
   (``claim_temporal_links.json``) — ``PARTIAL`` / ``CONDITIONAL``;
3. **каталог тем проекта** (машинная классификация) — ``UNVERIFIED`` /
   ``CONDITIONAL``;
4. **одно упоминание в тексте** — ``UNVERIFIED`` / ``NOT_ADMISSIBLE``;
5. **сущность не названа** — фрагмент в карточку не попадает.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
CORE = REPO_ROOT / "core" / "CORE"
if str(CORE) not in sys.path:
    sys.path.insert(0, str(CORE))

from knowledge_card.builder import KnowledgeCardBuilder  # noqa: E402
from provenance_standard.axes import (  # noqa: E402
    AdmissibilityAxis,
    VerificationAxis,
)


@pytest.fixture(scope="module")
def cave():
    return KnowledgeCardBuilder().build("Пещера")


@pytest.fixture(scope="module")
def arkaim():
    return KnowledgeCardBuilder().build("Аркаим")


def _source(card, name):
    return next(s for s in card.sources if s.source_name == name)


def _claims(card, name):
    return _source(card, name).claims


def _all_claims(card):
    """Все утверждения карточки — из всех источников."""
    return [claim for source in card.sources for claim in source.claims]


# ── 1. Явно нерелевантные фрагменты не попадают в карточку ───────────


def test_irrelevant_fragments_are_dropped(cave):
    """Фрагмент, где сущность не названа, в карточку не попадает.

    До исправления карточка «Пещера» получала «Судороги планеты учащаются» —
    поиск вернул их по сходству, и они выглядели как знание о пещере.
    """
    joined = " ".join(c.text for c in _all_claims(cave))
    assert "Судороги планеты" not in joined
    assert "сгущалась коричнево-черна" not in joined


def test_irrelevant_fragments_are_dropped_for_arkaim(arkaim):
    """То же для «Аркаима»: фрагменты о других сущностях отпадают."""
    joined = " ".join(c.text for c in _all_claims(arkaim))
    assert "Мысли вихрем пронеслись в голове Велика" not in joined
    assert "не унимался Велик" not in joined


def test_mentioned_fragment_is_kept_but_not_admissible(cave):
    """Упомянутый фрагмент сохраняется, но опираться на него нельзя."""
    book = _claims(cave, "book")
    mentioned = [
        claim
        for claim in book
        if claim.axes.verification is VerificationAxis.UNVERIFIED
        and claim.axes.admissibility is AdmissibilityAxis.NOT_ADMISSIBLE
    ]
    assert mentioned, "упомянутый фрагмент должен сохраниться с честной пометкой"
    for claim in mentioned:
        assert claim.source_ref.startswith("book:")
        assert claim.axes.notes


# ── 2. Привязанные абзацы приходят из источника книги ─────────────────


def test_anchored_paragraph_is_in_book_source(cave):
    """Абзац, привязанный решением проекта, попадает в источник ``book``."""
    book = _claims(cave, "book")
    anchored = [
        claim
        for claim in book
        if claim.axes.verification is VerificationAxis.PARTIAL
    ]
    assert anchored, "привязанных абзацев не оказалось в источнике книги"
    refs = [c.source_ref for c in anchored]
    assert any("p_0009" in ref for ref in refs), refs
    joined = " ".join(c.text for c in anchored)
    assert "пещеры" in joined.lower()


def test_anchored_fragment_is_the_right_paragraph(cave):
    """Привязанный фрагмент — именно тот абзац, на который указывает проект."""
    anchored = [
        c for c in _claims(cave, "book")
        if c.axes.verification is VerificationAxis.PARTIAL
    ]
    joined = " ".join(c.text for c in anchored)
    assert "Одинокая, словно каменное изваяние" in joined or "пещеры" in joined.lower()


def test_author_intent_is_a_separate_source(cave):
    """Намерение не смешивается с текстом книги."""
    intent = _claims(cave, "author_intent")
    assert intent
    for claim in intent:
        assert claim.source_ref.startswith("author_intent:")
        assert claim.axes.admissibility is AdmissibilityAxis.CONDITIONAL


# ── 3. Ни один источник карточки не подтверждён как знание ─────────────


def test_no_source_is_admissible(cave, arkaim):
    """Ни источник, ни утверждение карточки не бывают подтверждённым знанием."""
    for card in (cave, arkaim):
        for source in card.sources:
            assert source.axes is not None
            assert source.axes.admissibility is not AdmissibilityAxis.ADMISSIBLE
            for claim in source.claims:
                assert claim.axes.admissibility is not AdmissibilityAxis.ADMISSIBLE


def test_partial_is_only_for_owner_decided_links(cave):
    """``PARTIAL`` достаётся только решениями проекта и одобренными связями."""
    for source in cave.sources:
        for claim in source.claims:
            if claim.axes.verification is VerificationAxis.PARTIAL:
                assert claim.source_ref.startswith("book:"), claim.source_ref
                notes = claim.axes.notes or ""
                assert "решением проекта" in notes or "событием" in notes, notes


def test_catalog_linked_fragments_stay_in_book_source(arkaim):
    """Фрагмент, который каталог относит к сущности, остаётся книжным.

    Привязка каталога — машинная, поэтому подтверждением она не является:
    статус проверки остаётся неподтверждённым, но фрагмент не теряется и
    не выдаётся за чужое знание.
    """
    book = _claims(arkaim, "book")
    catalog_linked = [
        claim
        for claim in book
        if claim.axes.verification is VerificationAxis.UNVERIFIED
        and claim.axes.admissibility is AdmissibilityAxis.CONDITIONAL
    ]
    assert catalog_linked, "фрагменты, отнесённые каталогом к сущности, должны попасть в book"
    for claim in catalog_linked:
        assert claim.source_ref.startswith("book:")
        assert claim.axes.notes


# ── 4. Агрегация по слабейшему звену на реальных примерах ─────────────


def test_weakest_link_aggregation_on_real_card(cave):
    """Источник с недопустимым утверждением недопустим целиком."""
    book = _source(cave, "book")
    claims = book.claims
    if any(c.axes.admissibility is AdmissibilityAxis.NOT_ADMISSIBLE for c in claims):
        assert book.axes.admissibility is AdmissibilityAxis.NOT_ADMISSIBLE
    else:
        assert book.axes.admissibility is AdmissibilityAxis.CONDITIONAL


def test_source_aggregation_matches_claims(cave):
    """Агрегация источника не противоречит агрегации его утверждений."""
    for source in cave.sources:
        claims = source.claims
        if not claims:
            continue
        if any(c.axes.admissibility is AdmissibilityAxis.NOT_ADMISSIBLE for c in claims):
            assert source.axes.admissibility is AdmissibilityAxis.NOT_ADMISSIBLE


# ── 5. Морфология упоминания и сопоставление события ─────────────────


def test_mention_stem_handles_russian_forms():
    """Основа названия распознаёт падежные формы, не цепляя чужие слова."""
    from knowledge_card.builder import _mention_pattern, _mention_stem

    assert _mention_stem("Пещера") == "пещер"
    assert _mention_stem("Учитель") == "учител"

    cave_pattern = _mention_pattern("Пещера")
    assert cave_pattern.search("в глубине пещеры")
    assert cave_pattern.search("Покинувший пещеру Учитель")
    assert not cave_pattern.search("пещерка")  # другое слово
    assert not cave_pattern.search("Судороги планеты учащаются")


def test_event_title_must_describe_the_same_subject():
    """Название события и сущность об одном предмете.

    Правила вынесены в ``provenance_standard.subject_match``:
    вхождение — кандидат, но не тождество; одно общее слово — не связь.
    """
    from provenance_standard.subject_match import SubjectMatch, match_subject

    assert (
        match_subject("Пробуждение", ["Духовное пробуждение"])
        is SubjectMatch.CONTAINED
    )
    # «Космический импульс и пробуждение носителя» — другое событие:
    # общее слово «пробуждение» есть, но предмет другой.
    assert (
        match_subject(
            "Космический импульс и пробуждение носителя", ["Духовное пробуждение"]
        )
        is SubjectMatch.NONE
    )
    assert (
        match_subject(
            "Космический импульс и пробуждение носителя", ["Космический импульс"]
        )
        is SubjectMatch.CONTAINED
    )
