#!/usr/bin/env python
"""Отчёт покрытия шести осей в карточках знаний (этап 2).

Собирает карточки по списку сущностей и показывает:

- распределение происхождения, проверки и допустимости по всем утверждениям;
- покрытие по источникам;
- примеры утверждений с разными состояниями доказательности.

Скрипт ничего не меняет: он только собирает и показывает.

Использование::

    python scripts/kc_provenance_report.py
    python scripts/kc_provenance_report.py --entities Аркаим,Пещера
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CORE = REPO / "core" / "CORE"
if str(CORE) not in sys.path:
    sys.path.insert(0, str(CORE))

from knowledge_card.builder import KnowledgeCardBuilder  # noqa: E402

DEFAULT_ENTITIES = (
    "Аркаим",
    "Пещера",
    "Велик",
    "Гиперборея",
    "Учитель",
    "Кали Юга",
    "Атлантида",
    "Сатья Юга",
)


def _value(axis) -> str:
    return axis.value if axis is not None else "— не определено —"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--entities", default="", help="список сущностей через запятую")
    args = parser.parse_args()

    entities = (
        [e.strip() for e in args.entities.split(",") if e.strip()]
        if args.entities
        else list(DEFAULT_ENTITIES)
    )

    builder = KnowledgeCardBuilder()

    origin_counter: Counter[str] = Counter()
    verification_counter: Counter[str] = Counter()
    admissibility_counter: Counter[str] = Counter()
    nature_counter: Counter[str] = Counter()
    legacy_counter: Counter[str] = Counter()
    evidence_counter: Counter[str] = Counter()
    per_source: dict[str, Counter] = defaultdict(Counter)
    examples: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    total_claims = 0
    total_sources = 0
    empty_sources = 0

    print("=" * 96)
    print("ОТЧЁТ ПОКРЫТИЯ ШЕСТИ ОСЕЙ В КАРТОЧКАХ ЗНАНИЙ")
    print("=" * 96)
    print(f"  сущностей: {len(entities)}")
    print()

    for entity in entities:
        card = builder.build(entity)
        total_sources += len(card.sources)
        claims = [c for s in card.sources for c in s.claims]
        total_claims += len(claims)
        for source in card.sources:
            if not source.claims:
                empty_sources += 1
            for claim in source.claims:
                axes = claim.axes
                if axes is None:
                    continue
                origin = _value(axes.origin)
                verification = _value(axes.verification)
                admissibility = _value(axes.admissibility)
                origin_counter[origin] += 1
                verification_counter[verification] += 1
                admissibility_counter[admissibility] += 1
                nature_counter[_value(axes.nature)] += 1
                legacy_counter[str(axes.legacy_category)] += 1
                has_evidence = any(
                    (
                        axes.evidence_span,
                        axes.evidence_scope,
                        axes.evidence_basis,
                    )
                )
                evidence_counter[
                    "есть доказательство" if has_evidence else "доказательства нет"
                ] += 1
                per_source[source.source_name][admissibility] += 1
                key = f"{origin} / {verification} / {admissibility}"
                if len(examples[key]) < 3:
                    examples[key].append(
                        (entity, source.source_name, claim.text[:70])
                    )

    def show(title: str, counter: Counter) -> None:
        total = sum(counter.values())
        print(f"--- {title} ---")
        if not total:
            print("  нет утверждений")
            return
        for name, count in counter.most_common():
            share = count * 100 // total
            print(f"  {name:34s} {count:5d}  ({share}%)")
        print()

    print(f"  собрано источников: {total_sources} (пустых: {empty_sources})")
    print(f"  собрано утверждений: {total_claims}")
    print()
    show("ПРОИСХОЖДЕНИЕ (origin)", origin_counter)
    show("СОСТОЯНИЕ ПРОВЕРКИ (verification)", verification_counter)
    show("ДОПУСТИМОСТЬ (admissibility)", admissibility_counter)
    show("ПРИРОДА (nature)", nature_counter)
    show("LEGACY-КАТЕГОРИЯ (перенесена как есть)", legacy_counter)
    show("ДОКАЗАТЕЛЬСТВО", evidence_counter)

    print("--- ПОКРЫТИЕ ПО ИСТОЧНИКАМ ---")
    for name in sorted(per_source):
        counter = per_source[name]
        total = sum(counter.values())
        parts = ", ".join(f"{k} — {v}" for k, v in counter.most_common())
        print(f"  {name:20s} утверждений {total:4d}  ({parts})")
    print()

    print("--- ПРИМЕРЫ УТВЕРЖДЕНИЙ С РАЗНЫМИ СОСТОЯНИЯМИ ---")
    for key in sorted(examples):
        origin, verification, admissibility = key.split(" / ")
        print(f"\n  [{origin} / {verification} / {admissibility}]")
        for entity, source, text in examples[key]:
            print(f"    · {entity} ({source}): {text}")
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
