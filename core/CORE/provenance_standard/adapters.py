"""Проекции существующих моделей в единую модель происхождения.

Проекция **ничего не меняет** в исходных данных: она читает существующие
записи и приводит их к общей форме для проверки. Ни одна legacy-категория
не переводится в нашу ось происхождения автоматически — там, где решение
неоднозначно, остаётся ``None`` и появляется замечание.
"""

from __future__ import annotations

from typing import Any, Optional

from .axes import (
    AdmissibilityAxis,
    NatureAxis,
    OriginAxis,
    StandardClaim,
    VerificationAxis,
)

#: Наши значения происхождения → значения legacy-словаря.
_ORIGIN_TO_LEGACY = {
    OriginAxis.SOURCE: ("AUTHOR_CANON", "CANON"),
    OriginAxis.AUTHOR_INTENT: ("AUTHOR_CANON", "AUTHOR_INTERPRETATION"),
    OriginAxis.INFERRED: ("DERIVED", "SYSTEM_INTERPRETATION"),
    OriginAxis.HYPOTHESIS: ("HYPOTHESIS", "USER_HYPOTHESIS"),
    OriginAxis.DEVELOPED: ("ARTISTIC_MODEL", "AUTHOR_INTERPRETATION"),
}


def _origin_from_legacy(category: Optional[str]) -> Optional[OriginAxis]:
    """Однозначное соответствие legacy-категории нашей оси.

    Перевод выполняется только там, где значения совпадают по смыслу
    буквально. ``DERIVED`` и ``SYSTEM_INTERPRETATION`` намеренно не
    переводятся: они означают «выведено», но не требуют явного основания.
    """
    if not category:
        return None
    if category == "HYPOTHESIS":
        return OriginAxis.HYPOTHESIS
    return None


def _nature_from_legacy(value: Optional[str]) -> Optional[NatureAxis]:
    if not value:
        return None
    try:
        return NatureAxis(value)
    except ValueError:
        return None


def _verification_from_legacy(value: Optional[str]) -> VerificationAxis:
    if not value:
        return VerificationAxis.NOT_APPLICABLE
    try:
        return VerificationAxis(value)
    except ValueError:
        return VerificationAxis.NOT_APPLICABLE


def from_world_development_claim(claim: Any, element_id: str = "") -> StandardClaim:
    """Проекция утверждения World Development.

    Здесь словарь общий (это эталон), поэтому происхождение переносится
    напрямую, без догадок.
    """
    origin = None
    raw_origin = getattr(claim.provenance, "value", str(claim.provenance))
    try:
        origin = OriginAxis(raw_origin)
    except ValueError:
        origin = None

    verification = _verification_from_legacy(
        getattr(getattr(claim, "verification_status", None), "value", None)
    )
    admissible = (
        AdmissibilityAxis.ADMISSIBLE
        if verification is VerificationAxis.SUPPORTED
        else AdmissibilityAxis.CONDITIONAL
        if verification is VerificationAxis.PARTIAL
        else AdmissibilityAxis.NOT_ADMISSIBLE
    )
    legacy = _ORIGIN_TO_LEGACY.get(origin, (None, None))

    return StandardClaim(
        id=claim.id,
        text=getattr(claim, "text", "") or "",
        origin=origin,
        nature=_nature_from_legacy(getattr(getattr(claim, "kind", None), "value", None)),
        verification=verification,
        admissibility=admissible,
        confidence=float(getattr(claim, "confidence", 0.0) or 0.0),
        evidence_span=getattr(claim, "evidence_span", None),
        evidence_scope=getattr(claim, "evidence_scope", None),
        evidence_basis=getattr(claim, "evidence_basis", None),
        source_ref=getattr(claim, "source_ref", "") or "",
        legacy_category=legacy[0],
        legacy_level=legacy[1],
        subject=element_id or claim.id,
    )


def from_unified_claim(claim: Any) -> StandardClaim:
    """Проекция ``UnifiedClaim`` из narrative_engine.

    ``epistemic_status`` — чужой словарь, поэтому он переносится в
    ``legacy_category``, а наша ось происхождения остаётся неопределённой:
    автоматический перевод «выведено» в «выведено с основанием» был бы
    решением за автора.
    """
    category = getattr(getattr(claim, "epistemic_status", None), "value", None)
    level = getattr(getattr(claim, "provenance", None), "source_level", None)
    level_value = getattr(level, "value", level)

    verification = VerificationAxis.NOT_APPLICABLE
    admissible = AdmissibilityAxis.NOT_ADMISSIBLE
    evidence = getattr(claim, "evidence", None)
    if evidence:
        verification = VerificationAxis.PARTIAL
        admissible = AdmissibilityAxis.CONDITIONAL

    return StandardClaim(
        id=getattr(claim, "id", "") or "",
        text=getattr(claim, "text", "") or "",
        origin=_origin_from_legacy(category),
        nature=None,
        verification=verification,
        admissibility=admissible,
        confidence=float(getattr(claim, "confidence", 0.0) or 0.0),
        evidence_span=evidence,
        evidence_scope=None,
        evidence_basis=None,
        source_ref=getattr(claim, "source_ref", "") or "",
        legacy_category=category,
        legacy_level=level_value,
        subject=getattr(claim, "id", "") or "",
    )


def from_world_model_record(record: dict) -> StandardClaim:
    """Проекция записи World Model.

    У записи мира нет ни якоря, ни границы, ни основания, ни статуса
    проверки — поэтому проекция честно оставляет их пустыми, а статус
    проверки выводится из того, что запись вообще имеет подтверждаемое
    происхождение. Категория legacy сохраняется как есть: её перевод в
    нашу ось происхождения — решение человека, а не словаря.
    """
    category = record.get("provenance_category")
    level = record.get("source_level")
    description = record.get("description") or ""

    origin = _origin_from_legacy(category)
    verification = VerificationAxis.UNVERIFIED
    admissible = AdmissibilityAxis.NOT_ADMISSIBLE
    if category == "AUTHOR_CANON":
        verification = VerificationAxis.PARTIAL
        admissible = AdmissibilityAxis.CONDITIONAL

    return StandardClaim(
        id=str(record.get("id") or ""),
        text=description,
        origin=origin,
        nature=None,
        verification=verification,
        admissibility=admissible,
        confidence=float(record.get("confidence") or 0.0),
        evidence_span=None,
        evidence_scope=None,
        evidence_basis=None,
        source_ref=str(record.get("source") or ""),
        legacy_category=category,
        legacy_level=level,
        subject=str(record.get("id") or ""),
    )


__all__ = [
    "from_unified_claim",
    "from_world_development_claim",
    "from_world_model_record",
]
