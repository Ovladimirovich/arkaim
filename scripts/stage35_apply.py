# -*- coding: utf-8 -*-
"""Stage 3.5 — dry-run: план управляемого обогащения World Model.

По умолчанию **только чтение**: скрипт показывает, какие conservative-оси будут
проставлены в каждую запись, каков будет результат валидатора и как изменится
допуск. Запись выполняется только через флаг ``--apply`` (пока не реализован —
ждёт OWNER-GO).

Стратегии (см. docs/STAGE35_PROVENANCE_ENRICHMENT_PLAN.md):
- AUTO_SAFE — 446 записей: conservative-оси без изменения доверия;
- SYSTEM_INTERPRETATION — 57 записей: origin=DEVELOPED, остальное как AUTO_SAFE;
- EVIDENCE_NEEDED — 0 записей: не трогать;
- OWNER_DECISION — 0 записей: не трогать.

Запуск:
    python scripts/stage35_apply.py
    python scripts/stage35_apply.py --json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

# Консоль на Windows (cp1251) роняется на кириллице в stderr; перенаправляем
# вывод в UTF-8, чтобы скрипт работал и в интерактиве, и в конвейере.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

REPO_ROOT = Path(__file__).resolve().parent.parent
CORE = REPO_ROOT / "core" / "CORE"
if str(CORE) not in sys.path:
    sys.path.insert(0, str(CORE))

from provenance_standard import (  # noqa: E402
    NatureAxis,
    OriginAxis,
    VerificationAxis,
    from_world_model_record,
    validate_claim,
)

WORLD_MODEL_DIR = REPO_ROOT / "core" / "CORE" / "WORLD_MODEL"

#: Поля осей, которые Stage 3.5 добавляет в запись.
AXIS_FIELDS = (
    "origin",
    "nature",
    "verification_status",
    "evidence_span",
    "evidence_scope",
    "evidence_basis",
)

#: Защищённые записи (фиксация Stage 3 пилота): автоматическое применение
#: к ним не выполняется — требуется явное решение владельца. Для них
#: автоматика может только предложить, но не записывать.
PROTECTED_IDS = frozenset(
    {
        "civ_hyperborea",
        "civ_oceania",
        "char_location_гиперборея",
    }
)

#: Порядок силы допусков: меньше — допуск сильнее.
_ADMISSIBILITY_ORDER = {
    "ADMISSIBLE": 0,
    "CONDITIONAL": 1,
    "NOT_ADMISSIBLE": 2,
}

#: Действия, записываемые в provenance_history.
HISTORY_ACTION_AUTO = "stage35_add_conservative_axes"
HISTORY_ORIGIN_AUTO_SAFE = "stage35_auto_safe"
HISTORY_ORIGIN_SYSTEM = "stage35_system_interpretation"


def _now_iso() -> str:
    return datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def classify(record: dict) -> str:
    """Определить стратегию для записи.

    Авто-применение (AUTO_SAFE / SYSTEM_INTERPRETATION) допускается только
    если оно не понижает текущий допуск. Если conservative-оси упираются в
    понижение (например, защищённая запись с ``PARTIAL``), запись уходит в
    OWNER_DECISION — автоматика не должна ухудшать доверие.
    """
    record_id = str(record.get("id") or "")
    category = record.get("provenance_category")

    # Защищённые записи — всегда решение владельца, без исключений.
    if record_id in PROTECTED_IDS:
        return "OWNER_DECISION"

    standard = from_world_model_record(record)

    # EVIDENCE_NEEDED: запись претендует на SUPPORTED без evidence
    if standard.verification.value == "SUPPORTED":
        if not (standard.evidence_span or standard.evidence_basis):
            return "EVIDENCE_NEEDED"

    # OWNER_DECISION: конфликт
    if standard.verification.value == "CONFLICT":
        return "OWNER_DECISION"

    if category == "SYSTEM_INTERPRETATION":
        strategy = "SYSTEM_INTERPRETATION"
    else:
        strategy = "AUTO_SAFE"

    # Защита от понижения: если proposed-оси ослабляют допуск,
    # запись не может быть применита автоматически.
    proposed = dict(record)
    for key, value in proposed_axes(record, strategy).items():
        proposed[key] = value
    after_std = from_world_model_record(proposed)
    before_rank = _ADMISSIBILITY_ORDER.get(standard.admissibility.value, 2)
    after_rank = _ADMISSIBILITY_ORDER.get(after_std.admissibility.value, 2)
    if after_rank > before_rank:
        return "OWNER_DECISION"

    return strategy


def proposed_axes(record: dict, strategy: str) -> dict[str, Any]:
    """Значения осей для записи (additive, без изменения доверия)."""
    if strategy == "SYSTEM_INTERPRETATION":
        origin = OriginAxis.DEVELOPED.value
    else:
        origin = None  # происхождение не подтверждено

    return {
        "origin": origin,
        "nature": NatureAxis.ENTITY.value,
        "verification_status": VerificationAxis.UNVERIFIED.value,
        "evidence_span": None,
        "evidence_scope": None,
        "evidence_basis": None,
    }


def dry_run_record(record: dict, file_name: str) -> dict[str, Any]:
    """Симулировать применение: текущее + предлагаемое + валидатор.

    Для стратегий OWNER_DECISION и EVIDENCE_NEEDED применение не
    моделируется: запись остаётся как есть (after = before), и это видно
    в поле ``applied``.
    """
    record_id = str(record.get("id") or "")
    strategy = classify(record)
    before_std = from_world_model_record(record)

    if strategy in ("AUTO_SAFE", "SYSTEM_INTERPRETATION"):
        proposed = dict(record)
        for key, value in proposed_axes(record, strategy).items():
            proposed[key] = value
        applied = True
    else:
        proposed = dict(record)
        applied = False

    after_std = from_world_model_record(proposed)
    after_report = validate_claim(after_std, resolve=None, book_text=None)

    before_rank = _ADMISSIBILITY_ORDER.get(before_std.admissibility.value, 2)
    after_rank = _ADMISSIBILITY_ORDER.get(after_std.admissibility.value, 2)

    return {
        "file": file_name,
        "id": record_id,
        "name": record.get("name", ""),
        "strategy": strategy,
        "category": record.get("provenance_category"),
        "confidence": record.get("confidence"),
        "applied": applied,
        "before": {
            "origin": record.get("origin"),
            "nature": record.get("nature"),
            "verification_status": record.get("verification_status"),
            "admissibility": before_std.admissibility.value,
            "verification": before_std.verification.value,
        },
        "after": {
            "origin": proposed.get("origin"),
            "nature": proposed.get("nature"),
            "verification_status": proposed.get("verification_status"),
            "admissibility": after_std.admissibility.value,
            "verification": after_std.verification.value,
        },
        "admissibility_downgraded": applied and after_rank > before_rank,
        "validator_errors": [i.code for i in after_report.errors],
        "validator_warnings": [i.code for i in after_report.warnings],
    }


def write_json(path: Path, data: Any) -> None:
    """Атомарная запись: временный файл + ``os.replace``, с переводом строки.

    Прямой ``write_text`` оставлял окно, в котором читатель мог увидеть
    недописанный JSON; отсутствие завершающего перевода давало шумный diff
    (соседние файлы World Model его содержат). Паттерн — из пилота Stage 3.
    """
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    tmp_path = path.with_name(path.name + ".tmp")
    tmp_path.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp_path, path)


def axes_snapshot(proposed: dict, strategy: str) -> dict:
    """Снимок осей для истории — через единый контракт адаптера.

    ``admissibility`` берётся из ``from_world_model_record`` (без отдельной
    копии правила), чтобы журнал не расходился с тем, что покажет валидатор.
    """
    standard = from_world_model_record(proposed)
    return {
        "origin": proposed.get("origin"),
        "nature": proposed.get("nature"),
        "verification": proposed.get("verification_status"),
        "admissibility": standard.admissibility.value,
        "confidence": proposed.get("confidence"),
    }


def history_rationale(strategy: str, record: dict) -> str:
    """Обоснование для записи истории — человекочитаемое."""
    if strategy == "SYSTEM_INTERPRETATION":
        return (
            "SYSTEM_INTERPRETATION: системная интерпретация — origin=DEVELOPED, "
            "conservative-оси без изменения доверия (допуск не понижается)"
        )
    return (
        "AUTO_SAFE: происхождение не подтверждено; conservative-оси "
        "(origin=null, nature=ENTITY, verification=UNVERIFIED) без изменения доверия"
    )


def append_history(item: dict, snapshot: dict, rationale: str) -> tuple[list, bool]:
    """Добавить запись истории, сохранив предыдущие (паттерн пилота).

    Возвращает ``(история, изменилась_ли)``. Повторное применение тех же
    значений историю не размножает — иначе второй запуск ``--apply`` стирал
    бы след первого решения.
    """
    history = item.get("provenance_history")
    if not isinstance(history, list):
        history = []
    last = history[-1] if history else None
    if (
        isinstance(last, dict)
        and last.get("action") == HISTORY_ACTION_AUTO
        and last.get("axes") == snapshot
        and last.get("decision_origin")
        in (HISTORY_ORIGIN_AUTO_SAFE, HISTORY_ORIGIN_SYSTEM)
    ):
        return history, False
    entry = {
        "version": len(history) + 1,
        "at": _now_iso(),
        "decision_origin": HISTORY_ORIGIN_SYSTEM
        if snapshot.get("origin") == "DEVELOPED"
        else HISTORY_ORIGIN_AUTO_SAFE,
        "action": HISTORY_ACTION_AUTO,
        "rationale": rationale,
        "axes": snapshot,
    }
    return [*history, entry], True


def apply_file(
    path: Path, records_in_file: list[dict], applied_ids: set[str]
) -> dict[str, Any]:
    """Применить conservative-оси к записям одного файла (additive, атомарно).

    Записи, чей id не в ``applied_ids`` (OWNER_DECISION / EVIDENCE_NEEDED /
    уже применённые), не изменяются. Существующие поля не удаляются.
    Возвращает статистику файла.
    """
    data = json.loads(path.read_text(encoding="utf-8"))
    is_list = isinstance(data, list)
    items = data if is_list else [data]

    changed = False
    applied_count = 0
    for item in items:
        if not isinstance(item, dict):
            continue
        record_id = str(item.get("id") or "")
        if record_id not in applied_ids:
            continue

        # Повторная проверка: запись до сих пор применима и допуск не понижается
        strategy = classify(item)
        if strategy not in ("AUTO_SAFE", "SYSTEM_INTERPRETATION"):
            continue
        proposed = dict(item)
        for key, value in proposed_axes(item, strategy).items():
            proposed[key] = value
        before_std = from_world_model_record(item)
        after_std = from_world_model_record(proposed)
        if _ADMISSIBILITY_ORDER.get(
            after_std.admissibility.value, 2
        ) > _ADMISSIBILITY_ORDER.get(before_std.admissibility.value, 2):
            continue

        for key in AXIS_FIELDS:
            if item.get(key) != proposed.get(key):
                changed = True
            item[key] = proposed.get(key)
        snapshot = axes_snapshot(proposed, strategy)
        history, history_changed = append_history(
            item, snapshot, history_rationale(strategy, item)
        )
        item["provenance_history"] = history
        changed = changed or history_changed
        applied_count += 1

    if changed:
        write_json(path, data)
    return {"changed": changed, "applied": applied_count}


def load_records() -> list[tuple[Path, dict]]:
    rows: list[tuple[Path, dict]] = []
    for path in sorted(WORLD_MODEL_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        items = data if isinstance(data, list) else [data]
        for item in items:
            if isinstance(item, dict):
                rows.append((path, item))
    return rows


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Вывод в JSON")
    parser.add_argument(
        "--strategy",
        choices=[
            "AUTO_SAFE",
            "SYSTEM_INTERPRETATION",
            "EVIDENCE_NEEDED",
            "OWNER_DECISION",
        ],
        help="показать только записи одной стратегии",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help=(
            "записать conservative-оси в World Model (additive, атомарно, с "
            "provenance_history). По умолчанию dry-run (только чтение)."
        ),
    )
    args = parser.parse_args(argv)

    records = load_records()
    results: list[dict[str, Any]] = []
    for path, record in records:
        detail = dry_run_record(record, path.name)
        if args.strategy and detail["strategy"] != args.strategy:
            continue
        results.append(detail)

    if not results:
        print("Нет записей для показанной стратегии.")
        return 0

    # ── Режим записи ────────────────────────────────────────────────
    if args.apply:
        # Идентификаторы, которым разрешено применение (не понижают допуск,
        # не OWNER_DECISION / EVIDENCE_NEEDED).
        applied_ids: set[str] = {
            r["id"]
            for r in results
            if r["strategy"] in ("AUTO_SAFE", "SYSTEM_INTERPRETATION")
            and not r.get("admissibility_downgraded")
        }
        # Идентификаторы, которые НЕ применяются (для отчёта).
        skipped_ids = {
            f"{r['strategy']}:{r['id']}"
            for r in results
            if r["strategy"] not in ("AUTO_SAFE", "SYSTEM_INTERPRETATION")
            or r.get("admissibility_downgraded")
        }

        # Перечитать файлы и применить пофайлово (атомарно).
        by_file: dict[Path, list[dict]] = {}
        for path, record in records:
            if str(record.get("id") or "") in applied_ids:
                by_file.setdefault(path, []).append(record)

        file_stats: dict[str, dict] = {}
        total_applied = 0
        for path in sorted(by_file):
            data = json.loads(path.read_text(encoding="utf-8"))
            items = data if isinstance(data, list) else [data]
            stat = apply_file(path, items, applied_ids)
            file_stats[path.name] = stat
            total_applied += stat["applied"]

        if args.json:
            output = {
                "mode": "apply",
                "total_records": len(results),
                "applied": total_applied,
                "skipped": sorted(skipped_ids),
                "files": file_stats,
                "strategies": dict(Counter(r["strategy"] for r in results)),
            }
            print(json.dumps(output, ensure_ascii=False, indent=2))
            return 0

        print("=" * 78)
        print("STAGE 3.5 - APPLY (запись выполнена)")
        print("=" * 78)
        print(f"Применено записей: {total_applied} из {len(results)}")
        print(
            f"Пропущено (OWNER_DECISION / EVIDENCE_NEEDED / downgraded): {len(skipped_ids)}"
        )
        for sid in sorted(skipped_ids):
            print(f"  - {sid}")
        print()
        print("Изменённые файлы:")
        for fname, stat in file_stats.items():
            print(f"  {fname}: changed={stat['changed']}, applied={stat['applied']}")
        print()
        print(
            "Допуск не понижен ни в одной записи. Проверьте: scripts/provenance_validate.py --json"
        )
        return 0

    # ── Dry-run (по умолчанию) ─────────────────────────────────────
    if args.json:
        strategy_counts: Counter[str] = Counter(r["strategy"] for r in results)
        downgraded = [r for r in results if r.get("admissibility_downgraded")]
        errors = sum(1 for r in results if r["validator_errors"])
        warnings = sum(1 for r in results if r["validator_warnings"])
        output = {
            "total": len(results),
            "strategies": dict(strategy_counts),
            "admissibility_downgraded": [f"{r['file']}:{r['id']}" for r in downgraded],
            "validator_errors": errors,
            "validator_warnings": warnings,
            "records": results,
        }
        print(json.dumps(output, ensure_ascii=False, indent=2))
        return 0

    # Человекочитаемый вывод
    strategy_counts: Counter[str] = Counter(r["strategy"] for r in results)
    downgraded = [r for r in results if r.get("admissibility_downgraded")]
    errors = sum(1 for r in results if r["validator_errors"])
    warnings = sum(1 for r in results if r["validator_warnings"])

    print("=" * 78)
    print("STAGE 3.5 - DRY-RUN (read-only, data not modified)")
    print("=" * 78)
    print(f"Total records: {len(results)}")
    print(f"Strategies: {dict(strategy_counts)}")
    print(f"Admissibility downgraded: {len(downgraded)} of {len(results)}")
    print(f"Validator errors: {errors}")
    print(f"Validator warnings: {warnings}")
    print()

    # По каждой стратегии — примеры
    for strategy in (
        "AUTO_SAFE",
        "SYSTEM_INTERPRETATION",
        "EVIDENCE_NEEDED",
        "OWNER_DECISION",
    ):
        items = [r for r in results if r["strategy"] == strategy]
        if not items:
            continue
        print(f"=== {strategy} ({len(items)}) ===")
        for r in items[:5]:
            before_adm = r["before"]["admissibility"]
            after_adm = r["after"]["admissibility"]
            marker = ""
            if r["strategy"] == "OWNER_DECISION":
                marker = " (owner decision, no auto-apply)"
            elif r["strategy"] == "EVIDENCE_NEEDED":
                marker = " (evidence needed, no auto-apply)"
            print(f"  {r['file']}:{r['id']}: {before_adm} -> {after_adm}{marker}")
            if r["validator_warnings"]:
                print(f"    warnings: {r['validator_warnings']}")
        if len(items) > 5:
            print(f"  ... and {len(items) - 5} more")
        print()

    # Критическая проверка: применение не должно понижать допуск ни для одной записи
    downgraded = [r for r in results if r.get("admissibility_downgraded")]
    if downgraded:
        print(
            "!!! CRITICAL: admissibility would be DOWNGRADED for the following records:"
        )
        for r in downgraded:
            print(
                f"  {r['file']}:{r['id']}: {r['before']['admissibility']} -> {r['after']['admissibility']}"
            )
        return 1

    print(
        "OK: admissibility is not downgraded for any record (conservative axes without trust change)."
    )
    print("Data unchanged (dry-run). Apply with --apply after OWNER-GO.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
