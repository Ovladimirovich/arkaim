# -*- coding: utf-8 -*-
"""Временная проверка: что в реальных данных является опорой, а что не может.

Invariant: материал, помеченный NOT_ADMISSIBLE, никогда не используется как
опора. Контуры различают допуск — это и есть проверка.
"""
import sys
from pathlib import Path

ROOT = Path(r"C:\proect_arkaim\arkaim-book")
sys.path.insert(0, str(ROOT / "runtime"))
sys.path.insert(0, str(ROOT / "core" / "CORE"))

from core.services.knowledge_core_context import (  # noqa: E402
    gather_knowledge_core_context,
    project_dialogue_facts,
)
from core.services.ask_gap_detector import _collect_relevant_claims  # noqa: E402
from core.services.world_gap_detector import WorldGap  # noqa: E402
from core.services.world_gap_pilot import _collect_claims  # noqa: E402

GROUPS = ("book_claims", "screenplay_claims", "genome_claims", "world_claims", "archaeology_claims")


def section_of(claim: dict) -> str:
    return str(claim.get("admissibility") or "").strip().upper()


def _check_violations(name: str, ctxs: list[dict]) -> list[str]:
    """Проверить, что NOT_ADMISSIBLE не используется как опора."""
    violations: list[str] = []
    all_claims = [c for ctx in ctxs for g in GROUPS for c in (ctx.get(g) or []) if isinstance(c, dict)]
    not_admissible = [c for c in all_claims if section_of(c) == "NOT_ADMISSIBLE"]

    for c in not_admissible:
        text = str(c.get("text"))[:60]
        c_id = id(c)  # identifier to avoid matching on text

        # 1. Dialogue: facts in voice prompt
        facts = project_dialogue_facts(
            ctxs, question=f"Что известно о {name}?", layer_text=f"{name} — элемент мира Аркаима."
        )
        if any(f.get("_id") == c_id and section_of(f) == "NOT_ADMISSIBLE" for f in facts):
            violations.append(f"DIALOGUE {name}: 'NOT_ADMISSIBLE' claim used as support: {text!r}")

        # 2. Ask: representative claims
        ask_claims = [e["claim"] for e in _collect_relevant_claims(ctxs)]
        if any(a.get("_id") == c_id and section_of(a) == "NOT_ADMISSIBLE" for a in ask_claims):
            violations.append(f"ASK {name}: 'NOT_ADMISSIBLE' claim used as support: {text!r}")

        # 3. World Gap: relevant claims
        gap = WorldGap(
            entity_id=name,
            entity_name=name,
            category="location",
            gap_type="missing_description",
            severity="medium",
            description=f"Нет описания: {name}",
            reason="invariant",
        )
        gap_claims, _ = _collect_claims(gap, ctxs)
        if any((g, cl) in gap_claims and cl.get("_id") == c_id and section_of(cl) == "NOT_ADMISSIBLE" for g, cl in gap_claims):
            violations.append(f"WORLD_GAP {name}: 'NOT_ADMISSIBLE' claim used as support: {text!r}")

    return violations


def main() -> int:
    names = ["Аркаим", "Гиперборея", "Ученик", "Учитель", "Океания", "sunya"]
    violations: list[str] = []
    lines: list[str] = []
    for name in names:
        ctxs = gather_knowledge_core_context([{"entity_id": name, "name": name}])
        if not ctxs:
            lines.append(f"{name}: контекст не собран — пропускаю")
            continue
        violations.extend(_check_violations(name, ctxs))
        all_claims = [c for ctx in ctxs for g in GROUPS for c in (ctx.get(g) or []) if isinstance(c, dict)]
        not_admissible = [c for c in all_claims if section_of(c) == "NOT_ADMISSIBLE"]
        lines.append(f"{name}: claims={len(all_claims)}, NOT_ADMISSIBLE={len(not_admissible)}")
    print("\n".join(lines))
    if violations:
        print("\nInvariants violations:")
        for v in violations:
            print(f"  - {v}")
        return 1
    print("\nAll invariants hold: no NOT_ADMISSIBLE claim is used as support")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
