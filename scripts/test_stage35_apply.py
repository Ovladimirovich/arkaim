# -*- coding: utf-8 -*-
"""Проверка --apply в изолированной копии World Model (не трогая реальные данные).

Копирует WORLD_MODEL во временный каталог, применяет через apply_file и
проверяет: additive, идемпотентность, атомарность, защиту от понижения,
исключение OWNER_DECISION, корректность истории.
"""
import json
import shutil
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(r"C:\proect_arkaim\arkaim-book")
sys.path.insert(0, str(REPO_ROOT / "core" / "CORE"))
sys.path.insert(0, str(REPO_ROOT / "scripts"))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import stage35_apply as s35  # noqa: E402

REAL_WM = REPO_ROOT / "core" / "CORE" / "WORLD_MODEL"


def run() -> int:
    failures: list[str] = []

    # Изолированная копия
    tmpdir = Path(tempfile.mkdtemp(prefix="s35_apply_test_"))
    tmp_wm = tmpdir / "WORLD_MODEL"
    shutil.copytree(REAL_WM, tmp_wm)

    # Подменяем WORLD_MODEL_DIR внутри модуля
    orig_dir = s35.WORLD_MODEL_DIR
    s35.WORLD_MODEL_DIR = tmp_wm

    # 1. Собираем записи до применения
    before = s35.load_records()
    applied_ids = {
        r["id"]
        for r in (s35.dry_run_record(rec, p.name) for p, rec in before)
        if r["strategy"] in ("AUTO_SAFE", "SYSTEM_INTERPRETATION") and not r.get("admissibility_downgraded")
    }
    protected = {"civ_hyperborea", "civ_oceania", "char_location_гиперборея"}
    assert not (protected & applied_ids), "защищённые записи попали в applied"

    # 2. Применяем пофайлово
    by_file: dict[Path, list] = {}
    for path, record in before:
        if str(record.get("id") or "") in applied_ids:
            by_file.setdefault(path, []).append(record)
    for path in sorted(by_file):
        data = json.loads(path.read_text(encoding="utf-8"))
        s35.apply_file(path, data, applied_ids)

    # 3. Идемпотентность: второй раз — без изменений
    total_applied_2nd = 0
    for path in sorted(by_file):
        data = json.loads(path.read_text(encoding="utf-8"))
        items = data if isinstance(data, list) else [data]
        # Повторно применяем, но история не должна меняться
        for item in items:
            if not isinstance(item, dict):
                continue
            rid = str(item.get("id") or "")
            if rid not in applied_ids:
                continue
            strat = s35.classify(item)
            if strat not in ("AUTO_SAFE", "SYSTEM_INTERPRETATION"):
                continue
            proposed = dict(item)
            for k, v in s35.proposed_axes(item, strat).items():
                proposed[k] = v
            snapshot = s35.axes_snapshot(proposed, strat)
            hist, changed = s35.append_history(item, snapshot, s35.history_rationale(strat, item))
            if changed:
                total_applied_2nd += 1
    if total_applied_2nd:
        failures.append(f"идемпотентность нарушена: {total_applied_2nd} записей истории добавлено повторно")

    # 4. Проверка содержательного: все applied-записи получили оси
    for path in sorted(tmp_wm.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        items = data if isinstance(data, list) else [data]
        for item in items:
            if not isinstance(item, dict):
                continue
            rid = str(item.get("id") or "")
            if rid in applied_ids:
                for field in s35.AXIS_FIELDS:
                    if field not in item:
                        failures.append(f"{rid}: отсутствует поле {field}")
                if "provenance_history" not in item or not item["provenance_history"]:
                    failures.append(f"{rid}: нет provenance_history")

    # 5. Защита: OWNER_DECISION не изменились
    for path in sorted(tmp_wm.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        items = data if isinstance(data, list) else [data]
        for item in items:
            if not isinstance(item, dict):
                continue
            rid = str(item.get("id") or "")
            if rid in protected:
                if item.get("origin") is not None or item.get("verification_status") is not None:
                    failures.append(f"OWNER_DECISION {rid} был изменён")

    # 6. Атомарность: в tmp-каталоге нет .tmp-остатков
    leftovers = list(tmp_wm.glob("*.json.tmp"))
    if leftovers:
        failures.append(f"остались временные файлы: {leftovers}")

    # 7. Допуск не понижен (пересчёт)
    for path, rec in before:
        rid = str(rec.get("id") or "")
        if rid in applied_ids:
            new_item = json.loads((tmp_wm / path.name).read_text(encoding="utf-8"))
            for it in (new_item if isinstance(new_item, list) else [new_item]):
                if isinstance(it, dict) and str(it.get("id") or "") == rid:
                    from provenance_standard import from_world_model_record

                    old_std = from_world_model_record(rec)
                    new_std = from_world_model_record(it)
                    if s35._ADMISSIBILITY_ORDER.get(new_std.admissibility.value, 2) > s35._ADMISSIBILITY_ORDER.get(
                        old_std.admissibility.value, 2
                    ):
                        failures.append(f"{rid}: допуск понижен {old_std.admissibility.value} -> {new_std.admissibility.value}")
                    break

    shutil.rmtree(tmpdir, ignore_errors=True)
    s35.WORLD_MODEL_DIR = orig_dir

    if failures:
        print("FAIL:")
        for f in failures:
            print("  -", f)
        return 1
    print(f"PASS: {len(applied_ids)} applied, {len(protected)} protected, 0 failures")
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
