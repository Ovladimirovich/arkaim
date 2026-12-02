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
    AxesView,
    NatureAxis,
    OriginAxis,
    StandardClaim,
    VerificationAxis,
    has_supporting_evidence,
)

#: Имя источника карточки, в котором лежат авторские намерения.
AUTHOR_INTENT_SOURCE = "author_intent"

#: Имя источника карточки с фрагментами, подобранными поиском по сходству.
#: Сущность в таком абзаце упомянута, но привязка абзаца к сущности проектом
#: не подтверждена — значит, опираться на такой фрагмент нельзя.
SIMILAR_SOURCE = "book_similar"

#: Legacy-категории, означающие машинный вывод: без явного основания они
#: не могут считаться подтверждением.
MACHINE_DERIVED_CATEGORIES = frozenset(
    {
        "DERIVED",
        "SYSTEM_INTERPRETATION",
        "ARTISTIC_MODEL",
        "RECONSTRUCTION",
        "FUTURE_EXTRAPOLATION",
    }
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


def _admissibility(
    verification: VerificationAxis,
    *,
    origin: Optional[OriginAxis],
    evidence_span: Optional[str],
    evidence_basis: Optional[str],
) -> AdmissibilityAxis:
    """Допустимость по состоянию проверки **и** наличию подтверждающих данных.

    ``SUPPORTED`` сам по себе допуск не даёт: если обязательного якоря (для
    прямого утверждения) или основания (для вывода) нет, утверждение остаётся
    условно допустимым — его можно использовать с оговоркой, но нельзя выдавать
    за подтверждение. Так декларация статуса не становится основанием доверия.

    Правило живёт в ``axes.has_supporting_evidence`` и используется также
    валидатором: адаптер и проверка не могут расходиться.
    """
    if verification is VerificationAxis.SUPPORTED:
        return (
            AdmissibilityAxis.ADMISSIBLE
            if has_supporting_evidence(origin=origin, evidence_span=evidence_span, evidence_basis=evidence_basis)
            else AdmissibilityAxis.CONDITIONAL
        )
    if verification is VerificationAxis.PARTIAL:
        return AdmissibilityAxis.CONDITIONAL
    return AdmissibilityAxis.NOT_ADMISSIBLE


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
    admissible = _admissibility(
        verification,
        origin=origin,
        evidence_span=getattr(claim, "evidence_span", None),
        evidence_basis=getattr(claim, "evidence_basis", None),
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


def _origin_axis(value: object) -> Optional[OriginAxis]:
    """Разобрать значение оси происхождения из записи (None — не определено)."""
    if value in (None, ""):
        return None
    try:
        return OriginAxis(str(value))
    except ValueError:
        return None


def from_world_model_record(record: dict) -> StandardClaim:
    """Проекция записи World Model.

    У записи мира нет ни якоря, ни границы, ни основания, ни статуса
    проверки — поэтому проекция честно оставляет их пустыми, а статус
    проверки выводится из того, что запись вообще имеет подтверждаемое
    происхождение. Категория legacy сохраняется как есть: её перевод в
    нашу ось происхождения — решение человека, а не словаря.

    Stage 3 (пилот): если запись несёт явные добавляемые поля шести осей
    (``origin``, ``nature``, ``verification_status``, ``evidence_span``,
    ``evidence_scope``, ``evidence_basis``), они читаются напрямую. Наличие
    поля — не подтверждение его достоверности: значение ``None`` означает
    «не определено», не «отсутствует». Записи без новых полей используют
    прежнюю консервативную производную логику без автоматического перевода.

    Ось допустимости при этом не следует декларации: ``SUPPORTED`` без
    обязательных подтверждающих данных (якоря для прямого утверждения,
    основания для вывода) даёт ``CONDITIONAL``, а не ``ADMISSIBLE`` — см.
    ``_admissibility``.
    """
    category = record.get("provenance_category")
    level = record.get("source_level")
    description = record.get("description") or ""

    # Ось 1 (происхождение): явное значение, если запись его несёт, иначе —
    # консервативная производная из legacy-категории (без автоматического
    # перевода неоднозначных значений).
    if "origin" in record:
        origin = _origin_axis(record.get("origin"))
    else:
        origin = _origin_from_legacy(category)

    # Ось 2 (природа): явное значение, если запись его несёт.
    nature = _nature_from_legacy(record.get("nature"))

    # Ось 4 (проверка): явное значение, если запись его несёт; иначе —
    # консервативная производная (AUTHOR_CANON → PARTIAL, иначе UNVERIFIED).
    verification: Optional[VerificationAxis] = None
    if record.get("verification_status"):
        verification = _verification_from_legacy(record.get("verification_status"))
    if verification is None:
        verification = (
            VerificationAxis.PARTIAL
            if category == "AUTHOR_CANON"
            else VerificationAxis.UNVERIFIED
        )

    # Ось 6 (допустимость): выводится из состояния проверки И наличия
    # подтверждающих данных — декларативный SUPPORTED сам по себе допуск не даёт.
    admissible = _admissibility(
        verification,
        origin=origin,
        evidence_span=record.get("evidence_span"),
        evidence_basis=record.get("evidence_basis"),
    )

    return StandardClaim(
        id=str(record.get("id") or ""),
        text=description,
        origin=origin,
        nature=nature,
        verification=verification,
        admissibility=admissible,
        confidence=float(record.get("confidence") or 0.0),
        evidence_span=record.get("evidence_span") or None,
        evidence_scope=record.get("evidence_scope") or None,
        evidence_basis=record.get("evidence_basis") or None,
        # ``source_ref`` (точный указатель источника, напр. book:p_0016) имеет
        # приоритет над ``source`` (откуда выведена запись, напр. LANGUAGE.json).
        # Это необходимо для машинной проверки якоря (anchor_not_in_source).
        # Допуск (``_admissibility``) от source_ref не зависит; backward-compatible:
        # записи без ``source_ref`` используют ``source`` как раньше.
        source_ref=str(record.get("source_ref") or record.get("source") or ""),
        legacy_category=category,
        legacy_level=level,
        subject=str(record.get("id") or ""),
    )


def from_card_claim(claim: Any, source_name: str = "") -> AxesView:
    """Проекция утверждения Knowledge Card на шесть осей.

    Карточка знаний — **собиратель**, а не проверятель: она собирает
    утверждения из разных источников и хранит указатель на источник, но не
    производит дословных якорей и не проверяет утверждения. Поэтому:

    - ``nature`` остаётся ``None`` — карточка не различает сущность,
      характеристику и связь;
    - ``evidence_span`` / ``evidence_scope`` / ``evidence_basis`` остаются
      ``None`` — якоря, границы и основания у утверждения карточки нет, и
      придумывать их нельзя;
    - ``verification`` никогда не бывает ``SUPPORTED``: карточка не
      проверяет.

    Происхождение переносится только там, где решение однозначно:

    - источник ``author_intent`` — авторское намерение, это факт о
      происхождении, а не перевод словаря;
    - категория ``HYPOTHESIS`` — однозначное соответствие;
    - всё остальное остаётся ``None``: legacy-категория ``AUTHOR_CANON``
      смешивает дословную цитату и авторский канон, а перевод такого
      значения — решение человека, а не словаря.

    Допустимость выводится **консервативно**: подтверждённым (``ADMISSIBLE``)
    карточное утверждение быть не может, маши��ный вывод без основания —
    недопустим, а всё, что прослеживается до источника, — условно.
    """
    provenance = getattr(claim, "provenance", None)
    category = getattr(provenance, "category", None)
    category_value = getattr(category, "value", category)
    level = getattr(provenance, "source_level", None)
    level_value = getattr(level, "value", level)
    source_ref = str(getattr(claim, "source_ref", "") or "")
    confidence = float(getattr(provenance, "confidence", 0.0) or 0.0)
    if not source_name:
        # Имя источника — по префиксу ссылки: «book:chunk_x» → «book».
        source_name = source_ref.split(":", 1)[0] if ":" in source_ref else ""

    notes: list[str] = []
    origin: Optional[OriginAxis] = None
    if source_name == AUTHOR_INTENT_SOURCE:
        origin = OriginAxis.AUTHOR_INTENT
    else:
        origin = _origin_from_legacy(category_value)
        if origin is None and category_value:
            notes.append(
                "происхождение не переведено: legacy-категория неоднозначна"
            )

    # Проверка: карточка не проверяет утверждения.
    if source_name == SIMILAR_SOURCE:
        # Фрагмент подобран поиском; сам абзац сущности не привязан.
        verification = VerificationAxis.UNVERIFIED
    elif origin in (OriginAxis.HYPOTHESIS, OriginAxis.DEVELOPED):
        verification = VerificationAxis.UNVERIFIED
    elif source_ref.startswith("book:"):
        verification = VerificationAxis.PARTIAL
    else:
        verification = VerificationAxis.NOT_APPLICABLE

    # Допустимость: подтверждённым карточное утверждение не бывает.
    if source_name == SIMILAR_SOURCE:
        admissibility = AdmissibilityAxis.NOT_ADMISSIBLE
        notes.append(
            "связь фрагмента с сущностью не подтверждена — опираться нельзя"
        )
    elif origin in (OriginAxis.HYPOTHESIS, OriginAxis.DEVELOPED):
        admissibility = AdmissibilityAxis.NOT_ADMISSIBLE
    elif category_value in MACHINE_DERIVED_CATEGORIES:
        admissibility = AdmissibilityAxis.NOT_ADMISSIBLE
        notes.append("машинный вывод без явного основания — подтверждением не является")
    elif not source_ref:
        admissibility = AdmissibilityAxis.NOT_ADMISSIBLE
        notes.append("нет ссылки на источник")
    else:
        admissibility = AdmissibilityAxis.CONDITIONAL

    return AxesView(
        origin=origin,
        nature=None,
        verification=verification,
        admissibility=admissibility,
        confidence=confidence,
        evidence_span=None,
        evidence_scope=None,
        evidence_basis=None,
        legacy_category=category_value,
        legacy_level=level_value,
        notes="; ".join(notes),
    )


def aggregate_axes(views: list[AxesView]) -> AxesView:
    """Свести проекции в одну — по правилу слабейшего звена.

    Если хотя бы одно утверждение недопустимо, источник в целом не может
    быть подан как подтверждение: иначе неподтверждённый факт получит
    подтверждение за счёт соседа.

    **Потолок агрегата — ``CONDITIONAL``.** Сведённая проекция по построению не
    несёт собственных подтверждающих данных (``evidence_span`` / ``evidence_scope``
    / ``evidence_basis`` остаются ``None``), а допуск без них не выдаётся — тот же
    закон, что действует в адаптерах и в валидаторе. Без этого агрегат оставался бы
    обходом общей модели доверия: «все тезисы допущены, значит и источник
    подтверждён», хотя подтверждения у самого источника в нём нет.
    """
    if not views:
        return AxesView(notes="источник не содержит утверждений")
    if any(v.admissibility is AdmissibilityAxis.NOT_ADMISSIBLE for v in views):
        admissibility = AdmissibilityAxis.NOT_ADMISSIBLE
    else:
        # В том числе случай «все утверждения допущены»: потолок — условный.
        admissibility = AdmissibilityAxis.CONDITIONAL
    notes = "сведено по правилу слабейшего звена"
    if admissibility is AdmissibilityAxis.CONDITIONAL and all(
        v.admissibility is AdmissibilityAxis.ADMISSIBLE for v in views
    ):
        notes += "; все утверждения допущены, но сведённая проекция не несёт собственных подтверждающих данных — потолок условный"
    if any(v.verification is VerificationAxis.UNVERIFIED for v in views):
        verification = VerificationAxis.UNVERIFIED
    elif any(v.verification is VerificationAxis.PARTIAL for v in views):
        verification = VerificationAxis.PARTIAL
    else:
        verification = views[0].verification
    categories = {v.legacy_category for v in views if v.legacy_category}
    levels = {v.legacy_level for v in views if v.legacy_level}
    return AxesView(
        origin=None,
        nature=None,
        verification=verification,
        admissibility=admissibility,
        confidence=min((v.confidence for v in views), default=0.0),
        evidence_span=None,
        evidence_scope=None,
        evidence_basis=None,
        legacy_category=next(iter(categories)) if len(categories) == 1 else None,
        legacy_level=next(iter(levels)) if len(levels) == 1 else None,
        notes=notes,
    )


__all__ = [
    "SIMILAR_SOURCE",
    "aggregate_axes",
    "from_card_claim",
    "from_unified_claim",
    "from_world_development_claim",
    "from_world_model_record",
]
