"""Безопасный пилот Stage 3 — World Model → Provenance Standard.

Режим по умолчанию — **dry-run** (только чтение и диагностика): скрипт показывает
текущие значения шести осей записи, предлагаемые значения (по пилотному плану) и
результат валидации. Запись выполняется только через флаг ``--apply`` и только по
явному целевому id (по умолчанию ``arkaim_settlement``).

Запреты, зафиксированные владельцем:
  * не подставлять ``verification = SUPPORTED`` без подтверждённого evidence;
  * не выдумывать evidence / библиографию / границы источника;
  * не назначать ``origin = SOURCE`` без подтверждения происхождения;
  * ``confidence`` не менять в пилоте (сохранить как есть);
  * ``nature`` / ``admissibility`` проставлять только с обоснования.

Запись выполняется **additive**: существующие поля не удаляются и не переименовываются,
новые поля проставляются только для целевой записи.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
CORE = REPO_ROOT / "core" / "CORE"
if str(CORE) not in sys.path:
    sys.path.insert(0, str(CORE))

from provenance_standard import (  # noqa: E402
    AdmissibilityAxis,
    NatureAxis,
    StandardClaim,
    VerificationAxis,
    from_world_model_record,
    validate_claim,
)

WORLD_MODEL_DIR = REPO_ROOT / "core" / "CORE" / "WORLD_MODEL"
DEFAULT_PILOT_ID = "arkaim_settlement"


def _now_iso() -> str:
    return datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _history_entry(axes: dict, rationale: str) -> list[dict]:
    return [
        {
            "version": 1,
            "at": _now_iso(),
            "decision_origin": "stage3_pilot_engineer",
            "action": "add_conservative_provenance_axes",
            "rationale": rationale,
            "axes": axes,
        }
    ]


#: Пилотный план значений для pilot-объекта (владелец не дав OWNER-GO на запись,
#: поэтому значения проставляются консервативно; фактическое применение — после
#: подтверждения).
PILOT_AXES: dict[str, dict] = {
    DEFAULT_PILOT_ID: {
        "origin": None,
        "nature": NatureAxis.ENTITY.value,
        "verification_status": VerificationAxis.UNVERIFIED.value,
        "evidence_span": None,
        "evidence_scope": None,
        "evidence_basis": None,
        "confidence": 0.8,
        "rationale": (
            "Источник — внешняя археологическая заметка Milestone B "
            "(core/KNOWLEDGE/ARCHAEOLOGY.json, site Arkaim); конкретный источник "
            "(библиография) не указан, под-утверждения UNKNOWN. Evidence не "
            "подтверждены → verification не поднимается до SUPPORTED; origin не "
            "установлен; confidence сохранён (0.8)."
        ),
    },
}


def world_model_files() -> list[Path]:
    if not WORLD_MODEL_DIR.exists():
        return []
    return sorted(WORLD_MODEL_DIR.glob("*.json"))


def load_all_records() -> list[tuple[Path, dict]]:
    rows: list[tuple[Path, dict]] = []
    for path in world_model_files():
        data = json.loads(path.read_text(encoding="utf-8"))
        items = data if isinstance(data, list) else [data]
        for item in items:
            if isinstance(item, dict):
                rows.append((path, item))
    return rows


def find_record(entity_id: str) -> tuple[Path, dict]:
    for path in world_model_files():
        data = json.loads(path.read_text(encoding="utf-8"))
        items = data if isinstance(data, list) else [data]
        for item in items:
            if isinstance(item, dict) and str(item.get("id") or "") == entity_id:
                return path, item
    return WORLD_MODEL_DIR / f"{entity_id}.json", {}


def proposed_record(record: dict, entity_id: str) -> dict:
    """Сводка: текущее + предлагаемое (для dry-run)."""
    axes = PILOT_AXES.get(entity_id)
    proposed = dict(record)
    if axes is None:
        return proposed
    for key, value in axes.items():
        if key == "confidence":
            # confidence не перезаписываем: пилот сохраняет его как есть.
            continue
        proposed[key] = value
    return proposed


def run_validation(record: dict, entity_id: str) -> tuple[StandardClaim, object]:
    proposed = proposed_record(record, entity_id)
    standard = from_world_model_record(proposed)
    report = validate_claim(standard)
    return standard, report


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--entity-id", default=DEFAULT_PILOT_ID, help="pilot entity id")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="записать пилотные значения (только для целевого id)",
    )
    args = parser.parse_args(argv)

    path, record = find_record(args.entity_id)
    if not record:
        print(f"[pilot] запись {args.entity_id} не найдена", file=sys.stderr)
        return 2

    proposed = proposed_record(record, args.entity_id)
    standard, report = run_validation(proposed, args.entity_id)

    print("=" * 78)
    print(
        "STAGE 3 PILOT — WORLD MODEL PROVENANCE (dry-run)"
        if not args.apply
        else "STAGE 3 PILOT — WORLD MODEL PROVENANCE (apply)"
    )
    print("=" * 78)
    print(f"entity_id : {args.entity_id}")
    print(f"file      : {path}")
    print()
    print("ТЕКУЩИЕ ОСИ:")
    current_standard = from_world_model_record(record)
    print(
        f"  origin={current_standard.origin.value if current_standard.origin else None} "
        f"nature={current_standard.nature.value if current_standard.nature else None} "
        f"verification={current_standard.verification.value} "
        f"admissibility={current_standard.admissibility.value} "
        f"confidence={current_standard.confidence:.2f}"
    )
    print("ПРЕДЛАГАЕМЫЕ ОСИ (пилотный план):")
    print(
        f"  origin={proposed.get('origin')} "
        f"nature={proposed.get('nature')} "
        f"verification_status={proposed.get('verification_status')} "
        f"evidence_span={proposed.get('evidence_span')} "
        f"evidence_scope={proposed.get('evidence_scope')} "
        f"evidence_basis={proposed.get('evidence_basis')} "
        f"confidence={proposed.get('confidence')}"
    )
    print("РЕЗУЛЬТАТ ВАЛИДАЦИИ ПРЕДЛОЖЕННОГО УТВЕРЖДЕНИЯ:")
    print(
        f"  ok={report.ok} errors={len(report.errors)} warnings={len(report.warnings)} notes={len(report.notes)}"
    )
    for issue in report.issues:
        print(f"  - [{issue.severity}] {issue.code}: {issue.message}")

    if args.apply:
        data = json.loads(path.read_text(encoding="utf-8"))
        items = data if isinstance(data, list) else [data]
        changed = False
        for item in items:
            if isinstance(item, dict) and str(item.get("id") or "") == args.entity_id:
                # Additive update: проставляем только целевые поля осей.
                for key in (
                    "origin",
                    "nature",
                    "verification_status",
                    "evidence_span",
                    "evidence_scope",
                    "evidence_basis",
                ):
                    item[key] = proposed.get(key)
                    changed = True
                axes = PILOT_AXES.get(args.entity_id)
                if axes is not None:
                    entry = {
                        "version": 1,
                        "at": _now_iso(),
                        "decision_origin": "stage3_pilot_engineer",
                        "action": "add_conservative_provenance_axes",
                        "rationale": axes.get("rationale"),
                        "axes": {
                            "origin": proposed.get("origin"),
                            "nature": proposed.get("nature"),
                            "verification": proposed.get("verification_status"),
                            "admissibility": (
                                AdmissibilityAxis.ADMISSIBLE.value
                                if proposed.get("verification_status")
                                == VerificationAxis.SUPPORTED.value
                                else AdmissibilityAxis.CONDITIONAL.value
                                if proposed.get("verification_status")
                                == VerificationAxis.PARTIAL.value
                                else AdmissibilityAxis.NOT_ADMISSIBLE.value
                            ),
                            "confidence": proposed.get("confidence"),
                        },
                    }
                    item["provenance_history"] = [entry]
                    changed = True
        if not changed:
            print("[pilot] изменений не потребовалось")
            return 0
        text = json.dumps(data, ensure_ascii=False, indent=2)
        path.write_text(text, encoding="utf-8")
        print(f"[pilot] запись применена: {path}")
    else:
        print("[pilot] dry-run: изменения не вносились")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
