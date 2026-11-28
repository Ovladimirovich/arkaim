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

Запись выполняется **additive**: существующие поля не удаляются и не
переименовываются, новые поля проставляются только для целевой записи.
``provenance_history`` **дополняется**, а не перезаписывается: предыдущие решения
остаются видны. Повторное применение тех же значений не создаёт второй записи
истории и не переписывает файл.

Допустимость для истории берётся из самого адаптера
(``from_world_model_record``), а не из отдельной копии правила: иначе скрипт и
контур проверки могли бы разойтись.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
CORE = REPO_ROOT / "core" / "CORE"
if str(CORE) not in sys.path:
    sys.path.insert(0, str(CORE))

from provenance_standard import (  # noqa: E402
    NatureAxis,
    VerificationAxis,
    from_world_model_record,
    validate_claim,
)

WORLD_MODEL_DIR = REPO_ROOT / "core" / "CORE" / "WORLD_MODEL"
DEFAULT_PILOT_ID = "arkaim_settlement"

#: Поля осей, которые пилот добавляет в запись. ``confidence`` здесь не входит:
#: пилот его не меняет, и включение привело бы к перезаписи авторской оценки.
AXIS_FIELDS = (
    "origin",
    "nature",
    "verification_status",
    "evidence_span",
    "evidence_scope",
    "evidence_basis",
)

#: Действие, записываемое в историю решений.
HISTORY_ACTION = "add_conservative_provenance_axes"


def _now_iso() -> str:
    return datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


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


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_all_records() -> list[tuple[Path, dict]]:
    rows: list[tuple[Path, dict]] = []
    for path in world_model_files():
        data = _load(path)
        items = data if isinstance(data, list) else [data]
        for item in items:
            if isinstance(item, dict):
                rows.append((path, item))
    return rows


def find_record(entity_id: str) -> tuple[Path, dict]:
    for path in world_model_files():
        data = _load(path)
        items = data if isinstance(data, list) else [data]
        for item in items:
            if isinstance(item, dict) and str(item.get("id") or "") == entity_id:
                return path, item
    return WORLD_MODEL_DIR / f"{entity_id}.json", {}


def proposed_record(record: dict, entity_id: str) -> dict:
    """Сводка: текущее + предлагаемое (для dry-run).

    Добавляются только поля осей из ``AXIS_FIELDS``: ``confidence`` и прочие
    существующие поля остаются как есть, служебный ``rationale`` в запись не
    попадает.
    """
    axes = PILOT_AXES.get(entity_id)
    proposed = dict(record)
    if axes is None:
        return proposed
    for key in AXIS_FIELDS:
        proposed[key] = axes.get(key)
    return proposed


def axes_snapshot(proposed: dict) -> dict:
    """Снимок осей для истории — через единый контракт адаптера.

    Отдельной копии правила допустимости здесь намеренно нет: ``admissibility``
    берётся из ``from_world_model_record``, чтобы журнал не расходился с тем, что
    покажет валидатор.
    """
    standard = from_world_model_record(proposed)
    return {
        "origin": proposed.get("origin"),
        "nature": proposed.get("nature"),
        "verification": proposed.get("verification_status"),
        "admissibility": standard.admissibility.value,
        "confidence": proposed.get("confidence"),
    }


def append_history(item: dict, snapshot: dict, rationale: str) -> tuple[list, bool]:
    """Добавить запись истории, сохранив предыдущие.

    Возвращает ``(история, изменилась_ли)``. Повторное применение тех же значений
    историю не размножает — иначе второй запуск ``--apply`` стирал бы след
    первого решения владельца.
    """
    history = item.get("provenance_history")
    if not isinstance(history, list):
        history = []
    last = history[-1] if history else None
    if isinstance(last, dict) and last.get("action") == HISTORY_ACTION and last.get("axes") == snapshot:
        return history, False
    entry = {
        "version": len(history) + 1,
        "at": _now_iso(),
        "decision_origin": "stage3_pilot_engineer",
        "action": HISTORY_ACTION,
        "rationale": rationale,
        "axes": snapshot,
    }
    return [*history, entry], True


def write_json(path: Path, data: Any) -> None:
    """Атомарная запись: временный файл + ``os.replace``, с переводом строки.

    Прямой ``write_text`` оставлял окно, в котором читатель мог увидеть
    недописанный JSON; отсутствие завершающего перевода давало шумный diff
    (соседние файлы World Model его содержат).
    """
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    tmp_path = path.with_name(path.name + ".tmp")
    tmp_path.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp_path, path)


def run_validation(record: dict, entity_id: str) -> tuple:
    proposed = proposed_record(record, entity_id)
    standard = from_world_model_record(proposed)
    report = validate_claim(standard)
    return standard, report


def apply_pilot(path: Path, entity_id: str, proposed: dict) -> tuple[bool, int]:
    """Применить пилотные значения к целевой записи.

    Возвращает ``(были_ли_изменения, количество_записей_истории)``. Другие записи
    файла не затрагиваются, существующие поля не удаляются.
    """
    data = _load(path)
    items = data if isinstance(data, list) else [data]
    axes = PILOT_AXES.get(entity_id, {})
    changed = False
    history: list = []
    for item in items:
        if not isinstance(item, dict) or str(item.get("id") or "") != entity_id:
            continue
        for key in AXIS_FIELDS:
            if item.get(key) != proposed.get(key):
                changed = True
            item[key] = proposed.get(key)
        snapshot = axes_snapshot(proposed)
        history, history_changed = append_history(item, snapshot, axes.get("rationale", ""))
        item["provenance_history"] = history
        changed = changed or history_changed
    if changed:
        write_json(path, data)
    return changed, len(history)


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--entity-id", default=DEFAULT_PILOT_ID, help="pilot entity id")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="записать пилотные значения (только для целевого id)",
    )
    args = parser.parse_args(argv)

    try:
        path, record = find_record(args.entity_id)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"[pilot] не удалось прочитать World Model: {exc}", file=sys.stderr)
        return 3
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
        try:
            changed, entries = apply_pilot(path, args.entity_id, proposed)
        except (OSError, json.JSONDecodeError) as exc:
            print(f"[pilot] запись не выполнена: {exc}", file=sys.stderr)
            return 3
        if not changed:
            print("[pilot] изменений не потребовалось — значения и история уже актуальны")
            return 0
        print(f"[pilot] запись применена: {path} (записей истории: {entries})")
    else:
        print("[pilot] dry-run: изменения не вносились")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
