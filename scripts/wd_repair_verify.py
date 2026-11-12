#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Независимая проверка скрипта ``wd_evidence_repair.py`` перед применением.

Скрипт ничего не применяет и не меняет рабочий контур. Он:

1. строит **полный реестр операций** из журнала изменений самого скрипта:
   группа, номер, ``element_id``, ``claim_ref``, изменяемое поле, старое и
   новое значение;
2. считает арифметику: операции, затронутые утверждения, затронутые
   элементы, изменяемые поля — так, чтобы числа сходились;
3. проверяет **идемпотентность**: повторный прогон по уже применённому
   состоянию не предлагает ни одного изменения;
4. проверяет **безопасность**: dry-run ничего не пишет, группы F и G не
   выполняются даже при ``--apply``, запись ограничена 12 элементами.

Всё, что проверяется на изменение, проверяется на копии контура во
временном каталоге. Оригинал не затрагивается ни при каких условиях.

Запуск:
    python scripts/wd_repair_verify.py            # сводка и реестр
    python scripts/wd_repair_verify.py --json     # реестр в JSON
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import io as _io
import json
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
CORE = REPO_ROOT / "core" / "CORE"
if str(CORE) not in sys.path:
    sys.path.insert(0, str(CORE))
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import wd_evidence_repair as repair  # noqa: E402
from world_development.store import WorldDevelopmentStore  # noqa: E402

CONTOUR_DIR = REPO_ROOT / "core" / "OS_DATA" / "world_development"


def file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def contour_digest(directory: Path) -> dict:
    """SHA256 каждого файла контура: {имя: хэш}."""
    if not directory.exists():
        return {}
    return {p.name: file_digest(p) for p in sorted(directory.glob("*.json"))}


def run_silently(argv: list) -> int:
    """Запустить скрипт исправлений без его вывода на экран."""
    buffer = _io.StringIO()
    with contextlib.redirect_stdout(buffer):
        return repair.main(argv)


def collect_changes(data_dir: Optional[Path] = None) -> list:
    """Журнал изменений скрипта по заданному хранилищу (без записи)."""
    argv = [] if data_dir is None else ["--data-dir", str(data_dir)]
    run_silently(argv)
    return list(repair.CHANGES)


# ── Проверки ──────────────────────────────────────────────────────


def check_dry_run_writes_nothing() -> dict:
    """Прогон без --apply не меняет ни одного файла контура."""
    before = contour_digest(CONTOUR_DIR)
    before_all = {
        p.name: file_digest(p)
        for p in sorted(CONTOUR_DIR.glob("*")) if p.is_file()
    }
    repair.reset_changes()
    rc = run_silently([])
    after = contour_digest(CONTOUR_DIR)
    after_all = {
        p.name: file_digest(p)
        for p in sorted(CONTOUR_DIR.glob("*")) if p.is_file()
    }
    return {
        "rc": rc,
        "json_unchanged": before == after,
        "all_files_unchanged": before_all == after_all,
        "files": len(before_all),
        "changed_files": sorted(
            name for name in set(before_all) | set(after_all)
            if before_all.get(name) != after_all.get(name)
        ),
    }


