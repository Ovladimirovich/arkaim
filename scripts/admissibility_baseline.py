"""Замер зрелости допуска: где знание используется и с каким допуском.

Инструмент **только читает**. Он считает, как материал с разными значениями
``admissibility`` проходит через контуры, использующие знание:

- вход: Knowledge Core-контексты сущностей (groups claims из карточек);
- Dialogue: ``project_dialogue_facts`` — что попадает в voice_prompt;
- Ask: ``ask_gap_detector._collect_relevant_claims`` — что считается опорой пробела;
- World Gap: ``world_gap_pilot._collect_claims`` — что допускается в описание мира.

Секции:
- ``support`` — ``ADMISSIBLE`` (можно опираться);
- ``qualified`` — ``CONDITIONAL`` (только с оговоркой);
- ``restricted`` — ``NOT_ADMISSIBLE`` (нельзя выдавать за подтверждение);
- ``unmarked`` — осей нет (старые данные, чужие источники).

Назначение — честное сравнение «до/после» при распространении правила допуска.
Без снимка «до» изменение чисел нельзя отличить от регресса.

Запуск:
    python scripts/admissibility_baseline.py
    python scripts/admissibility_baseline.py --entities Аркаим Гиперборея --json
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "runtime"))
sys.path.insert(0, str(REPO_ROOT / "core" / "CORE"))

SECTIONS = ("support", "qualified", "restricted", "unmarked")
_SECTION_OF = {
    "ADMISSIBLE": "support",
    "CONDITIONAL": "qualified",
    "NOT_ADMISSIBLE": "restricted",
}

DEFAULT_ENTITIES = ("Аркаим", "Гиперборея", "Ученик", "Учитель", "Океания", "sunya")


def section_of(claim: dict) -> str:
    return _SECTION_OF.get(str(claim.get("admissibility") or "").strip(), "unmarked")


def tally(items: list[dict]) -> dict[str, int]:
    counter: Counter[str] = Counter(section_of(item) for item in items)
    result = {name: counter.get(name, 0) for name in SECTIONS}
    result["total"] = sum(counter.values())
    return result


def collect(entities: list[str]) -> dict:
    from core.services.ask_gap_detector import _collect_relevant_claims
    from core.services.knowledge_core_context import (
        DIALOGUE_FACTS_MAX,
        gather_knowledge_core_context,
        project_dialogue_facts,
        render_dialogue_facts_block,
    )
    from core.services.world_gap_detector import WorldGap
    from core.services.world_gap_pilot import _collect_claims

    per_entity: dict[str, dict] = {}
    aggregates = {
        "input_claims": Counter(),
        "dialogue_facts": Counter(),
        "ask_support": Counter(),
        "gap_relevant": Counter(),
    }
    labelled_dialogues = 0

    for name in entities:
        contexts = gather_knowledge_core_context([{"entity_id": name, "name": name}])
        if not contexts:
            per_entity[name] = {"error": "контекст не собран"}
            continue

        groups = (
            "book_claims",
            "screenplay_claims",
            "genome_claims",
            "world_claims",
            "archaeology_claims",
        )
        claims = [c for ctx in contexts for group in groups for c in (ctx.get(group) or []) if isinstance(c, dict)]
        input_tally = tally(claims)
        aggregates["input_claims"].update({k: v for k, v in input_tally.items() if k != "total"})

        # Dialogue: проекция в voice_prompt (правило уже внедрено).
        question = f"Что известно о {name}?"
        layer = f"{name} — элемент мира Аркаима."
        facts = project_dialogue_facts(contexts, question=question, layer_text=layer)
        dialogue_tally = tally(facts)
        aggregates["dialogue_facts"].update({k: v for k, v in dialogue_tally.items() if k != "total"})
        block = render_dialogue_facts_block(facts)
        has_marks = bool(facts) and any(f.get("admissibility") for f in facts)
        labelled_dialogues += 1 if (has_marks and ("нельзя использовать как подтверждение" in block or "только с оговоркой" in block)) else 0

        # Ask: опора для отчёта о пробеле.
        ask_claims = [entry["claim"] for entry in _collect_relevant_claims(contexts)]
        ask_tally = tally(ask_claims)
        aggregates["ask_support"].update({k: v for k, v in ask_tally.items() if k != "total"})

        # World Gap: материал, допускаемый в описание мира.
        gap = WorldGap(
            entity_id=name,
            entity_name=name,
            category="location",
            gap_type="missing_description",
            severity="medium",
            description=f"Нет описания: {name}",
            reason="baseline",
        )
        relevant, excluded = _collect_claims(gap, contexts)
        gap_tally = tally([claim for _group, claim in relevant])
        aggregates["gap_relevant"].update({k: v for k, v in gap_tally.items() if k != "total"})

        per_entity[name] = {
            "input": input_tally,
            "dialogue": dialogue_tally,
            "ask": ask_tally,
            "gap_relevant": gap_tally,
            "gap_excluded": len(excluded),
            "dialogue_limit": DIALOGUE_FACTS_MAX,
        }

    return {
        "entities": per_entity,
        "totals": {key: {name: counter.get(name, 0) for name in SECTIONS} for key, counter in aggregates.items()},
        "dialogues_with_marks": labelled_dialogues,
        "dialogues_total": len(per_entity),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--entities", nargs="*", default=list(DEFAULT_ENTITIES), help="имена сущностей")
    parser.add_argument("--json", action="store_true", help="вывод в JSON")
    args = parser.parse_args(argv)

    data = collect(list(args.entities))

    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0

    headers = ("support", "qualified", "restricted", "unmarked", "total")
    print("=" * 86)
    print("ЗАМЕР ДОПУСКА (только чтение)")
    print("=" * 86)
    for name, row in data["entities"].items():
        if "error" in row:
            print(f"{name:14} — {row['error']}")
            continue
        print(f"{name}")
        for stage in ("input", "dialogue", "ask", "gap_relevant"):
            t = row[stage]
            print(f"    {stage:12} " + "  ".join(f"{h}={t[h]}" for h in headers))
    print()
    print("ИТОГО:")
    for stage, label in (
        ("input_claims", "вход (все claims)"),
        ("dialogue_facts", "в voice_prompt"),
        ("ask_support", "опора Ask"),
        ("gap_relevant", "опора World Gap"),
    ):
        t = data["totals"][stage]
        total = sum(t.values()) or 1
        print(f"    {label:22} " + "  ".join(f"{k}={v}" for k, v in t.items()) + f"  ({100 * t.get('restricted', 0) // total}% restricted)")
    print(f"    диалогов с метками допуска: {data['dialogues_with_marks']} из {data['dialogues_total']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
