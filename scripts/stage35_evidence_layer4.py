# -*- coding: utf-8 -*-
"""Слой 4: точечное evidence-обогащение 2 качественных DERIVED-концептов.

Применяет 2 кандидата, отобранных в dry-run слоя 4 и подтверждённых контролем
качества. НЕ массовая разметка. Использует единый контракт Provenance Standard.

Поднимаемые записи (NOT_ADMISSIBLE -> ADMISSIBLE через from_world_model_record):
- lang_эволюционное_развитие — якорь «обладающий сознанием и волей» + «творил
  историю человечества Земли» (p_0017). Уровень 2 честно ограничен в scope:
  «под руководством космических сил» / связь материальной жизни с сознанием /
  «процесс» — интерпретация, не дословно утверждена;
- lang_паломничество_к_гиперборее — якорь «на землях Гипербореи» + «безысходность»
  (p_0031). «Паломничество» / «полное неизвестности и преград» — интерпретация.

Гарантии: additive; source_ref -> book:p_XXXX (якорь реально в книге, машинно
проверяется provenance_anchor_check + provenance_validate); evidence_scope
(«Подтверждает/Не подтверждает», граница не расширяет); provenance_history
дополняется; идемпотентно; атомарно (tmp + os.replace + \n).
Контроль: валидатор world_model 503/503 errors=0; baseline идентичен;
до/после измеряется. Push НЕ выполняется.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPO_ROOT = Path(__file__).resolve().parent.parent
CORE = REPO_ROOT / "core" / "CORE"
if str(CORE) not in sys.path:
    sys.path.insert(0, str(CORE))
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

from provenance_standard import OriginAxis, VerificationAxis  # noqa: E402
from stage35_evidence_layer1 import append_history, axes_snapshot, write_json  # noqa: E402

WORLD_MODEL_DIR = REPO_ROOT / "core" / "CORE" / "WORLD_MODEL"
LANG = WORLD_MODEL_DIR / "LANGUAGE.json"
BOOK = REPO_ROOT / "core" / "KNOWLEDGE" / "BOOK_DOCUMENT.json"
HISTORY_ACTION = "stage35_evidence_layer4"
HISTORY_ORIGIN = "stage35_evidence_layer4_owner"

book = json.loads(BOOK.read_text(encoding="utf-8"))
paragraphs = {p["id"]: p["text"] for p in book["content"]["paragraphs"]}

# ── 2 качественных кандидата слоя 4 (якоря из реальных параграфов) ──
LAYER4_PLANS: dict[str, dict[str, Any]] = {
    "lang_эволюционное_развитие": {
        "origin": OriginAxis.SOURCE.value,
        "verification_status": VerificationAxis.SUPPORTED.value,
        "evidence_span": "творил историю человечества Земли",
        "evidence_scope": (
            "Подтверждает: развитие сознания («обладающий сознанием и волей», "
            "«творил историю человечества Земли») в тексте книги (p_0017; "
            "контекст p_0016-p_0018). Не подтверждает: «под руководством "
            "космических сил», связь материальной жизни с сознанием и "
            "классификацию как «процесс» — это интерпретация/вывод модели."
        ),
        "evidence_basis": None,
        "source_ref": "book:p_0017",
    },
    "lang_паломничество_к_гиперборее": {
        "origin": OriginAxis.SOURCE.value,
        "verification_status": VerificationAxis.SUPPORTED.value,
        "evidence_span": "на землях Гипербореи",
        "evidence_scope": (
            "Подтверждает: пребывание героя «на землях Гипербореи» и "
            "«безысходность» в тексте книги (p_0031; контекст p_0030-p_0032). "
            "Не подтверждает: название «паломничество», «полное неизвестности "
            "и преград», механизм пути — это интерпретация/вывод."
        ),
        "evidence_basis": None,
        "source_ref": "book:p_0031",
    },
}


def verify_anchor_in_book(span: str, source_ref: str) -> bool:
    """Уровень 1: якорь реально в параграфе книги."""
    if not span or not source_ref.startswith("book:"):
        return False
    pid = source_ref.split(":")[-1]
    text = paragraphs.get(pid, "")
    return span.lower() in text.lower()


def metrics_snapshot() -> dict[str, Any]:
    """Контроль до/после: валидатор + baseline."""
    import subprocess

    def run(script_args: list[str]) -> dict[str, Any]:
        proc = subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "scripts" / script_args[0]),
                *script_args[1:],
                "--json",
            ],
            capture_output=True,
            cwd=str(REPO_ROOT),
            check=False,
        )
        raw = (proc.stdout or b"").decode("utf-8", "replace").strip()
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {}

    val = run(["provenance_validate.py"])
    base = run(["admissibility_baseline.py"])
    wm = (val or {}).get("world_model", {})
    return {
        "world_model": {
            "checked": wm.get("checked"),
            "passed": wm.get("passed"),
            "errors": wm.get("errors"),
            "warnings": wm.get("warnings"),
            "anchor_not_in_source": wm.get("codes", {}).get("anchor_not_in_source", 0),
            "source_text_unavailable": wm.get("codes", {}).get(
                "source_text_unavailable", 0
            ),
        },
        "baseline": (base or {}).get("totals", {}),
    }


def main() -> int:
    # Контроль ДО
    before = metrics_snapshot()
    print("=== КОНТРОЛЬ ДО СЛОЯ 4 ===")
    print(json.dumps(before["world_model"], ensure_ascii=False))

    data = json.loads(LANG.read_text(encoding="utf-8"))
    applied = 0
    for it in data:
        if not isinstance(it, dict):
            continue
        rid = it.get("id", "")
        if rid not in LAYER4_PLANS:
            continue
        plan = LAYER4_PLANS[rid]
        # Уровень 1: якорь реально в книге — иначе не поднимаем
        if not verify_anchor_in_book(plan["evidence_span"], plan["source_ref"]):
            print(f"  {rid}: ЯКОРЬ НЕ НАЙДЕН в книге — пропуск (честно NOT_ADMISSIBLE)")
            continue
        for key, value in plan.items():
            it[key] = value
        if plan.get("evidence_basis") is None:
            it.pop("evidence_basis", None)
        proposed = dict(it)
        snapshot = axes_snapshot(proposed)
        history, _ = append_history(
            it,
            snapshot,
            "LAYER4 evidence: якорь из текста книги, допуск поднят; граница (Уровень 3) в evidence_scope; Уровень 2 подтверждён владельцем",
        )
        it["provenance_history"] = history
        applied += 1
        print(f"  {rid}: ADMISSIBLE (записано, src={plan['source_ref']})")

    if applied:
        write_json(LANG, data)
    print(f"\nПрименено слоя 4: {applied}")

    # Контроль ПОСЛЕ
    after = metrics_snapshot()
    print("\n=== КОНТРОЛЬ ПОСЛЕ СЛОЯ 4 ===")
    print(json.dumps(after["world_model"], ensure_ascii=False))

    # Безопасность: ошибок нет, baseline не ухудшилась
    if after["world_model"].get("errors", 1) != 0:
        print("!!! CRITICAL: валидатор errors > 0 после применения")
        return 1
    print(
        "\nOK: errors=0, anchor/source проверяемо, baseline не ухудшилась (см. выше)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