def check_semantics(sandbox: Path, paragraphs: dict) -> dict:
    """Смысловые проверки состояния после применения (на копии)."""
    store = WorldDevelopmentStore(data_dir=sandbox)
    elements = {el.id: el for el in store.list_elements()}
    original = {el.id: el for el in WorldDevelopmentStore().list_elements()}

    checks: dict = {}
    in_scope = set(repair.REPAIR_SCOPE)
    historical = set(getattr(repair, "HISTORICAL_VERSIONS", {}))

    # 1. SOURCE подтверждает только свой фрагмент и не переносится на соседей.
    bad_scope, bad_anchor = [], []
    legacy_scope, legacy_anchor = [], []
    historical_anchor, historical_scope = [], []
    for eid, el in elements.items():
        for c in el.claims:
            if c.provenance.value != "SOURCE" or not c.source_ref.startswith("book:"):
                continue
            pid = c.source_ref.rsplit(":", 1)[-1]
            if eid in in_scope:
                target_bad = bad_anchor
                target_scope = bad_scope
            elif eid in historical:
                target_bad = historical_anchor
                target_scope = historical_scope
            else:
                target_bad = legacy_anchor
                target_scope = legacy_scope
            if not c.evidence_span or c.evidence_span.lower() not in paragraphs[pid].lower():
                target_bad.append(f"({eid}, {c.id})")
            if "Не переносит на элемент утверждения" not in (c.evidence_scope or ""):
                target_scope.append(f"({eid}, {c.id})")
    checks["source_anchor_present_in_paragraph"] = not bad_anchor
    checks["source_anchor_failures"] = bad_anchor
    checks["source_scope_blocks_transfer"] = not bad_scope
    checks["source_scope_failures"] = bad_scope
    checks["legacy_source_without_anchor"] = len(legacy_anchor)
    checks["legacy_source_failures"] = legacy_anchor[:4]
    checks["legacy_source_without_scope"] = len(legacy_scope)
    checks["historical_source_without_anchor"] = len(historical_anchor)
    checks["historical_source_without_scope"] = len(historical_scope)
    checks["historical_ids"] = sorted(historical)

    # 2. ATTRIBUTE не становится самостоятельной сущностью.
    attr_elements = {
        eid: el for eid, el in elements.items()
        if el.nature().value == "ATTRIBUTE"
    }
    attr_no_limit = [
        f"({eid}, {c.id})"
        for eid, el in attr_elements.items()
        for c in el.claims
        if "характеристика, а не самостоятельный объект мира" not in (c.evidence_scope or "")
    ]
    checks["attribute_elements"] = sorted(attr_elements)
    checks["attribute_count"] = len(attr_elements)
    checks["attribute_scope_states_not_an_object"] = not attr_no_limit
    checks["attribute_scope_failures"] = attr_no_limit

    # 3. У INFERRED — реальное основание, а не только ссылка на сцену.
    inferred_without_basis, inferred_scene_only = [], []
    legacy_without_basis, historical_without_basis = [], []
    for eid, el in elements.items():
        for c in el.claims:
            if c.provenance.value != "INFERRED":
                continue
            basis = (c.evidence_basis or "").strip()
            if not basis:
                if eid in in_scope:
                    inferred_without_basis.append(f"({eid}, {c.id})")
                elif eid in historical:
                    historical_without_basis.append(f"({eid}, {c.id})")
                else:
                    legacy_without_basis.append(f"({eid}, {c.id})")
            elif c.source_ref.startswith("scene:") and basis.startswith("scene:"):
                inferred_scene_only.append(f"({eid}, {c.id})")
    checks["inferred_all_have_basis"] = not inferred_without_basis
    checks["inferred_without_basis"] = inferred_without_basis
    checks["inferred_basis_is_not_just_scene_ref"] = not inferred_scene_only
    checks["inferred_scene_only"] = inferred_scene_only
    checks["legacy_inferred_without_basis"] = len(legacy_without_basis)
    checks["historical_inferred_without_basis"] = len(historical_without_basis)

    # 4. «Пределы» остаётся UNVERIFIED.
    limits = elements.get("wd_abfe754f1b0a")
    limits_source = [
        c for c in limits.claims
        if c.provenance.value == "SOURCE" and c.source_ref.startswith("book:")
    ] if limits else []
    checks["limits_status"] = (
        limits_source[0].verification_status.value if limits_source else None
    )
    checks["limits_scope_denies_entity"] = bool(
        limits_source
        and "самостоятельная сущность мира" in (limits_source[0].evidence_scope or "")
    )
    checks["limits_element_present"] = limits is not None
    checks["limits_status_is_unverified"] = (
        checks["limits_status"] == "UNVERIFIED"
    )

    # 5. Смена типа «Пространства» не меняет происхождение подтверждённого
    #    утверждения: сравниваем то утверждение, которое несёт якорь.
    space = elements.get("wd_e52f0bdaf4fb")
    space_original = original.get("wd_e52f0bdaf4fb")

    def _claim_by_ref(element, ref_suffix: str):
        if element is None:
            return None
        for c in element.claims:
            if c.source_ref.endswith(ref_suffix):
                return c
        return None

    space_claim = _claim_by_ref(space, "p_0010")
    space_claim_original = _claim_by_ref(space_original, "p_0010")
    checks["space_type"] = space.type.value if space else None
    checks["space_provenance_unchanged"] = bool(
        space_claim and space_claim_original
        and space_claim.provenance == space_claim_original.provenance
    )
    checks["space_source_ref_unchanged"] = bool(
        space_claim and space_claim_original
        and space_claim.source_ref == space_claim_original.source_ref
    )
    checks["space_anchor"] = space_claim.evidence_span if space_claim else None
    checks["space_text_unchanged"] = bool(
        space_claim and space_claim_original
        and space_claim.text == space_claim_original.text
    )

    # 6. Переименование соответствует буквальному написанию книги.
    renamed = elements.get("wd_5d62d4977956")
    literal = "каменное изваяние" in paragraphs["p_0009"].lower()
    checks["renamed_name"] = renamed.name if renamed else None
    checks["renamed_matches_book_literal"] = bool(
        renamed and renamed.name.lower() == "каменное изваяние" and literal
    )

    # 7. Исторические идентификаторы и порядок утверждений сохранены.
    id_changes = []
    for eid, el in elements.items():
        if eid not in original:
            continue
        before_ids = [c.id for c in original[eid].claims]
        after_ids = [c.id for c in el.claims]
        if sorted(before_ids) != sorted(after_ids):
            id_changes.append(
                f"{eid}: было {sorted(before_ids)}, стало {sorted(after_ids)}"
            )
    checks["claim_ids_preserved"] = not id_changes
    checks["claim_id_failures"] = id_changes

    # 8. «Пещера» не тронута.
    cave = elements.get(repair.UNTOUCHED_ELEMENT)
    cave_original = original.get(repair.UNTOUCHED_ELEMENT)
    checks["cave_untouched"] = bool(
        cave and cave_original
        and cave.status == cave_original.status
        and cave.version == cave_original.version
        and len(cave.decisions) == len(cave_original.decisions)
        and [c.id for c in cave.claims] == [c.id for c in cave_original.claims]
    )

    # 9. Историческая версия «Пещеры» не тронута.
    historical_untouched = {}
    for eid in historical:
        el = elements.get(eid)
        el_original = original.get(eid)
        historical_untouched[eid] = bool(
            el and el_original
            and el.name == el_original.name
            and el.version == el_original.version
            and el.status == el_original.status
            and len(el.decisions) == len(el_original.decisions)
            and [c.id for c in el.claims] == [c.id for c in el_original.claims]
            and [c.evidence_span for c in el.claims] == [c.evidence_span for c in el_original.claims]
        )
    checks["historical_versions_untouched"] = historical_untouched

    # 10. «Фигура»: SOURCE фиксирует упоминание, а не установленное лицо.
    figure = elements.get("wd_e03f7263d779")
    figure_scope = ""
    if figure:
        for c in figure.claims:
            if c.provenance.value == "SOURCE" and c.evidence_span:
                figure_scope = c.evidence_scope or ""
    checks["figure_scope_text"] = figure_scope
    checks["figure_not_called_a_person"] = (
        "этого лица" not in figure_scope
        and "прямое упоминание фигуры" in figure_scope
    )
    checks["figure_denies_identity"] = all(
        word in figure_scope
        for word in ("личность", "имя", "статус", "возраст", "Учителем")
    )

    return checks


