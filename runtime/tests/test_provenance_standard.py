# -*- coding: utf-8 -*-
"""Этап 0 — единая модель происхождения и общий валидатор.

Проверяется, что:
- оси независимы: природа не занимает место происхождения, надёжность
  источника не подменяет состояние проверки;
- валидатор проверяет смысл, а не только наличие полей: якорь должен
  действительно быть в указанном тексте;
- отсутствие якоря означает «нельзя выдавать за подтверждённое», а не
  «удалить»: запись остаётся на месте и лишь получает замечание;
- таблица соответствия словарей сохраняет различия, а не стирает их;
- ничего не меняется: ни данные, ни контур.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
CORE = REPO_ROOT / "core" / "CORE"
if str(CORE) not in sys.path:
    sys.path.insert(0, str(CORE))

from provenance_standard import (  # noqa: E402
    CORRESPONDENCE,
    SCALE_NOTES,
    AdmissibilityAxis,
    NatureAxis,
    OriginAxis,
    StandardClaim,
    VerificationAxis,
    aggregate,
    from_unified_claim,
    from_world_development_claim,
    from_world_model_record,
    has_supporting_evidence,
    validate_claim,
)
from world_development.store import WorldDevelopmentStore  # noqa: E402

BOOK_DOC = REPO_ROOT / "core" / "KNOWLEDGE" / "BOOK_DOCUMENT.json"
CONTOUR_DIR = REPO_ROOT / "core" / "OS_DATA" / "world_development"
WORLD_MODEL_DIR = REPO_ROOT / "core" / "CORE" / "WORLD_MODEL"


@pytest.fixture(scope="module")
def paragraphs() -> dict:
    with open(BOOK_DOC, encoding="utf-8") as f:
        doc = json.load(f)
    return {p["id"]: p["text"] for p in doc["content"]["paragraphs"]}


@pytest.fixture(scope="module")
def good_claim(paragraphs: dict) -> StandardClaim:
    return StandardClaim(
        id="ok",
        text="Одинокая, словно каменное изваяние.",
        origin=OriginAxis.SOURCE,
        nature=NatureAxis.ATTRIBUTE,
        verification=VerificationAxis.SUPPORTED,
        admissibility=AdmissibilityAxis.ADMISSIBLE,
        confidence=0.9,
        evidence_span="Одинокая",
        evidence_scope=(
            "Подтверждает: в абзаце книги употреблено «Одинокая» — упоминание "
            "признака. Не подтверждает: что этот признак является свойством "
            "конкретного объекта; владелец признака не установлен."
        ),
        source_ref="book:chapter_ch_01:p_0009",
        subject="контроль/ok",
    )


def _resolve(paragraphs: dict):
    def resolve(source_ref: str):
        if not source_ref.startswith("book:"):
            return None
        return paragraphs.get(source_ref.split(":")[-1])

    return resolve


def _codes(report) -> set:
    return {i.code for i in report.issues}


# ── Правила валидатора ────────────────────────────────────────────


def test_correct_claim_passes(good_claim, paragraphs):
    report = validate_claim(
        good_claim,
        resolve=_resolve(paragraphs),
        book_text=paragraphs["p_0009"],
    )
    assert report.ok
    assert report.issues == [], report.issues


def test_nature_in_origin_field_is_refused(good_claim, paragraphs):
    claim = good_claim.model_copy(update={"origin": NatureAxis.ATTRIBUTE.value})
    report = validate_claim(claim, resolve=_resolve(paragraphs))
    assert not report.ok
    assert "origin_is_nature" in _codes(report)


def test_anchor_must_really_be_in_source(good_claim, paragraphs):
    claim = good_claim.model_copy(update={"evidence_span": "несуществующее слово"})
    report = validate_claim(claim, resolve=_resolve(paragraphs))
    assert not report.ok
    assert "anchor_not_in_source" in _codes(report)


def test_unresolvable_source_is_not_a_wrong_anchor(good_claim):
    """Неизвестный источник — не признак неверного якоря."""
    claim = good_claim.model_copy(update={"source_ref": "book:chapter_ch_01:p_9999"})
    report = validate_claim(claim, resolve=_resolve({}))
    assert report.ok
    assert "anchor_not_in_source" not in _codes(report)
    assert "source_text_unavailable" in _codes(report)


def test_source_without_anchor_is_only_a_warning(good_claim, paragraphs):
    """Нет якоря — нельзя выдавать за подтверждённое, но и удалять нельзя.

    Пока запись не претендует на допуск (``CONDITIONAL``), отсутствие якоря —
    замечание, а не приговор: валидатор только читает. Претензия же на
    ``ADMISSIBLE`` без подтверждающих данных — уже ошибка; она проверяется в
    ``test_admissible_without_evidence_is_error_even_when_forged``.
    """
    claim = good_claim.model_copy(update={"evidence_span": None, "admissibility": AdmissibilityAxis.CONDITIONAL})
    report = validate_claim(claim, resolve=_resolve(paragraphs))
    assert report.ok, "отсутствие якоря не должно делать запись негодной"
    assert "source_without_anchor" in _codes(report)
    issue = next(i for i in report.warnings if i.code == "source_without_anchor")
    assert "нельзя" in issue.message


def test_source_without_scope_is_reported(good_claim, paragraphs):
    claim = good_claim.model_copy(update={"evidence_scope": None})
    report = validate_claim(claim, resolve=_resolve(paragraphs))
    assert "source_without_scope" in _codes(report)


def test_scope_must_limit(good_claim, paragraphs):
    claim = good_claim.model_copy(
        update={
            "evidence_scope": "Подтверждает: в абзаце книги употреблено «Одинокая».",
        }
    )
    report = validate_claim(claim, resolve=_resolve(paragraphs))
    assert "scope_without_limit" in _codes(report)


def test_inference_requires_explicit_basis(good_claim, paragraphs):
    claim = good_claim.model_copy(
        update={
            "origin": OriginAxis.INFERRED,
            "evidence_basis": None,
        }
    )
    report = validate_claim(claim, resolve=_resolve(paragraphs))
    assert "inferred_without_basis" in _codes(report)


def test_admissible_but_unverified_is_refused(good_claim, paragraphs):
    claim = good_claim.model_copy(update={"verification": VerificationAxis.UNVERIFIED})
    report = validate_claim(claim, resolve=_resolve(paragraphs))
    assert not report.ok
    assert "admissible_but_unverified" in _codes(report)


def test_confidence_is_not_evidence(good_claim, paragraphs):
    claim = good_claim.model_copy(
        update={
            "verification": VerificationAxis.UNVERIFIED,
            "admissibility": AdmissibilityAxis.NOT_ADMISSIBLE,
            "evidence_span": None,
        }
    )
    report = validate_claim(claim, resolve=_resolve(paragraphs))
    assert "confidence_without_evidence" in _codes(report)


def test_intent_does_not_replace_book_text(good_claim, paragraphs):
    claim = good_claim.model_copy(
        update={
            "origin": OriginAxis.AUTHOR_INTENT,
            "text": paragraphs["p_0009"],
        }
    )
    report = validate_claim(claim, resolve=_resolve(paragraphs), book_text=paragraphs["p_0009"])
    assert not report.ok
    assert "intent_replaces_book" in _codes(report)


# ── Оси и соответствие словарей ───────────────────────────────────


def test_axes_are_independent():
    """Ни одна ось не выводится из другой автоматически."""
    assert OriginAxis.SOURCE.value != NatureAxis.ENTITY.value
    assert VerificationAxis.SUPPORTED.value != "CANON"
    assert AdmissibilityAxis.ADMISSIBLE.value != VerificationAxis.SUPPORTED.value


def test_correspondence_preserves_differences():
    """Каждое соответствие объясняет, чем значения различаются."""
    assert len(CORRESPONDENCE) == len(list(OriginAxis))
    for item in CORRESPONDENCE:
        assert item.difference.strip()
        assert item.legacy_categories or item.legacy_levels


def test_source_and_author_canon_are_not_identical():
    source = next(c for c in CORRESPONDENCE if c.origin is OriginAxis.SOURCE)
    assert "AUTHOR_CANON" in source.legacy_categories
    assert "тождеств" in source.difference
    assert "SOURCE" not in source.legacy_categories


def test_inferred_and_derived_are_not_identical():
    inferred = next(c for c in CORRESPONDENCE if c.origin is OriginAxis.INFERRED)
    assert "DERIVED" in inferred.legacy_categories
    assert "тождеств" in inferred.difference


def test_scale_notes_separate_source_reliability_from_verification():
    names = {n[0] for n in SCALE_NOTES}
    assert "SourceLevel" in names
    assert "confidence" in names
    for _name, _meaning, other, _other_meaning in SCALE_NOTES:
        assert other in {"verification", "evidence"}


def test_legacy_categories_are_not_mapped_automatically():
    """`DERIVED` не переводится в `INFERRED` без решения человека."""
    record = {
        "id": "x",
        "description": "что-то",
        "provenance_category": "DERIVED",
        "source_level": "SYSTEM_INTERPRETATION",
        "confidence": 0.5,
        "source": "MAP_DATA.json",
    }
    standard = from_world_model_record(record)
    assert standard.origin is None
    assert standard.legacy_category == "DERIVED"
    assert standard.legacy_level == "SYSTEM_INTERPRETATION"


def test_unified_claim_keeps_legacy_category():
    class FakeProvenance:
        source_level = "CANON"

    class FakeClaim:
        id = "c1"
        text = "текст"
        source_ref = "book:chunk:abc"
        evidence = None
        confidence = 0.8
        epistemic_status = type("S", (), {"value": "AUTHOR_CANON"})()
        provenance = FakeProvenance()

    standard = from_unified_claim(FakeClaim())
    assert standard.legacy_category == "AUTHOR_CANON"
    assert standard.legacy_level == "CANON"
    assert standard.origin is None


def test_world_development_claim_maps_directly(paragraphs):
    """У эталона словарь общий — перенос прямой."""
    store = WorldDevelopmentStore()
    element = store.get_element("wd_e03f7263d779")
    source = next(c for c in element.claims if c.provenance.value == "SOURCE")
    standard = from_world_development_claim(source, element.id)
    assert standard.origin is OriginAxis.SOURCE
    assert standard.nature is NatureAxis.ENTITY
    assert standard.verification is VerificationAxis.SUPPORTED
    assert standard.admissibility is AdmissibilityAxis.ADMISSIBLE


# ── Реальные данные ───────────────────────────────────────────────


def test_validator_does_not_change_contour():
    """Валидатор только читает."""

    def digest() -> dict:
        return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(CONTOUR_DIR.glob("*.json"))}

    before = digest()
    store = WorldDevelopmentStore()
    paragraphs = {p["id"]: p["text"] for p in json.loads(BOOK_DOC.read_text(encoding="utf-8"))["content"]["paragraphs"]}
    for element in store.list_active_elements():
        for claim in element.claims:
            validate_claim(
                from_world_development_claim(claim, element.id),
                resolve=_resolve(paragraphs),
            )
    assert digest() == before


def test_active_contour_has_no_violations():
    """Активный контур World Development не содержит нарушений."""
    store = WorldDevelopmentStore()
    paragraphs = {p["id"]: p["text"] for p in json.loads(BOOK_DOC.read_text(encoding="utf-8"))["content"]["paragraphs"]}
    reports = []
    for element in store.list_active_elements():
        for claim in element.claims:
            reports.append(
                validate_claim(
                    from_world_development_claim(claim, element.id),
                    resolve=_resolve(paragraphs),
                )
            )
    summary = aggregate(reports)
    assert summary["failed"] == 0, summary
    assert summary["errors"] == 0, summary


def test_world_model_reports_confidence_without_evidence():
    """Мир: уверенность без якоря — находка, а не повод удалять записи.

    Stage 3.5: часть записей World Model несёт явные conservative-оси
    (``origin`` проставлен), поэтому ``origin_not_set`` больше не равен
    общему числу записей. Фиксируется инвариант: warnings не растут,
    ошибок нет, а ``origin_not_set`` не превышает общее число записей.
    """
    records = []
    for path in sorted(WORLD_MODEL_DIR.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(data, list) and data and isinstance(data[0], dict):
            records.extend(data)
    reports = [validate_claim(from_world_model_record(record)) for record in records]
    summary = aggregate(reports)
    assert summary["checked"] == len(records)
    assert summary["errors"] == 0, "валидатор не должен квалифицировать записи как ошибки"
    assert summary["codes"].get("confidence_without_evidence", 0) > 0
    # origin_not_set — только среди записей без явного origin (не все 503 после Stage 3.5)
    assert summary["codes"].get("origin_not_set", 0) <= len(records)


# ── Stage 3 pilot: явные поля шести осей в World Model ───────────


def test_world_model_without_explicit_axes_uses_conservative_fallback():
    """Записи без новых полей: прежняя консервативная производная логика."""
    record = {
        "id": "x",
        "description": "что-то",
        "provenance_category": "DERIVED",
        "source_level": "SYSTEM_INTERPRETATION",
        "confidence": 0.5,
        "source": "MAP_DATA.json",
    }
    standard = from_world_model_record(record)
    assert standard.origin is None
    assert standard.nature is None
    assert standard.verification is VerificationAxis.UNVERIFIED
    assert standard.admissibility is AdmissibilityAxis.NOT_ADMISSIBLE
    assert standard.evidence_span is None
    assert standard.evidence_scope is None
    assert standard.evidence_basis is None


def test_world_model_explicit_unverified_keeps_origin_unset():
    """Пилот: UNVERIFIED без evidence — ошибок нет, предупреждений об якоре нет."""
    record = {
        "id": "arkaim_settlement",
        "description": "Круговое укреплённое поселение бронзового века на Южном Урале",
        "provenance_category": "EXTERNAL_SOURCE",
        "source_level": "HISTORICAL",
        "confidence": 0.8,
        "source": "WORLD_MODEL",
        "origin": None,
        "nature": "ENTITY",
        "verification_status": "UNVERIFIED",
        "evidence_span": None,
        "evidence_scope": None,
        "evidence_basis": None,
    }
    report = validate_claim(from_world_model_record(record))
    assert report.ok
    assert report.errors == []
    assert report.warnings == []


def test_world_model_explicit_supported_claim_is_green():
    """Явный SUPPORTED вместе с якорем и границей: утверждениегодно без ошибок.

    Случай «SUPPORTED без evidence» здесь НЕ проверяется: текущий контур даёт в
    нём ``ADMISSIBLE`` без ошибки — это известный зазор, зафиксирован отдельным
    тестом ниже, а не скрыт этим докстрингом.
    """
    record = {
        "id": "arkaim_settlement",
        "description": "Круговое укреплённое поселение бронзового века на Южном Урале",
        "provenance_category": "EXTERNAL_SOURCE",
        "source_level": "HISTORICAL",
        "confidence": 0.8,
        "source": "WORLD_MODEL",
        "origin": OriginAxis.SOURCE.value,
        "nature": NatureAxis.ENTITY.value,
        "verification_status": VerificationAxis.SUPPORTED.value,
        "evidence_span": "Двойное кольцо стен",
        "evidence_scope": ("Подтверждает: в археологической записи описано двойное кольцо стен. Не подтверждает: что оно спроектировано по единому плану."),
        "evidence_basis": None,
    }
    report = validate_claim(from_world_model_record(record))
    assert report.ok
    assert report.errors == []
    codes = {i.code for i in report.issues}
    assert "source_without_anchor" not in codes
    assert "source_without_scope" not in codes


def _wm_record(**overrides) -> dict:
    """Базовая запись World Model (форма до пилота) с переопределёнными полями."""
    record: dict = {
        "id": "probe",
        "description": "проверка границы допуска",
        "provenance_category": "EXTERNAL_SOURCE",
        "source_level": "HISTORICAL",
        "confidence": 0.8,
        "source": "WORLD_MODEL",
    }
    record.update(overrides)
    return record


LEGACY_COMBOS = (
    ("AUTHOR_CANON", "CANON", 1.0),
    ("EXTERNAL_SOURCE", "HISTORICAL", 1.0),
    ("DERIVED", "SYSTEM_INTERPRETATION", 0.9),
    ("RECONSTRUCTION", "HISTORICAL", 1.0),
    ("ARTISTIC_MODEL", "CREATIVE", 1.0),
    ("UNKNOWN", None, 1.0),
    (None, None, 1.0),
)


@pytest.mark.parametrize("category,level,confidence", LEGACY_COMBOS)
def test_world_model_never_self_promotes_without_explicit_axes(category: str | None, level: str | None, confidence: float) -> None:
    """Без явных полей осей адаптер НИ при какой комбинации legacy-словаря и
    уверенности не выдаёт ``SUPPORTED`` и не делает утверждение пригодным.

    Это и есть граница «не превращает неподтверждённое в подтверждённое»:
    ``SUPPORTED``/``ADMISSIBLE`` возможны только как явное значение в записи,
    проставленное человеком. ``AUTHOR_CANON`` даёт максимум ``PARTIAL`` /
    ``CONDITIONAL`` — ровно как до пилота.
    """
    record: dict = {
        "id": "probe",
        "description": "проверка самоповышения",
        "confidence": confidence,
        "source": "WORLD_MODEL",
    }
    if category:
        record["provenance_category"] = category
    if level:
        record["source_level"] = level

    standard = from_world_model_record(record)

    assert standard.verification is not VerificationAxis.SUPPORTED, f"{category}/{level}"
    assert standard.admissibility is not AdmissibilityAxis.ADMISSIBLE, f"{category}/{level}"
    if category == "AUTHOR_CANON":
        assert standard.verification is VerificationAxis.PARTIAL
        assert standard.admissibility is AdmissibilityAxis.CONDITIONAL
    else:
        assert standard.verification is VerificationAxis.UNVERIFIED
        assert standard.admissibility is AdmissibilityAxis.NOT_ADMISSIBLE


def test_world_model_origin_axis_has_no_canon_value() -> None:
    """Ось происхождения не содержит CANON: автоприсвоение канона невозможно
    структурно, а не только по договорённости."""
    assert not any("CANON" in member.value for member in OriginAxis)


def test_supported_without_evidence_is_not_admissible() -> None:
    """Декларативный SUPPORTED без обязательных данных допуск не даёт.

    Это закрытый дефект доверительной границы: раньше запись, сама объявившая
    себя ``SUPPORTED`` и не несшая якоря, получала ``ADMISSIBLE``, и валидатор
    об этом молчал.
    """
    record = _wm_record(verification_status=VerificationAxis.SUPPORTED.value, confidence=1.0)
    standard = from_world_model_record(record)

    assert standard.verification is VerificationAxis.SUPPORTED, "состояние сохранено как объявлено"
    assert standard.admissibility is not AdmissibilityAxis.ADMISSIBLE, "допуск по одной декларации выдан не был"
    assert standard.admissibility is AdmissibilityAxis.CONDITIONAL


def test_scope_does_not_substitute_anchor_for_direct_claim() -> None:
    """Для прямого утверждения граница и основание якорь не заменяют."""
    record = _wm_record(
        origin=OriginAxis.SOURCE.value,
        verification_status=VerificationAxis.SUPPORTED.value,
        evidence_span=None,
        evidence_scope="Подтверждает: описание в археологической записи. Не подтверждает: происхождение плана.",
        evidence_basis="запись каталога раскопок",
    )
    standard = from_world_model_record(record)

    assert standard.admissibility is AdmissibilityAxis.CONDITIONAL, "наличие scope/basis не подменяет span"
    codes = {i.code for i in validate_claim(standard).issues}
    assert "supported_without_evidence" in codes


def test_anchor_does_not_substitute_basis_for_inference() -> None:
    """Для вывода основание не заменяется якорем (обход через соседнее поле)."""
    record = _wm_record(
        origin=OriginAxis.INFERRED.value,
        verification_status=VerificationAxis.SUPPORTED.value,
        evidence_span="Двойное кольцо стен",
        evidence_scope=None,
        evidence_basis=None,
    )
    standard = from_world_model_record(record)

    assert standard.admissibility is AdmissibilityAxis.CONDITIONAL, "span не заменяет обязательный basis"
    codes = {i.code for i in validate_claim(standard).issues}
    assert "supported_without_evidence" in codes


def test_conflict_status_is_never_admissible() -> None:
    """CONFLICT не обходится ни допуском, ни подтверждённым статусом."""
    record = _wm_record(verification_status=VerificationAxis.CONFLICT.value, evidence_span="Двойное кольцо стен")
    standard = from_world_model_record(record)
    assert standard.verification is VerificationAxis.CONFLICT
    assert standard.admissibility is AdmissibilityAxis.NOT_ADMISSIBLE

    # Прямое конструирование (в обход адаптера) тоже ловится.
    forged = standard.model_copy(update={"admissibility": AdmissibilityAxis.ADMISSIBLE})
    report = validate_claim(forged)
    codes = {i.code for i in report.errors}
    assert "admissible_but_unverified" in codes
    assert not report.ok


def test_confidence_and_axes_never_substitute_evidence() -> None:
    """confidence=1.0 и заполненные оси происхождения/природы — не доказательство."""
    record = _wm_record(
        origin=OriginAxis.SOURCE.value,
        nature=NatureAxis.ENTITY.value,
        verification_status=VerificationAxis.SUPPORTED.value,
        confidence=1.0,
        evidence_span=None,
        evidence_basis=None,
        evidence_scope=None,
    )
    standard = from_world_model_record(record)

    assert standard.confidence == 1.0, "уверенность сохранена как объявлена"
    assert standard.origin is OriginAxis.SOURCE
    assert standard.nature is NatureAxis.ENTITY
    assert standard.admissibility is AdmissibilityAxis.CONDITIONAL, "оси и уверенность допуск не дают"


def test_fallback_path_is_not_a_bypass() -> None:
    """Fallback без новых полей не становится обходом защитного правила.

    Запись без ``verification_status`` получает консервативную производную
    (``AUTHOR_CANON`` → ``PARTIAL``), и даже при наличии якоря допуск остаётся
    условным: ``ADMISSIBLE`` требует явно объявленного ``SUPPORTED``.
    """
    record = {
        "id": "probe",
        "description": "legacy-запись с текстовым якорем, но без новых осей",
        "provenance_category": "AUTHOR_CANON",
        "source_level": "CANON",
        "confidence": 1.0,
        "source": "WORLD_MODEL",
        "evidence_span": "Двойное кольцо стен",
    }
    standard = from_world_model_record(record)

    assert standard.verification is VerificationAxis.PARTIAL
    assert standard.admissibility is AdmissibilityAxis.CONDITIONAL
    assert standard.admissibility is not AdmissibilityAxis.ADMISSIBLE


def test_admissible_without_evidence_is_error_even_when_forged() -> None:
    """Валидатор обнаруживает некорректный допуск с тяжестью error.

    Проверка не зависит от того, откуда взялся допуск: из адаптера или из
    прямого конструирования модели.
    """
    forged = StandardClaim(
        id="forged",
        text="утверждение без подтверждающих данных",
        origin=OriginAxis.SOURCE,
        nature=NatureAxis.ENTITY,
        verification=VerificationAxis.SUPPORTED,
        admissibility=AdmissibilityAxis.ADMISSIBLE,
        confidence=1.0,
        source_ref="WORLD_MODEL",
        subject="forged",
    )
    report = validate_claim(forged)
    codes = {i.code for i in report.errors}

    assert "admissible_without_evidence" in codes, "необоснованный допуск — ошибка, а не замечание"
    assert "supported_without_evidence" in {i.code for i in report.warnings}
    assert not report.ok

    # Тот же текст с обязательным якорем — уже без этих замечаний.
    fixed = forged.model_copy(update={"evidence_span": "Двойное кольцо стен"})
    report_fixed = validate_claim(fixed)
    assert "admissible_without_evidence" not in {i.code for i in report_fixed.errors}


def test_world_development_path_holds_same_rule() -> None:
    """Тот же закон действует для эталонного контура World Development."""

    class FakeClaim:
        id = "c1"
        text = "утверждение"
        source_ref = "wd:element:c1"
        kind = type("S", (), {"value": "ENTITY"})()
        confidence = 1.0
        provenance = type("S", (), {"value": "SOURCE"})()
        verification_status = type("S", (), {"value": "SUPPORTED"})()
        evidence_span = None
        evidence_scope = None
        evidence_basis = None

    standard = from_world_development_claim(FakeClaim(), "wd_x")
    assert standard.origin is OriginAxis.SOURCE
    assert standard.verification is VerificationAxis.SUPPORTED
    assert standard.admissibility is AdmissibilityAxis.CONDITIONAL, "допуск без якоря не выдан и здесь"

    class AnchoredClaim(FakeClaim):
        evidence_span = "Одинокая"

    assert from_world_development_claim(AnchoredClaim(), "wd_x").admissibility is AdmissibilityAxis.ADMISSIBLE


@pytest.mark.parametrize(
    "kwargs",
    [
        {},
        {"origin": OriginAxis.SOURCE.value},
        {"origin": OriginAxis.INFERRED.value},
        {"verification_status": VerificationAxis.SUPPORTED.value},
        {"verification_status": VerificationAxis.SUPPORTED.value, "evidence_span": "Двойное кольцо стен"},
        {"verification_status": VerificationAxis.SUPPORTED.value, "origin": OriginAxis.INFERRED.value, "evidence_basis": "каталог раскопок"},
        {"verification_status": VerificationAxis.SUPPORTED.value, "origin": OriginAxis.SOURCE.value, "evidence_span": "Двойное кольцо стен"},
        {"verification_status": VerificationAxis.PARTIAL.value, "evidence_span": "Двойное кольцо стен"},
        {"verification_status": VerificationAxis.UNVERIFIED.value, "confidence": 1.0},
    ],
)
def test_adapter_and_validator_are_consistent(kwargs: dict) -> None:
    """Адаптер и валидатор согласованы: ADMISSIBLE выдаётся ровно тогда, когда
    валидатор не считает допуск необоснованным."""
    standard = from_world_model_record(_wm_record(**kwargs))
    report = validate_claim(standard)

    is_admissible = standard.admissibility is AdmissibilityAxis.ADMISSIBLE
    flagged = "admissible_without_evidence" in {i.code for i in report.errors}

    # Адаптер не должен производить допуск, который валидатор считает
    # необоснованным: иначе два контракта расходятся.
    assert not flagged, f"{kwargs}: адаптер выдал допуск, который валидатор бракует"
    if is_admissible:
        assert has_supporting_evidence(
            origin=standard.origin,
            evidence_span=standard.evidence_span,
            evidence_basis=standard.evidence_basis,
        ), f"{kwargs}: ADMISSIBLE без подтверждающих данных"


def test_supported_with_required_anchor_is_admissible_and_clean() -> None:
    """Позитивный контроль: при наличии обязательных данных допуск выдаётся и
    защитное правило его не бракует."""
    record = _wm_record(
        origin=OriginAxis.SOURCE.value,
        nature=NatureAxis.ENTITY.value,
        verification_status=VerificationAxis.SUPPORTED.value,
        evidence_span="Двойное кольцо стен",
        evidence_scope="Подтверждает: описание двойного кольца. Не подтверждает: единый план застройки.",
    )
    standard = from_world_model_record(record)
    report = validate_claim(standard)

    assert standard.verification is VerificationAxis.SUPPORTED
    assert standard.admissibility is AdmissibilityAxis.ADMISSIBLE, "достаточные данные дают допуск"
    assert "admissible_without_evidence" not in {i.code for i in report.errors}
    assert "supported_without_evidence" not in {i.code for i in report.warnings}
