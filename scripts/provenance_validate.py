"""Проверка единой модели происхождения (этап 0).

Только чтение: скрипт ничего не меняет ни в данных, ни в контуре.
"""

from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path
from typing import Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
CORE = REPO_ROOT / "core" / "CORE"
if str(CORE) not in sys.path:
    sys.path.insert(0, str(CORE))

from provenance_standard import (  # noqa: E402
    CORRESPONDENCE,
    SCALE_NOTES,
    aggregate,
    from_world_development_claim,
    from_world_model_record,
    validate_claim,
)
from world_development.store import WorldDevelopmentStore  # noqa: E402

BOOK = REPO_ROOT / "core" / "KNOWLEDGE" / "BOOK_DOCUMENT.json"
WORLD_MODEL_DIR = REPO_ROOT / "core" / "CORE" / "WORLD_MODEL"


def book_paragraphs() -> dict:
    with io.open(BOOK, encoding="utf-8") as f:
        doc = json.load(f)
    return {p["id"]: p["text"] for p in doc["content"]["paragraphs"]}


def book_resolver(paragraphs: dict):
    """Разрешить ссылку вида ``book:chapter_ch_01:p_0009`` в текст абзаца."""

    def resolve(source_ref: str) -> Optional[str]:
        if not source_ref.startswith("book:"):
            return None
        parts = source_ref.split(":")
        pid = parts[-1]
        return paragraphs.get(pid)

    return resolve


def _world_model_resolver(paragraphs: dict):
    """Резолвер источников для World Model.

    Разрешает ``book:<para_id>`` в текст абзаца, ``archaeology:`` в текст
    археологии и ``*.json`` в KNOWLEDGE. Если источник не найден — None
    (валидатор честно даёт source_text_unavailable, а не anchor_not_in_source).
    """
    arch_text = ""
    arch_path = REPO_ROOT / "core" / "KNOWLEDGE" / "ARCHAEOLOGY.json"
    if arch_path.exists():
        try:
            arch_text = arch_path.read_text(encoding="utf-8-sig")
        except OSError:
            arch_text = ""
    knowledge_texts = {}
    for p in sorted((REPO_ROOT / "core" / "KNOWLEDGE").glob("*.json")):
        try:
            knowledge_texts[p.name] = p.read_text(encoding="utf-8-sig")
        except OSError:
            continue

    def resolve(source_ref: str) -> Optional[str]:
        if not source_ref:
            return None
        if source_ref.startswith("book:"):
            pid = source_ref.split(":")[-1]
            return paragraphs.get(pid)
        if source_ref.startswith("archaeology:"):
            return arch_text
        name = source_ref.split(":")[-1]
        for fname, text in knowledge_texts.items():
            if fname == name or fname == source_ref:
                return text
        return None

    return resolve