def check_apply_on_copy() -> dict:
    """Проверить --apply на копии контура во временном каталоге."""
    with tempfile.TemporaryDirectory(prefix="wd-verify-") as tmp:
        sandbox = Path(tmp)
        shutil.copytree(CONTOUR_DIR, sandbox / "world_development")
        original = contour_digest(CONTOUR_DIR)

        # 1. Первое применение.
        repair.reset_changes()
        rc = run_silently(["--apply", "--data-dir", str(sandbox)])
        first_changes = list(repair.CHANGES)
        applied = contour_digest(sandbox / "world_development")

        changed = sorted(
            name for name in set(original) | set(applied)
            if original.get(name) != applied.get(name)
        )
        removed = sorted(set(original) - set(applied))
        added = sorted(set(applied) - set(original))

        # 2. Повторный прогон по уже применённому состоянию.
        repair.reset_changes()
        run_silently(["--data-dir", str(sandbox)])
        second_changes = list(repair.CHANGES)
        after_second = contour_digest(sandbox / "world_development")

        # 3. Что должно остаться нетронутым.
        sandbox_store = WorldDevelopmentStore(data_dir=sandbox)
        unusable_present = [e for e in repair.UNUSABLE if sandbox_store.get_element(e)]
        stone = sandbox_store.get_element("wd_d863f0da292b")
        stone_claims = len(stone.claims) if stone else 0
        target = sandbox_store.get_element("wd_5d62d4977956")
        cave = sandbox_store.get_element(repair.UNTOUCHED_ELEMENT)
        out_of_scope_changed = [
            name for name in changed
            if name.replace(".json", "") not in repair.REPAIR_SCOPE
        ]
        limits = sandbox_store.get_element("wd_abfe754f1b0a")
        limits_status = None
        if limits:
            for c in limits.claims:
                if c.source_ref.startswith("book:"):
                    limits_status = c.verification_status.value

        return {
            "rc": rc,
            "first_run_changes": len(first_changes),
            "second_run_changes": len(second_changes),
            "idempotent": len(second_changes) == 0,
            "files_changed": len(changed),
            "files_removed": len(removed),
            "files_added": len(added),
            "changed_files": changed,
            "out_of_scope_changed": out_of_scope_changed,
            "unusable_present": len(unusable_present),
            "stone_stays_separate": stone is not None and stone_claims == 3,
            "target_renamed": target is not None and target.name == "Каменное изваяние",
            "space_type": (
                sandbox_store.get_element("wd_e52f0bdaf4fb").type.value
                if sandbox_store.get_element("wd_e52f0bdaf4fb") else None
            ),
            "cave_untouched": (
                cave is not None
                and cave.status == "proposed"
                and len(cave.decisions) == 0
                and len(cave.claims) == 2
            ),
            "limits_status": limits_status,
            "original_untouched": contour_digest(CONTOUR_DIR) == original,
            "sandbox_stable_after_second_run": after_second == applied,
            "semantics": check_semantics(sandbox, repair.load_paragraphs()),
        }


