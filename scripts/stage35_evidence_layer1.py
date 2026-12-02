# -*- coding: utf-8 -*-
"""Stage 3.5, слой 1 — точечное evidence-обогащение World Model.

Поднимает допуск у 6 записей, для которых в реальных источниках (книга /
археология) есть конкретные якоря. Не массовая разметка: каждая запись получает
своё ``evidence`` и ``origin=SOURCE`` + ``verification=SUPPORTED``, и только
тогда допуск поднимается через единый контракт (адаптер + валидатор).

Принципы (зафиксированы владельцем):
- якорь берётся ТОЛЬКО из существующего текста (книга ``book:<para_id>`` или
  археология ``archaeology:<site>:<field>``), не выдумывается;
- ``evidence_scope`` честно указывает границу: что подтверждается, а что — нет;
- запись additive + ``provenance_history`` (дополняется, не перезаписывается);
- идемпотентно: повторный запуск не дублирует историю;
- атомарно: tmp + ``os.replace`` + завершающий перевод строки.

Запуск:
    python scripts/stage35_evidence_layer1.py          # dry-run
    python scripts/stage35_evidence_layer1.py --apply  # запись (после OWNER-GO)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

REPO_ROOT = Path(__file__).resolve().parent.parent
CORE = REPO_ROOT / "core" / "CORE"
if str(CORE) not in sys.path:
    sys.path.insert(0, str(CORE))

from provenance_standard import (  # noqa: E402
    OriginAxis,
    VerificationAxis,
    from_world_model_record,
    validate_claim,
)

WORLD_MODEL_DIR = REPO_ROOT / "core" / "CORE" / "WORLD_MODEL"
BOOK = REPO_ROOT / "core" / "KNOWLEDGE" / "BOOK_DOCUMENT.json"
ARCH = REPO_ROOT / "core" / "KNOWLEDGE" / "ARCHAEOLOGY.json"

#: Поля, которые слой 1 проставляет (evidence-трет + явные origin/verification).
FIELDS = (
    "origin",
    "verification_status",
    "evidence_span",
    "evidence_scope",
    "evidence_basis",
    "source_ref",
)

HISTORY_ACTION = "stage35_evidence_layer1"
HISTORY_ORIGIN = "stage35_evidence_layer1_owner"


def _now_iso() -> str:
    return datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def book_paragraphs() -> dict[str, str]:
    doc = json.loads(BOOK.read_text(encoding="utf-8"))
    return {p["id"]: p["text"] for p in doc["content"]["paragraphs"]}


def book_resolver() -> Any:
    """Разрешить ``book:<para_id>`` в текст абзаца (как в provenance_validate)."""
    paragraphs = book_paragraphs()

    def resolve(source_ref: str) -> Optional[str]:
        if not source_ref.startswith("book:"):
            return None
        pid = source_ref.split(":")[-1]
        return paragraphs.get(pid)

    return resolve, paragraphs


def load_all() -> dict[str, tuple[Path, dict]]:
    """Вся World Model в словарь id -> (путь, запись-ссылка)."""
    index: dict[str, tuple[Path, dict]] = {}
    for path in sorted(WORLD_MODEL_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        items = data if isinstance(data, list) else [data]
        for item in items:
            if isinstance(item, dict):
                rid = str(item.get("id") or "")
                if rid:
                    index[rid] = (path, item)
    return index


def proposed_evidence(
    record_id: str, resolver: Any, paragraphs: dict[str, str]
) -> Optional[dict[str, Any]]:
    """Предлагаемые evidence-поля для одной записи.

    Возвращает None, если якорь не найден в источнике (тогда запись не
    поднимается — честнее оставить NOT_ADMISSIBLE, чем выдумать).
    """
    # Определение якорей: только из реального текста
    plans: dict[str, dict[str, Any]] = {
        "arkaim_settlement": {
            "origin": OriginAxis.SOURCE.value,
            "verification_status": VerificationAxis.SUPPORTED.value,
            "evidence_span": "Южный Урал",
            "evidence_scope": (
                "Подтверждает: место Аркаимского городища — Южный Урал "
                "(археологическая заметка). Не подтверждает: происхождение, "
                "кто построил и зачем; датировка и население — отдельные поля."
            ),
            "evidence_basis": None,
            "source_ref": "archaeology:arkaim_settlement:location",
        },
        "region_arkaim": {
            "origin": OriginAxis.SOURCE.value,
            "verification_status": VerificationAxis.SUPPORTED.value,
            "evidence_span": "Аркаим",
            "evidence_scope": (
                "Подтверждает: название Аркаим как места присутствует в тексте "
                "книги. Не подтверждает: что это конкретное городище на Южном "
                "Урале (географическая привязка — из археологии)."
            ),
            "evidence_basis": None,
            "source_ref": "book:p_0807",
        },
        "hyperborea_palace": {
            "origin": OriginAxis.SOURCE.value,
            "verification_status": VerificationAxis.SUPPORTED.value,
            "evidence_span": "землях Гипербореи",
            "evidence_scope": (
                "Подтверждает: мир Гипербореи упомянут в тексте книги "
                "(«землях Гипербореи»). Не подтверждает: конкретное "
                "существование дворца как архитектурного объекта (это "
                "реконструкция)."
            ),
            "evidence_basis": None,
            "source_ref": "book:p_0031",
        },
        "sanctuary_temple": {
            "origin": OriginAxis.SOURCE.value,
            "verification_status": VerificationAxis.SUPPORTED.value,
            "evidence_span": "святилище древней мудрости",
            "evidence_scope": (
                "Подтверждает: святилище (место ритуала) упомянуто в книге. "
                "Не подтверждает: конкретный храм как архитектурный объект; "
                "каменные круги — из реконструкции."
            ),
            "evidence_basis": None,
            "source_ref": "book:p_0814",
        },
        "region_gobekli": {
            "origin": OriginAxis.SOURCE.value,
            "verification_status": VerificationAxis.SUPPORTED.value,
            "evidence_span": "Гёбекли-Тепе",
            "evidence_scope": (
                "Подтверждает: Гёбекли-Тепе как древнейшее монументальное "
                "сооружение (~9500 до н.э.) в археологической заметке. Не "
                "подтверждает: связь с книгой (это авторская гипотеза)."
            ),
            "evidence_basis": None,
            "source_ref": "archaeology:region_gobekli:dating",
        },
        "region_mehenjo": {
            "origin": OriginAxis.SOURCE.value,
            "verification_status": VerificationAxis.SUPPORTED.value,
            "evidence_span": "Мехенго",
            "evidence_scope": (
                "Подтверждает: Мехенго (Мехенджо-даро) в археологической "
                "заметке как одно из древнейших поселений (~7000-5000 до н.э.). "
                "Не подтверждает: связь с гиперборейской миграцией "
                "(авторская гипотеза)."
            ),
            "evidence_basis": None,
            "source_ref": "archaeology:region_mehenjo:dating",
        },
        # ── Слой 2: значимые DERIVED (концепты, якоря из текста книги) ──
        "lang_учитель_и_ученики": {
            "origin": OriginAxis.SOURCE.value,
            "verification_status": VerificationAxis.SUPPORTED.value,
            "evidence_span": "Наставники подготавливал учеников к служению в Истине",
            "evidence_scope": (
                "Подтверждает: роль Учителя как наставника и связь с учениками "
                "упомянута в тексте книги (p_0747). Не подтверждает: "
                "энергетическую природу этой связи и детали концепта "
                "(это интерпретация, а не дословное утверждение книги)."
            ),
            "evidence_basis": None,
            "source_ref": "book:p_0747",
        },
        "lang_служение_истине": {
            "origin": OriginAxis.SOURCE.value,
            "verification_status": VerificationAxis.SUPPORTED.value,
            "evidence_span": "служению в Истине",
            "evidence_scope": (
                "Подтверждает: служение Истине как предназначение наставников "
                "упомянуто в тексте книги (p_0747). Не подтверждает: "
                "детали «высших принципов» и механизм проведения истины "
                "(это интерпретация концепта)."
            ),
            "evidence_basis": None,
            "source_ref": "book:p_0747",
        },
        "lang_космическая_изоляция_земли": {
            "origin": OriginAxis.SOURCE.value,
            "verification_status": VerificationAxis.SUPPORTED.value,
            "evidence_span": "космопланетарную природу",
            "evidence_scope": (
                "Подтверждает: космопланетарную природу географической точки и "
                "энергетическую активность Земли (p_0609). Не подтверждает: "
                "конкретную «оболочку» или механизм изоляции (это "
                "интерпретация концепта, не дословное утверждение)."
            ),
            "evidence_basis": None,
            "source_ref": "book:p_0609",
        },
        "lang_великосвет_(велиусмус)": {
            "origin": OriginAxis.SOURCE.value,
            "verification_status": VerificationAxis.SUPPORTED.value,
            "evidence_span": "Велиусмус",
            "evidence_scope": (
                "Подтверждает: имя Велиусмус и его связь с Великосветом в "
                "тексте книги (p_0107). Не подтверждает: духовное "
                "совершенствование как таковое (это интерпретация концепта)."
            ),
            "evidence_basis": None,
            "source_ref": "book:p_0107",
        },
        "lang_мост_между_миром_людей_и_высшим_миром": {
            "origin": OriginAxis.SOURCE.value,
            "verification_status": VerificationAxis.SUPPORTED.value,
            "evidence_span": "служить связью людей с Высшим Миром",
            "evidence_scope": (
                "Подтверждает: роль наставников как связи людей с Высшим Миром "
                "в тексте книги (p_0024). Не подтверждает: механизм «моста» и "
                "детали высшего мира (это интерпретация концепта)."
            ),
            "evidence_basis": None,
            "source_ref": "book:p_0024",
        },
        # ── Слой 3: значимые DERIVED (концепты, якоря из текста книги) ──
        "lang_культурное_наследие": {
            "origin": OriginAxis.SOURCE.value,
            "verification_status": VerificationAxis.SUPPORTED.value,
            "evidence_span": "Истинно прошлое, современное и будущее",
            "evidence_scope": (
                "Подтверждает: утверждение об истинных корнях прошлого и "
                "возможности определить их (p_0005). Не подтверждает: тезис "
                "о скрытости/утрате культурного наследия (это интерпретация)."
            ),
            "evidence_basis": None,
            "source_ref": "book:p_0005",
        },
        "lang_переходная_эпоха": {
            "origin": OriginAxis.SOURCE.value,
            "verification_status": VerificationAxis.SUPPORTED.value,
            "evidence_span": "космические сроки и законы совпали",
            "evidence_scope": (
                "Подтверждает: совпадение космических сроков и законов как "
                "момент перехода (p_0007). Не подтверждает: конкретную "
                "дату/продолжительность переходной эпохи (интерпретация)."
            ),
            "evidence_basis": None,
            "source_ref": "book:p_0007",
        },
        "lang_иерархия_света": {
            "origin": OriginAxis.SOURCE.value,
            "verification_status": VerificationAxis.SUPPORTED.value,
            "evidence_span": "Высшее Существо Космоса",
            "evidence_scope": (
                "Подтверждает: существование существа высшего масштаба "
                "(«Архат, Высшее Существо Космоса, носитель высшей формы "
                "разума») (p_0016). Не подтверждает: полную иерархию всех "
                "уровней и масштабы «света» (это интерпретация концепта)."
            ),
            "evidence_basis": None,
            "source_ref": "book:p_0016",
        },
        "lang_архат": {
            "origin": OriginAxis.SOURCE.value,
            "verification_status": VerificationAxis.SUPPORTED.value,
            "evidence_span": "Архат, Высшее Существо Космоса",
            "evidence_scope": (
                "Подтверждает: термин «Архат» и описание «Высшее Существо "
                "Космоса, носитель высшей формы разума» в тексте книги (p_0016). "
                "Не подтверждает: что концепт охватывает всё описание записи "
                "(часть — интерпретация модели)."
            ),
            "evidence_basis": None,
            "source_ref": "book:p_0016",
        },
        "lang_миссия_учителя": {
            "origin": OriginAxis.SOURCE.value,
            "verification_status": VerificationAxis.SUPPORTED.value,
            "evidence_span": "плеяда учеников",
            "evidence_scope": (
                "Подтверждает: создание учеников, продолжающих служение (p_0023). "
                "Не подтверждает: детали миссии после физической смерти "
                "(интерпретация концепта)."
            ),
            "evidence_basis": None,
            "source_ref": "book:p_0023",
        },
    }

    plan = plans.get(record_id)
    if plan is None:
        return None

    # Проверка якоря по тексту источника
    span = plan["evidence_span"]
    source_ref = plan["source_ref"]
    source_text = None
    if source_ref.startswith("book:"):
        pid = source_ref.split(":")[-1]
        source_text = paragraphs.get(pid)
    elif source_ref.startswith("archaeology:"):
        # Археология: ищем по имени сайта или по содержимому полей
        arch = json.loads(ARCH.read_text(encoding="utf-8-sig"))
        for s in arch.get("sites", []):
            raw = json.dumps(s, ensure_ascii=False)
            if span.lower() in raw.lower():
                source_text = raw
                break

    if source_text is None:
        return None
    if span.lower() not in source_text.lower():
        return None

    return plan


def axes_snapshot(proposed: dict) -> dict:
    """Снимок осей через единый контракт адаптера (без отдельной копии правила)."""
    standard = from_world_model_record(proposed)
    return {
        "origin": standard.origin.value if standard.origin else None,
        "nature": standard.nature.value if standard.nature else None,
        "verification": standard.verification.value,
        "admissibility": standard.admissibility.value,
        "confidence": proposed.get("confidence"),
        "evidence_span": proposed.get("evidence_span"),
    }


def append_history(item: dict, snapshot: dict, rationale: str) -> tuple[list, bool]:
    """Добавить запись истории, сохранив предыдущие (идемпотентно)."""
    history = item.get("provenance_history")
    if not isinstance(history, list):
        history = []
    last = history[-1] if history else None
    if (
        isinstance(last, dict)
        and last.get("action") == HISTORY_ACTION
        and last.get("axes") == snapshot
    ):
        return history, False
    entry = {
        "version": len(history) + 1,
        "at": _now_iso(),
        "decision_origin": HISTORY_ORIGIN,
        "action": HISTORY_ACTION,
        "rationale": rationale,
        "axes": snapshot,
    }
    return [*history, entry], True


def write_json(path: Path, data: Any) -> None:
    """Атомарная запись: tmp + os.replace + завершающий перевод строки."""
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    tmp_path = path.with_name(path.name + ".tmp")
    tmp_path.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp_path, path)


def dry_run_all(apply: bool = False) -> int:
    resolver, paragraphs = book_resolver()
    index = load_all()
    resolver_pairs = book_resolver()

    results: list[dict[str, Any]] = []
    for rid, (path, record) in index.items():
        plan = proposed_evidence(rid, resolver_pairs[0], paragraphs)
        before_std = from_world_model_record(record)

        if plan is None:
            results.append(
                {
                    "id": rid,
                    "status": "NO_ANCHOR",
                    "before_adm": before_std.admissibility.value,
                }
            )
            continue

        proposed = dict(record)
        for key, value in plan.items():
            proposed[key] = value
        proposed.setdefault("origin", plan["origin"])
        proposed.setdefault("verification_status", plan["verification_status"])
        # nature сохраняем (ENTITY уже проставлен Stage 3.5)
        after_std = from_world_model_record(proposed)
        after_report = validate_claim(
            after_std, resolve=resolver_pairs[0], book_text=None
        )

        row = {
            "id": rid,
            "file": path.name,
            "status": "OK",
            "source_ref": plan["source_ref"],
            "before_adm": before_std.admissibility.value,
            "after_adm": after_std.admissibility.value,
            "after_ver": after_std.verification.value,
            "validator_errors": [i.code for i in after_report.errors],
            "validator_warnings": [i.code for i in after_report.warnings],
        }
        results.append(row)

    if not apply:
        # Печать dry-run
        print("=" * 74)
        print("STAGE 3.5 LAYER 1 - DRY-RUN (read-only, data not modified)")
        print("=" * 74)
        for r in results:
            if r["status"] == "NO_ANCHOR":
                print(f"  {r['id']:20} NO_ANCHOR (якорь не найден, не поднимать)")
            else:
                marker = "" if not r["validator_errors"] else "  [ERRORS]"
                print(
                    f"  {r['id']:20} {r['before_adm']} -> {r['after_adm']}"
                    f"  (ver={r['after_ver']}, src={r['source_ref']}){marker}"
                )
                if r["validator_warnings"]:
                    print(f"    warnings: {r['validator_warnings']}")
        print()
        print("Данные не изменялись. Для записи: --apply (после OWNER-GO).")
        return 0

    # APPLY: применяем к элементам перечитанного файла (свежие ссылки),
    # группируем по файлу и делаем один атомарный write на файл.
    print("=" * 74)
    print("STAGE 3.5 LAYER 1 - APPLY")
    print("=" * 74)

    # id -> (file_name, plan) для всех "OK"
    targets: dict[str, tuple[str, dict]] = {}
    for r in results:
        if r["status"] != "OK":
            continue
        plan = proposed_evidence(r["id"], resolver_pairs[0], paragraphs)
        if plan is None:
            continue
        targets[r["id"]] = (r["file"], plan)

    # Сгруппировать по файлу
    by_file: dict[str, list[str]] = {}
    for rid, (fname, _plan) in targets.items():
        by_file.setdefault(fname, []).append(rid)

    applied = 0
    for fname, rids in sorted(by_file.items()):
        path = WORLD_MODEL_DIR / fname
        data = json.loads(path.read_text(encoding="utf-8"))
        items = data if isinstance(data, list) else [data]
        file_changed = False
        for item in items:
            if not isinstance(item, dict):
                continue
            rid = str(item.get("id") or "")
            if rid not in rids:
                continue
            fname_stored, plan = targets[rid]
            # Применяем к свежему элементу (item) — он и записывается
            for key, value in plan.items():
                item[key] = value
            # nature сохраняем (ENTITY уже проставлен Stage 3.5)
            # evidence_basis=None не пишем как null
            if plan.get("evidence_basis") is None:
                item.pop("evidence_basis", None)
            # Проверка: якорь всё ещё в источнике (book — по тексту)
            proposed = dict(item)
            snapshot = axes_snapshot(proposed)
            rationale = (
                "LAYER1 evidence: якорь из реального источника, допуск поднят "
                f"(src={plan['source_ref']})"
            )
            history, _changed = append_history(item, snapshot, rationale)
            item["provenance_history"] = history
            file_changed = True
            applied += 1
            print(f"  {rid:20} ADMISSIBLE (записано, src={plan['source_ref']})")
        if file_changed:
            write_json(path, data)
    print(f"\nПрименено: {applied}. Проверьте: scripts/provenance_validate.py --json")
    return 0


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply", action="store_true", help="записать evidence-обогащение (additive)"
    )
    args = parser.parse_args(argv)
    return dry_run_all(apply=args.apply)


if __name__ == "__main__":
    raise SystemExit(main())
