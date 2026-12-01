# -*- coding: utf-8 -*-
"""Stage 3.5 — исследование: текущее состояние 503 записей World Model.

Запускает единый контракт (from_world_model_record + validate_claim) на всех
записях и классифицирует каждую в одну из 4 стратегий:

- AUTO_SAFE — можно автоматически проставить conservative-оси (origin=null,
  nature=ENTITY, verification=UNVERIFIED);
- EVIDENCE_NEEDED — нужно evidence (якорь/граница/основание) перед SUPPORTED;
- OWNER_DECISION — противоречие или неоднозначность: решение владельца;
- SYSTEM_INTERPRETATION — системная интерпретация, допуск не нужен.

Запуск:
    python scripts/stage35_research.py
    python scripts/stage35_research.py --json
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CORE = REPO_ROOT / "core" / "CORE"
if str(CORE) not in sys.path:
    sys.path.insert(0, str(CORE))

from provenance_standard import (  # noqa: E402
    AdmissibilityAxis,
    OriginAxis,
    VerificationAxis,
    from_world_model_record,
    validate_claim,
)
from provenance_standard.axes import missing_supporting_evidence  # noqa: E402

WORLD_MODEL_DIR = REPO_ROOT / "core" / "CORE" / "WORLD_MODEL"


def load_records() -> list[tuple[Path, dict]]:
    rows: list[tuple[Path, dict]] = []
    for path in sorted(WORLD_MODEL_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        items = data if isinstance(data, list) else [data]
        for item in items:
            if isinstance(item, dict):
                rows.append((path, item))
    return rows


def classify(record: dict, standard, report) -> str:
    """Определить стратегию для записи."""
    # OWNER_DECISION: конфликт или противоречие
    if standard.verification is VerificationAxis.CONFLICT:
        return "OWNER_DECISION"

    # SYSTEM_INTERPRETATION: системные интерпретации не требуют evidence
    if standard.legacy_category == "SYSTEM_INTERPRETATION":
        return "SYSTEM_INTERPRETATION"

    # EVIDENCE_NEEDED: запись претендует на SUPPORTED, но нет подтверждающих данных
    missing = missing_supporting_evidence(
        origin=standard.origin,
        evidence_span=standard.evidence_span,
        evidence_basis=standard.evidence_basis,
    )
    if standard.verification is VerificationAxis.SUPPORTED and missing:
        return "EVIDENCE_NEEDED"

    # AUTO_SAFE: всё остальное — можно автоматически проставить conservative-оси
    return "AUTO_SAFE"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Вывод в JSON")
    args = parser.parse_args(argv)

    records = load_records()
    print(f"=== Stage 3.5 — исследование: {len(records)} записей World Model ===\n")

    strategy_counts: Counter[str] = Counter()
    category_counts: Counter[str] = Counter()
    admissibility_counts: Counter[str] = Counter()
    verification_counts: Counter[str] = Counter()

    # Собираем детали по стратегиям
    auto_safe: list[dict] = []
    evidence_needed: list[dict] = []
    owner_decision: list[dict] = []
    system_interpretation: list[dict] = []

    for path, record in records:
        file_name = path.name
        record_id = str(record.get("id") or "")
        category = str(record.get("provenance_category") or "MISSING")
        category_counts[category] += 1

        standard = from_world_model_record(record)
        admissibility_counts[standard.admissibility.value] += 1
        verification_counts[standard.verification.value] += 1

        # Валидация (без resolve — World Model не имеет текстовых источников)
        report = validate_claim(standard, resolve=None, book_text=None)

        strategy = classify(record, standard, report)
        strategy_counts[strategy] += 1

        detail = {
            "file": file_name,
            "id": record_id,
            "name": record.get("name", ""),
            "category": category,
            "origin": standard.origin.value if standard.origin else None,
            "nature": standard.nature.value if standard.nature else None,
            "verification": standard.verification.value,
            "admissibility": standard.admissibility.value,
            "confidence": record.get("confidence"),
            "evidence_span": bool(standard.evidence_span),
            "evidence_scope": bool(standard.evidence_scope),
            "evidence_basis": bool(standard.evidence_basis),
            "validator_errors": [i.code for i in report.errors],
            "validator_warnings": [i.code for i in report.warnings],
        }

        if strategy == "AUTO_SAFE":
            auto_safe.append(detail)
        elif strategy == "EVIDENCE_NEEDED":
            evidence_needed.append(detail)
        elif strategy == "OWNER_DECISION":
            owner_decision.append(detail)
        elif strategy == "SYSTEM_INTERPRETATION":
            system_interpretation.append(detail)

    if args.json:
        result = {
            "total": len(records),
            "strategies": dict(strategy_counts),
            "categories": dict(category_counts),
            "admissibility": dict(admissibility_counts),
            "verification": dict(verification_counts),
            "details": {
                "auto_safe": auto_safe,
                "evidence_needed": evidence_needed,
                "owner_decision": owner_decision,
                "system_interpretation": system_interpretation,
            },
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    # Человекочитаемый вывод
    print(f"Всего записей: {len(records)}")
    print(f"\nСтратегии:")
    for strategy, count in strategy_counts.most_common():
        print(f"  {strategy:25} {count:5} ({100*count//len(records)}%)")

    print(f"\nКатегории (legacy):")
    for cat, count in category_counts.most_common():
        print(f"  {cat:25} {count:5}")

    print(f"\nДопуск (admissibility):")
    for adm, count in admissibility_counts.most_common():
        print(f"  {adm:25} {count:5}")

    print(f"\nСтатус проверки (verification):")
    for ver, count in verification_counts.most_common():
        print(f"  {ver:25} {count:5}")

    # Показываем примеры каждой стратегии
    for label, items in [
        ("AUTO_SAFE (примеры)", auto_safe[:3]),
        ("EVIDENCE_NEEDED (примеры)", evidence_needed[:3]),
        ("OWNER_DECISION (примеры)", owner_decision[:3]),
        ("SYSTEM_INTERPRETATION (примеры)", system_interpretation[:3]),
    ]:
        if items:
            print(f"\n{label}:")
            for item in items:
                print(f"  {item['file']}:{item['id']} — {item['category']}, "
                      f"verification={item['verification']}, admissibility={item['admissibility']}")
                if item["validator_warnings"]:
                    print(f"    warnings: {item['validator_warnings']}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
