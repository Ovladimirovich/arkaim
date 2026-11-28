# -*- coding: utf-8 -*-
"""Защитная конструкция на «настоящих» случаях доказательств.

Отличие от остальных тестов контура: здесь проверяются сценарии, которых пока
нет в реальных данных World Model (ни одна из 503 записей не объявляет
``SUPPORTED`` и не находится в ``CONFLICT``). Кейсы собираются во временных
фикстурах — основной мир не изменяется.

Что доказывается:
- система умеет выдавать допуск, когда подтверждающие данные действительно есть
  (иначе защита превратилась бы во всезапрет);
- якорь проверяется по существу — по тексту источника, а не по факту наличия поля;
- декларация без данных не получает допуска;
- ``CONFLICT`` не обходится ни через статус, ни через соседа по источнику;
- пограничные формулировки (граница без ограничения) не остаются незамеченными.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
CORE = REPO_ROOT / "core" / "CORE"
if str(CORE) not in sys.path:
    sys.path.insert(0, str(CORE))

from provenance_standard import (  # noqa: E402
    AdmissibilityAxis,
    NatureAxis,
    OriginAxis,
    VerificationAxis,
    aggregate_axes,
    from_world_model_record,
    validate_claim,
)
from provenance_standard.axes import AxesView  # noqa: E402

BOOK_DOC = REPO_ROOT / "core" / "KNOWLEDGE" / "BOOK_DOCUMENT.json"


def _paragraphs() -> dict[str, str]:
    doc = json.loads(BOOK_DOC.read_text(encoding="utf-8"))
    return {p["id"]: p["text"] for p in doc["content"]["paragraphs"]}


PARAGRAPHS = _paragraphs()
PARA_ID, PARA_TEXT = sorted(PARAGRAPHS.items())[0]

#: Точная подстрока реального абзаца — «настоящий» якорь.
REAL_ANCHOR = PARA_TEXT[5:40].strip()
SOURCE_REF = f"book:{PARA_ID}"


def _resolve(ref: str) -> str | None:
    if not ref or ":" not in ref:
        return None
    return PARAGRAPHS.get(ref.split(":", 1)[1])


def _record(**overrides) -> dict:
    record: dict = {
        "id": "case",
        "description": "Проверяемое утверждение о мире.",
        "provenance_category": "EXTERNAL_SOURCE",
        "source_level": "HISTORICAL",
        "confidence": 0.8,
        "source": SOURCE_REF,
        "origin": OriginAxis.SOURCE.value,
        "nature": NatureAxis.ENTITY.value,
        "verification_status": VerificationAxis.SUPPORTED.value,
        "evidence_span": REAL_ANCHOR,
        "evidence_scope": "Подтверждает: фрагмент присутствует в абзаце. Не подтверждает: что описывает весь объект.",
    }
    record.update(overrides)
    return record


def test_fixture_anchor_really_is_in_the_book_paragraph() -> None:
    """Санитарная проверка фикстуры: якорь действительно взят из текста книги."""
    assert REAL_ANCHOR
    assert REAL_ANCHOR.lower() in PARA_TEXT.lower()


def test_supported_with_real_anchor_is_admissible_and_clean() -> None:
    """Позитивный путь: настоящее подтверждение даёт настоящую опору.

    Если бы этот кейс не проходил, защита была бы запретом, а не различением.
    """
    standard = from_world_model_record(_record())
    report = validate_claim(standard, resolve=_resolve)

    assert standard.verification is VerificationAxis.SUPPORTED
    assert standard.admissibility is AdmissibilityAxis.ADMISSIBLE, "подтверждённые данные должны допускать опору"
    assert report.errors == [], report.errors
    assert report.warnings == [], report.warnings


def test_supported_without_anchor_is_not_admissible() -> None:
    standard = from_world_model_record(_record(evidence_span=None))
    report = validate_claim(standard, resolve=_resolve)

    assert standard.admissibility is AdmissibilityAxis.CONDITIONAL
    codes = {i.code for i in report.issues}
    assert "supported_without_evidence" in codes
    assert "source_without_anchor" in codes


def test_supported_with_absent_anchor_is_a_hard_error() -> None:
    """Якорь «для вида» ловится: проверка идёт по тексту источника."""
    standard = from_world_model_record(_record(evidence_span="слова которых в абзаце никогда не было"))
    report = validate_claim(standard, resolve=_resolve)

    assert "anchor_not_in_source" in {i.code for i in report.errors}
    assert not report.ok


def test_anchor_check_does_not_run_when_source_unreachable() -> None:
    """Недоступный источник — не признак неверного якоря (и не разрешение)."""
    standard = from_world_model_record(_record(source="unknown:chunk_zz"))
    report = validate_claim(standard, resolve=_resolve)

    codes = {i.code for i in report.issues}
    assert "anchor_not_in_source" not in codes
    assert "source_text_unavailable" in codes
    assert standard.admissibility is AdmissibilityAxis.ADMISSIBLE, "допуск остаётся, но проверка якоря не выполнена"


def test_unverified_declaration_never_becomes_support() -> None:
    for status in (VerificationAxis.UNVERIFIED, VerificationAxis.NOT_APPLICABLE, VerificationAxis.CONFLICT):
        standard = from_world_model_record(_record(verification_status=status.value))
        assert standard.admissibility is AdmissibilityAxis.NOT_ADMISSIBLE, status.value


def test_conflict_never_bypasses_through_neighbor() -> None:
    """Конфликтующий тезис не «заражает» допуском и не получает его сам."""
    conflict = AxesView(admissibility=AdmissibilityAxis.NOT_ADMISSIBLE, verification=VerificationAxis.CONFLICT)
    admitted = AxesView(admissibility=AdmissibilityAxis.ADMISSIBLE, verification=VerificationAxis.SUPPORTED, evidence_span=REAL_ANCHOR)

    assert aggregate_axes([admitted, conflict]).admissibility is AdmissibilityAxis.NOT_ADMISSIBLE
    assert aggregate_axes([conflict, admitted]).admissibility is AdmissibilityAxis.NOT_ADMISSIBLE


def test_mixed_source_ceiling_is_conditional() -> None:
    """Смешанный источник без прямого запрета — потолок всё равно условный."""
    conditional = AxesView(admissibility=AdmissibilityAxis.CONDITIONAL, verification=VerificationAxis.PARTIAL)
    admitted = AxesView(admissibility=AdmissibilityAxis.ADMISSIBLE, verification=VerificationAxis.SUPPORTED, evidence_span=REAL_ANCHOR)

    view = aggregate_axes([admitted, conditional])
    assert view.admissibility is AdmissibilityAxis.CONDITIONAL


def test_vague_scope_is_still_reported() -> None:
    """Граница без ограничения — не полноценная граница (формальность не спасает)."""
    standard = from_world_model_record(_record(evidence_scope="Подтверждает: фрагмент из абзаца книги про стены."))
    report = validate_claim(standard, resolve=_resolve)

    assert "scope_without_limit" in {i.code for i in report.warnings}
    assert standard.admissibility is AdmissibilityAxis.ADMISSIBLE, "неполнота границы не отменяет наличие якоря"


def test_record_without_origin_requires_evidence_of_any_kind() -> None:
    """При неизвестном происхождении допуск даёт любой из двух видов данных."""
    with_span = from_world_model_record(_record(origin=None, evidence_basis=None))
    with_basis = from_world_model_record(_record(origin=None, evidence_span=None, evidence_basis="каталог раскопок"))
    without_both = from_world_model_record(_record(origin=None, evidence_span=None, evidence_basis=None))

    assert with_span.admissibility is AdmissibilityAxis.ADMISSIBLE
    assert with_basis.admissibility is AdmissibilityAxis.ADMISSIBLE
    assert without_both.admissibility is AdmissibilityAxis.CONDITIONAL