def world_model_records() -> list:
    records = []
    for path in sorted(WORLD_MODEL_DIR.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(data, list) and data and isinstance(data[0], dict):
            for item in data:
                records.append(item)
    return records


def control_examples(paragraphs: dict) -> list:
    """Контрольные примеры: по одному утверждению на каждое правило."""
    from provenance_standard import (
        AdmissibilityAxis,
        NatureAxis,
        OriginAxis,
        StandardClaim,
        VerificationAxis,
    )

    good = StandardClaim(
        id="ok",
        text="Одинокая, словно каменное изваяние, неподвижно сидящая фигура.",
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
        evidence_basis=None,
        source_ref="book:chapter_ch_01:p_0009",
        subject="контроль/ok",
    )

    cases = [
        ("правильное утверждение", good),
        (
            "природа в поле происхождения",
            good.model_copy(
                update={
                    "id": "origin_is_nature",
                    "origin": NatureAxis.ATTRIBUTE.value,
                    "subject": "контроль/origin_is_nature",
                }
            ),
        ),
        (
            "прямое утверждение без якоря",
            good.model_copy(
                update={
                    "id": "source_without_anchor",
                    "evidence_span": None,
                    "subject": "контроль/source_without_anchor",
                }
            ),
        ),
        (
            "прямое утверждение без границы",
            good.model_copy(
                update={
                    "id": "source_without_scope",
                    "evidence_scope": None,
                    "subject": "контроль/source_without_scope",
                }
            ),
        ),
        (
            "граница ничего не запрещает",
            good.model_copy(
                update={
                    "id": "scope_without_limit",
                    "evidence_scope": "Подтверждает: в абзаце книги употреблено «Одинокая».",
                    "subject": "контроль/scope_without_limit",
                }
            ),
        ),
        (
            "якорь отсутствует в источнике",
            good.model_copy(
                update={
                    "id": "anchor_not_in_source",
                    "evidence_span": "несуществующее слово",
                    "subject": "контроль/anchor_not_in_source",
                }
            ),
        ),
        (
            "вывод без основания",
            good.model_copy(
                update={
                    "id": "inferred_without_basis",
                    "origin": OriginAxis.INFERRED,
                    "evidence_basis": None,
                    "subject": "контроль/inferred_without_basis",
                }
            ),
        ),
        (
            "пригодно для подтверждения, но не подтверждено",
            good.model_copy(
                update={
                    "id": "admissible_but_unverified",
                    "verification": VerificationAxis.UNVERIFIED,
                    "subject": "контроль/admissible_but_unverified",
                }
            ),
        ),
        (
            "подтверждено без подтверждающих данных",
            good.model_copy(
                update={
                    "id": "supported_without_evidence",
                    "evidence_span": None,
                    "evidence_scope": None,
                    "admissibility": AdmissibilityAxis.CONDITIONAL,
                    "subject": "контроль/supported_without_evidence",
                }
            ),
        ),
        (
            "допуск выдан без подтверждающих данных",
            good.model_copy(
                update={
                    "id": "admissible_without_evidence",
                    "evidence_span": None,
                    "evidence_scope": None,
                    "subject": "контроль/admissible_without_evidence",
                }
            ),
        ),
        (
            "уверенность без доказательства",
            good.model_copy(
                update={
                    "id": "confidence_without_evidence",
                    "verification": VerificationAxis.UNVERIFIED,
                    "admissibility": AdmissibilityAxis.NOT_ADMISSIBLE,
                    "evidence_span": None,
                    "subject": "контроль/confidence_without_evidence",
                }
            ),
        ),
        (
            "намерение подменяет текст книги",
            good.model_copy(
                update={
                    "id": "intent_replaces_book",
                    "origin": OriginAxis.AUTHOR_INTENT,
                    "text": paragraphs.get("p_0009", ""),
                    "subject": "контроль/intent_replaces_book",
                }
            ),
        ),
    ]

    rows = []
    for label, claim in cases:
        report = validate_claim(
            claim,
            resolve=lambda ref: paragraphs.get(ref.split(":")[-1]),
            book_text=paragraphs.get("p_0009"),
        )
        rows.append((label, report))
    return rows


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="вывод в JSON")
    parser.add_argument(
        "--limit", type=int, default=12, help="сколько примеров показать"
    )
    args = parser.parse_args(argv)

    paragraphs = book_paragraphs()
    resolve = book_resolver(paragraphs)
    store = WorldDevelopmentStore()

    # ── World Development: активный контур ───────────────────────────
    wd_reports = []
    for element in store.list_active_elements():
        for claim in element.claims:
            standard = from_world_development_claim(claim, element.id)
            wd_reports.append((standard, validate_claim(standard, resolve=resolve)))

    # ── World Model: все записи, без изменений ──────────────────────
    # Резолвер источников: разрешаем book:/archaeology:/KNOWLEDGE, чтобы
    # проверка якоря (anchor_not_in_source) работала машинно и не давала
    # source_text_unavailable для реальных источников.
    wm_reports = []
    for record in world_model_records():
        standard = from_world_model_record(record)
        wm_reports.append(
            (
                standard,
                validate_claim(standard, resolve=_world_model_resolver(paragraphs)),
            )
        )

    wd_summary = aggregate(r for _, r in wd_reports)
    wm_summary = aggregate(r for _, r in wm_reports)

    if args.json:
        print(
            json.dumps(
                {
                    "world_development": wd_summary,
                    "world_model": wm_summary,
                    "correspondence": [
                        {
                            "origin": c.origin.value,
                            "legacy_categories": list(c.legacy_categories),
                            "legacy_levels": list(c.legacy_levels),
                            "difference": c.difference,
                        }
                        for c in CORRESPONDENCE
                    ],
                    "scale_notes": [list(n) for n in SCALE_NOTES],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    print("=" * 78)
    print("ЭТАП 0. ОБЩИЙ ВАЛИДАТОР ПРОИСХОЖДЕНИЯ — ОТЧЁТ (только чтение)")
    print("=" * 78)
    print()
    print("WORLD DEVELOPMENT (активный контур)")
    print(f"  проверено утверждений : {wd_summary['checked']}")
    print(f"  без ошибок            : {wd_summary['passed']}")
    print(f"  с ошибками            : {wd_summary['failed']}")
    print(f"  предупреждений        : {wd_summary['warnings']}")
    print(f"  замечаний             : {wd_summary['notes']}")
    if wd_summary["codes"]:
        print("  коды замечаний:")
        for code, n in sorted(wd_summary["codes"].items(), key=lambda kv: -kv[1]):
            print(f"    {code:34s} {n}")
    print()
    print("WORLD MODEL (все записи)")
    print(f"  проверено записей    : {wm_summary['checked']}")
    print(f"  без ошибок            : {wm_summary['passed']}")
    print(f"  с ошибками            : {wm_summary['failed']}")
    print(f"  предупреждений        : {wm_summary['warnings']}")
    print(f"  замечаний             : {wm_summary['notes']}")
    if wm_summary["codes"]:
        print("  коды замечаний:")
        for code, n in sorted(wm_summary["codes"].items(), key=lambda kv: -kv[1]):
            print(f"    {code:34s} {n}")
    print()
    print("ПРИМЕРЫ ПРОХОЖДЕНИЯ (нарушений нет)")
    shown = 0
    for standard, report in wd_reports:
        if report.issues:
            continue
        print(f"  ПРОШЁЛ  {standard.subject} / {standard.id}")
        print(
            f"          origin={standard.origin.value} nature={standard.nature.value} "
            f"verification={standard.verification.value} "
            f"admissibility={standard.admissibility.value}"
        )
        shown += 1
        if shown >= 6:
            break
    print()
    print("ПРИМЕРЫ ЗАМЕЧАНИЙ (предупреждения и заметки)")
    shown = 0
    for standard, report in wm_reports:
        if not report.warnings:
            continue
        print(
            f"  ЗАМЕЧАНИЕ  {standard.subject}  ({standard.legacy_category}, "
            f"confidence={standard.confidence:.2f})"
        )
        for issue in report.issues:
            print(f"          [{issue.severity}] {issue.code}: {issue.message}")
        shown += 1
        if shown >= 4:
            break
    print()
    print("КОНТРОЛЬНЫЕ ПРИМЕРЫ ПРАВИЛ")
    for label, report in control_examples(paragraphs):
        verdict = (
            "ОТКАЗ" if report.errors else ("ЗАМЕЧАНИЕ" if report.issues else "ПРОШЁЛ")
        )
        print(f"  {verdict:9s} {label}")
        for issue in report.issues:
            print(f"            [{issue.severity}] {issue.code}: {issue.message}")
    print()
    print("ТАБЛИЦА СООТВЕТСТВИЯ СЛОВАРЕЙ (не тождество)")
    for item in CORRESPONDENCE:
        print(
            f"  {item.origin.value:16s} → {', '.join(item.legacy_categories):28s} "
            f"[{', '.join(item.legacy_levels)}]"
        )
        print(f"      {item.difference}")
    print()
    print("РАЗЛИЧИЕ ШКАЛ")
    for name, meaning, other, other_meaning in SCALE_NOTES:
        print(f"  {name:14s} — {meaning}")
        print(f"  {'':14s}   ≠ {other} — {other_meaning}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
