# -*- coding: utf-8 -*-
"""Этап 2 — перенос шести осей в сборщик карточек знаний.

Проверяется главное требование этапа: сборка карточки **не теряет** данные
о происхождении и **не выдумывает** то, чего у утверждения нет.

Ключевые правила, которые проверяются:

1. у каждого утверждения карточки есть проекция на шесть осей;
2. значения legacy-словаря переносятся **как есть**, без перевода;
3. якорь, граница и основание остаются пустыми — карточка их не знает;
4. карточное утверждение **никогда** не бывает подтверждённым знанием;
5. машинный вывод без основания — недопустим;
6. авторское намерение приходит отдельным источником с происхождением
   ``AUTHOR_INTENT`` и не подменяет собой текст книги;
7. агрегация источника — по правилу слабейшего звена;
8. сборка детерминирована: оси не зависят от порядка и повторов.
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
from knowledge_card.models import CardClaim, SourceAggregation  # noqa: E402
from provenance_standard.adapters import (  # noqa: E402
    aggregate_axes,
    from_card_claim,
)
from provenance_standard.axes import (  # noqa: E402
    AdmissibilityAxis,
    AxesView,
    OriginAxis,
    VerificationAxis,
)


def _claim(
    text: str = "Утверждение.",
    category: str = "AUTHOR_CANON",
    level: str = "CANON",
    confidence: float = 1.0,
    source_ref: str = "book:chunk_p_0001_abc",
) -> CardClaim:
    from narrative_engine.source_levels import (
        ProvenanceCategory,
        ProvenanceTag,
        SourceLevel,
    )

    return CardClaim(
        text=text,
        provenance=ProvenanceTag(
            source_level=SourceLevel(level),
            category=ProvenanceCategory(category),
            confidence=confidence,
        ),
        source_ref=source_ref,
    )


# ── адаптер ─────────────────────────────────────────────────────────


def test_axes_view_is_projection_not_storage():
    """Представление не повторяет текст, ссылку и идентификатор утверждения."""
    view = AxesView()
    dumped = view.model_dump()
    assert "text" not in dumped
    assert "source_ref" not in dumped
    assert "id" not in dumped


def test_legacy_values_are_carried_verbatim():
    """Значения legacy-словаря переносятся как есть."""
    claim = _claim(category="EXTERNAL_SOURCE", level="SCIENTIFIC", confidence=0.72)
    view = from_card_claim(claim)
    assert view.legacy_category == "EXTERNAL_SOURCE"
    assert view.legacy_level == "SCIENTIFIC"
    assert view.confidence == pytest.approx(0.72)


def test_ambiguous_legacy_category_is_not_translated():
    """AUTHOR_CANON смешивает цитату и канон — происхождение остаётся неопределённым."""
    view = from_card_claim(_claim(category="AUTHOR_CANON"))
    assert view.origin is None
    assert view.notes


def test_derivation_is_not_translated():
    """DERIVED переводится в INFERRED только человеком, не словарём."""
    view = from_card_claim(_claim(category="DERIVED", level="SYSTEM_INTERPRETATION"))
    assert view.origin is None


def test_hypothesis_is_translated():
    """HYPOTHESIS — однозначное соответствие."""
    view = from_card_claim(_claim(category="HYPOTHESIS", level="USER_HYPOTHESIS"))
    assert view.origin is OriginAxis.HYPOTHESIS


def test_no_evidence_is_invented():
    """Якорь, граница и основание остаются пустыми: у карточки их нет."""
    view = from_card_claim(_claim())
    assert view.evidence_span is None
    assert view.evidence_scope is None
    assert view.evidence_basis is None
    assert view.nature is None


def test_card_claim_is_never_admissible():
    """Карточка не проверяет — её утверждение не бывает подтверждённым знанием."""
    for category in ("AUTHOR_CANON", "EXTERNAL_SOURCE", "HYPOTHESIS", "DERIVED"):
        view = from_card_claim(_claim(category=category))
        assert view.admissibility is not AdmissibilityAxis.ADMISSIBLE
        assert view.verification is not VerificationAxis.SUPPORTED


def test_machine_derivation_without_basis_is_not_admissible():
    """Машинный вывод без явного основания подтверждением не является."""
    view = from_card_claim(_claim(category="DERIVED", source_ref="genome:theme:x"))
    assert view.admissibility is AdmissibilityAxis.NOT_ADMISSIBLE


def test_claim_without_source_is_not_admissible():
    """Без ссылки на источник подтверждаться нечему."""
    view = from_card_claim(_claim(source_ref=""))
    assert view.admissibility is AdmissibilityAxis.NOT_ADMISSIBLE


def test_traceable_claim_is_conditional():
    """Прослеживаемое до источника утверждение — условно, не подтверждено."""
    view = from_card_claim(_claim(source_ref="book:chunk_p_0001_abc"))
    assert view.admissibility is AdmissibilityAxis.CONDITIONAL
    assert view.verification is VerificationAxis.PARTIAL


def test_author_intent_source_gets_its_own_origin():
    """Источник author_intent — намерение, а не цитата книги."""
    claim = _claim(source_ref="author_intent:ai_peshera_uedinenie_001")
    view = from_card_claim(claim)
    assert view.origin is OriginAxis.AUTHOR_INTENT
    assert view.admissibility is AdmissibilityAxis.CONDITIONAL


# ── агрегация ───────────────────────────────────────────────────────


def test_aggregation_uses_weakest_link():
    """Если хоть одно утверждение недопустимо, источник недопустим целиком."""
    good = from_card_claim(_claim(source_ref="book:chunk_x"))
    bad = from_card_claim(_claim(category="DERIVED", source_ref="genome:theme:x"))
    assert aggregate_axes([good]).admissibility is AdmissibilityAxis.CONDITIONAL
    assert aggregate_axes([good, bad]).admissibility is AdmissibilityAxis.NOT_ADMISSIBLE
    assert aggregate_axes([bad, good]).admissibility is AdmissibilityAxis.NOT_ADMISSIBLE


def test_empty_source_is_marked():
    """Пустой источник помечен, а не выдан за подтверждение."""
    view = aggregate_axes([])
    assert view.admissibility is AdmissibilityAxis.NOT_ADMISSIBLE
    assert "пуст" in view.notes.lower() or "не содержит" in view.notes.lower()


def test_aggregate_ceiling_is_conditional_even_when_all_claims_admissible():
    """Агрегат не становится опорой, даже если все тезисы допущены.

    Это закрытие обхода общей модели доверия: сведённая проекция не несёт
    собственных подтверждающих данных, а допуск без них не выдаётся.
    """
    admitted = [
        AxesView(admissibility=AdmissibilityAxis.ADMISSIBLE, verification=VerificationAxis.SUPPORTED, evidence_span="якорь", confidence=1.0),
        AxesView(admissibility=AdmissibilityAxis.ADMISSIBLE, verification=VerificationAxis.SUPPORTED, evidence_basis="основание", confidence=1.0),
    ]
    view = aggregate_axes(admitted)

    assert view.admissibility is AdmissibilityAxis.CONDITIONAL, "агрегат выдал недопустимый допуск"
    assert view.evidence_span is None and view.evidence_basis is None
    assert "потолок условный" in view.notes, "понижение объяснено, а не спрятано"


def test_aggregate_never_yields_admissible_for_any_combination():
    """Ни одна комбинация допусков не даёт агрегату ``ADMISSIBLE``."""
    values = list(AdmissibilityAxis)
    for first in values:
        for second in values:
            views = [AxesView(admissibility=first), AxesView(admissibility=second)]
            assert aggregate_axes(views).admissibility is not AdmissibilityAxis.ADMISSIBLE, f"{first.value}+{second.value}"


def test_card_source_aggregation_keeps_ceiling_on_real_data(card):
    """На реальных карточных данных источник тоже не выдаётся за подтверждение."""
    for source in card.sources:
        assert source.axes is not None, source.source_name
        assert source.axes.admissibility is not AdmissibilityAxis.ADMISSIBLE, source.source_name


# ── сборщик ─────────────────────────────────────────────────────────


@pytest.fixture(scope="module")
def card():
    return KnowledgeCardBuilder().build("Аркаим")


def test_every_claim_of_card_has_axes(card):
    """У каждого утверждения собранной карточки есть проекция на шесть осей."""
    claims = [c for s in card.sources for c in s.claims]
    assert claims, "карточка без утверждений — проверять нечего"
    for claim in claims:
        assert claim.axes is not None, f"утверждение без осей: {claim.text[:40]}"
        assert isinstance(claim.axes, AxesView)


def test_every_source_of_card_has_axes(card):
    """У каждого источника карточки есть проекция на шесть осей."""
    for source in card.sources:
        assert source.axes is not None, f"источник без осей: {source.source_name}"


def test_card_claims_are_never_admissible(card):
    """Ни одно утверждение карточки не выдаётся за подтверждённое знание."""
    for source in card.sources:
        for claim in source.claims:
            assert claim.axes.admissibility is not AdmissibilityAxis.ADMISSIBLE


def test_card_does_not_invent_evidence(card):
    """Сборка не придумывает якорь, границу и основание."""
    for source in card.sources:
        for claim in source.claims:
            axes = claim.axes
            assert axes.evidence_span is None
            assert axes.evidence_scope is None
            assert axes.evidence_basis is None


def test_card_does_not_invent_nature(card):
    """Природа утверждения в карточке не различается — значит, и не выдумывается."""
    for source in card.sources:
        for claim in source.claims:
            assert claim.axes.nature is None


def test_legacy_category_survives_assembly(card):
    """Категория legacy-словаря не потерялась при сборке."""
    for source in card.sources:
        for claim in source.claims:
            assert claim.axes.legacy_category == claim.provenance.category.value
            assert claim.axes.legacy_level == claim.provenance.source_level.value


def test_source_ref_survives_assembly(card):
    """Ссылка на источник не потерялась."""
    for source in card.sources:
        for claim in source.claims:
            if claim.source_ref:
                assert claim.axes.admissibility in (
                    AdmissibilityAxis.CONDITIONAL,
                    AdmissibilityAxis.NOT_ADMISSIBLE,
                )


def test_axes_are_deterministic():
    """Две сборки дают одинаковые оси."""
    first = KnowledgeCardBuilder().build("Аркаим")
    second = KnowledgeCardBuilder().build("Аркаим")
    a = [c.axes.model_dump(mode="json") for s in first.sources for c in s.claims]
    b = [c.axes.model_dump(mode="json") for s in second.sources for c in s.claims]
    assert a == b


def test_author_intent_comes_as_its_own_source():
    """Намерение приходит отдельным источником, а не подменяет текст книги."""
    cave = KnowledgeCardBuilder().build("Пещера")
    intent_sources = [s for s in cave.sources if s.source_name == "author_intent"]
    assert intent_sources, "источник намерений не появился в карточке"
    source = intent_sources[0]
    assert source.claim_count >= 1
    for claim in source.claims:
        assert claim.source_ref.startswith("author_intent:")
        assert claim.axes.origin is OriginAxis.AUTHOR_INTENT
        assert claim.axes.admissibility is AdmissibilityAxis.CONDITIONAL
    # Намерение не должно выдаваться за подтверждённое знание.
    assert source.axes.admissibility is not AdmissibilityAxis.ADMISSIBLE


def test_author_intent_does_not_replace_book_claims():
    """Источник намерений не подменяет источник книги."""
    cave = KnowledgeCardBuilder().build("Пещера")
    book = next(s for s in cave.sources if s.source_name == "book")
    intent = next(s for s in cave.sources if s.source_name == "author_intent")
    assert book is not intent
    assert book.claims is not intent.claims
    for claim in intent.claims:
        assert not claim.source_ref.startswith("book:")


def test_card_serialization_keeps_axes():
    """Проекция осей попадает в сериализованную карточку."""
    payload = KnowledgeCardBuilder().build("Аркаим").to_dict()
    sources = payload["sources"]
    assert sources
    with_claims = [s for s in sources if s["claims"]]
    assert with_claims
    for source in with_claims:
        assert "axes" in source and source["axes"]
        for claim in source["claims"]:
            assert "axes" in claim and claim["axes"]
            assert "origin" in claim["axes"]
            assert "verification" in claim["axes"]
            assert "admissibility" in claim["axes"]


def test_source_aggregation_model_is_additive():
    """Новое поле не ломает прежний контракт модели."""
    source = SourceAggregation(
        source_name="book",
        provenance_category="AUTHOR_CANON",
    )
    assert source.axes is None
    source.axes = AxesView()
    assert source.axes.origin is None