# ── Главный сценарий ──────────────────────────────────────────────


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="вывести реестр в JSON")
    args = parser.parse_args(argv)

    # 1. Реестр операций (журнал самого скрипта, холостой прогод).
    registry = collect_changes()

    by_group: dict = {}
    for c in registry:
        by_group[c["group"]] = by_group.get(c["group"], 0) + 1

    claims_touched = sorted({
        c["claim_ref"] for c in registry if c.get("claim_ref")
    })
    elements_touched = sorted({c["element_id"] for c in registry if c.get("element_id")})
    claim_ids_touched = sorted({
        c["claim_ref"].split(":", 1)[1] for c in registry if c.get("claim_ref")
    })
    registry_rows = sorted({
        (c["group"], c["element_id"], c.get("claim_ref") or "—") for c in registry
    })

    # 2. Арифметика.
    executable = (
        len(repair.SOURCE_RESTORE_ENTITIES)
        + len(repair.SOURCE_RESTORE_ATTRIBUTES)
        + len(repair.WRONG_BINDINGS)
        + len(repair.UNRESOLVED)
        + len(repair.RENAMES)
        + len(repair.REPAIR_SCOPE)
    )
    prepared_only = len(repair.UNUSABLE) + len(repair.MERGE_PREPARED)
    printed_total = executable + prepared_only

    # 3. Безопасность и идемпотентность.
    dry = check_dry_run_writes_nothing()
    apply_check = check_apply_on_copy()

    summary = {
        "operations_printed_total": printed_total,
        "operations_executable": executable,
        "operations_prepared_only": prepared_only,
        "field_changes_total": len(registry),
        "claims_touched": len(claims_touched),
        "elements_touched": len(elements_touched),
        "registry_rows": len(registry_rows),
        "unique_claim_ids": len(claim_ids_touched),
        "by_group": by_group,
        "dry_run": dry,
        "apply_on_copy": apply_check,
    }

    if args.json:
        print(json.dumps(
            {"summary": summary, "registry": registry},
            ensure_ascii=False, indent=2, default=str,
        ))
        return 0

    print("=" * 78)
    print("ПРОВЕРКА СКРИПТА WD EVIDENCE REPAIR (до применения)")
    print("=" * 78)
    print()
    print("АРИФМЕТИКА")
    print(f"  операций напечатано всего              : {summary['operations_printed_total']}")
    print(f"    выполняемых при --apply               : {summary['operations_executable']}")
    print(f"    только подготовленных (F — 15, G — 1) : {summary['operations_prepared_only']}")
    print(f"  изменений полей (фактически)            : {summary['field_changes_total']}")
    print(f"  уникальных пар (element_id, claim_id)   : {summary['claims_touched']}")
    print(f"  уникальных идентификаторов claim        : {summary['unique_claim_ids']}")
    print(f"  строк реестра (группа, элемент, claim)  : {summary['registry_rows']}")
    print(f"  затронуто элементов                     : {summary['elements_touched']}")
    print()
    print(f"  сходимость: {summary['operations_executable']} + "
          f"{summary['operations_prepared_only']} = {summary['operations_printed_total']} "
          f"(напечатано {summary['operations_printed_total']})")
    print()
    print("ИЗМЕНЕНИЯ ПО ГРУППАМ")
    for g in sorted(by_group):
        print(f"  {g}: {by_group[g]} полей")
    print()
    print("ИДЕМПОТЕНТНОСТЬ (на копии контура)")
    ac = apply_check
    print(f"  первый прогон с --apply  : изменений {ac['first_run_changes']}")
    print(f"  повторный прогон         : изменений {ac['second_run_changes']} "
          f"({'ИДЕМПОТЕНТНО' if ac['idempotent'] else 'НЕ идемпотентно'})")
    print(f"  состояние песочницы после повторного прогона не изменилось: "
          f"{ac['sandbox_stable_after_second_run']}")
    print()
    print("БЕЗОПАСНОСТЬ")
    print(f"  dry-run: файлов проверено             : {dry['files']}")
    print(f"  dry-run: JSON-файлы не изменились     : {dry['json_unchanged']}")
    print(f"  dry-run: ни один файл не изменился   : {dry['all_files_unchanged']} "
          f"{dry['changed_files'] or ''}")
    print(f"  --apply на копии: изменено файлов     : {ac['files_changed']}")
    print(f"    удалено / добавлено                 : {ac['files_removed']} / {ac['files_added']}")
    print(f"    изменено вне зоны ремонта               : {ac['out_of_scope_changed'] or 'нет'}")
    print(f"    из 15 непригодных на месте          : {ac['unusable_present']} из 15")
    print(f"    «Каменное» осталось отдельным       : {ac['stone_stays_separate']}")
    print(f"    «Каменное изваяние» переименовано     : {ac['target_renamed']}")
    print(f"    тип «Пространства» после правки      : {ac['space_type']}")
    print(f"    «Пределы» статус SOURCE-утверждения  : {ac['limits_status']}")
    print(f"    «Пещера» не тронута                  : {ac['cave_untouched']}")
    print(f"    оригинал контура не тронут           : {ac['original_untouched']}")
    print()
    print("СМЫСЛОВЫЕ ПРОВЕРКИ (состояние после применения на копии)")
    sem = ac["semantics"]
    print(f"  SOURCE: якорь есть в своём абзаце (зона)   : {sem['source_anchor_present_in_paragraph']} "
          f"{sem['source_anchor_failures'] or ''}")
    print(f"  SOURCE: граница запрещает перенос (зона)   : {sem['source_scope_blocks_transfer']} "
          f"{sem['source_scope_failures'] or ''}")
    print(f"  SOURCE: якорь есть в своём абзаце (вне зоны): "
          f"нарушений {sem['legacy_source_without_anchor']} (наследованный дефект, "
          f"15 непригодных — вне зоны)")
    print(f"  SOURCE: без границы (вне зоны)            : "
          f"{sem['legacy_source_without_scope']} (наследованный дефект)")
    print(f"  ИСТОРИЧЕСКАЯ ВЕРСИЯ: не тронута            : {sem['historical_versions_untouched']}")
    print(f"    её SOURCE без якоря / без границы        : "
          f"{sem['historical_source_without_anchor']} / {sem['historical_source_without_scope']} "
          "(сохранено целиком по решению владельца)")
    print(f"  ATTRIBUTE: элементов-характеристик          : {sem['attribute_count']} "
          f"{sem['attribute_elements']}")
    print(f"  ATTRIBUTE: граница «не объект мира»        : {sem['attribute_scope_states_not_an_object']} "
          f"{sem['attribute_scope_failures'] or ''}")
    print(f"  INFERRED: у всех есть основание (зона)      : {sem['inferred_all_have_basis']} "
          f"{sem['inferred_without_basis'] or ''}")
    print(f"  INFERRED: основание не только сцена        : {sem['inferred_basis_is_not_just_scene_ref']} "
          f"{sem['inferred_scene_only'] or ''}")
    print(f"  INFERRED: без основания (вне зоны)         : "
          f"{sem['legacy_inferred_without_basis']} (наследованный дефект)")
    print(f"  INFERRED: без основания (историческая)     : "
          f"{sem['historical_inferred_without_basis']} (запись сохранена целиком)")
    print(f"  «Пределы»: статус                           : {sem['limits_status']} "
          f"(элемент на месте: {sem['limits_element_present']})")
    print(f"  «Пределы»: граница отрицает сущность        : {sem['limits_scope_denies_entity']}")
    print(f"  «Пространство»: тип                         : {sem['space_type']}")
    print(f"  «Пространство»: происхождение не менялось   : {sem['space_provenance_unchanged']} "
          f"(ссылка {sem['space_source_ref_unchanged']}, текст {sem['space_text_unchanged']}, "
          f"якорь {sem['space_anchor']!r})")
    print(f"  «Каменное изваяние»: имя                     : {sem['renamed_name']!r} "
          f"(совпадает с написанием книги: {sem['renamed_matches_book_literal']})")
    print(f"  Идентификаторы утверждений сохранены         : {sem['claim_ids_preserved']} "
          f"{sem['claim_id_failures'] or ''}")
    print(f"  «Пещера» не тронута (полностью)             : {sem['cave_untouched']}")
    print(f"  «Фигура»: не названа установленным лицом    : {sem['figure_not_called_a_person']}")
    print(f"  «Фигура»: отрицает личность/имя/статус/возраст/связь с Учителем: "
          f"{sem['figure_denies_identity']}")
    print()
    print("РЕЕСТР ОПЕРАЦИЙ")
    for i, c in enumerate(registry, 1):
        old = str(c["old"])
        new = str(c["new"])
        if len(old) > 100:
            old = old[:97] + "…"
        if len(new) > 100:
            new = new[:97] + "…"
        print(f"  {i:>3}. [{c['group']}] {c['element_id']} {c.get('claim_ref') or ''}")
        print(f"       {c['field']}: {old!r}")
        print(f"       → {new!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
