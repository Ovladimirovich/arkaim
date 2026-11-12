#!/usr/bin/env python
"""Отчёт покрытия ссылок на источник.

Собирает реальные ссылки, которые используют потребители Knowledge Cards и
других контуров, и прогоняет их через резолвер.

Показывает:

- сколько ссылок проверено;
- сколько разрешается, сколько не разрешается, сколько неоднозначно;
- какие форматы пока не поддерживаются;
- какие потребители используют каждый формат.

Скрипт **ничего не меняет**: он только считает и показывает.

Использование::

    python scripts/source_ref_coverage.py
    python scripts/source_ref_coverage.py --entities Аркаим,Пещера
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CORE = REPO_ROOT / "core" / "CORE"
if str(CORE) not in sys.path:
    sys.path.insert(0, str(CORE))

from knowledge_card.builder import KnowledgeCardBuilder  # noqa: E402
from provenance_standard.source_ref import (  # noqa: E402
    SourceRefStatus,
    resolve_source_ref,
)

KNOWLEDGE_DIR = REPO_ROOT / "core" / "KNOWLEDGE"

DEFAULT_ENTITIES = (
    "Аркаим",
    "Пещера",
    "Велик",
    "Гиперборея",
    "Учитель",
    "Кали Юга",
    "Атлантида",
    "Океания",
    "Архат",
    "Святилище",
    "Подземный город",
    "Гардарика",
    "Синташта",
)

#: Потребители и то, откуда берутся их ссылки.
CONSUMERS: tuple[tuple[str, str], ...] = (
    ("Реестр связей «утверждение → событие»", "temporal"),
    ("Реестр связей «фрагмент → сцена»", "screenplay_links"),
)


def _card_refs_by_source(
    builder: KnowledgeCardBuilder, entities: list[str]
) -> dict[str, list[str]]:
    """Ссылки карточек, разделённые по источнику."""
    refs: dict[str, list[str]] = defaultdict(list)
    for entity in entities:
        try:
            card = builder.build(entity)
        except Exception:
            continue
        for source in card.sources:
            for claim in source.claims:
                if claim.source_ref:
                    refs[source.source_name].append(claim.source_ref)
    return refs


def _temporal_claim_ids() -> list[str]:
    """Идентификаторы утверждений реестра «утверждение → событие».

    Реестр адресует утверждения **идентификатором**, а не ссылкой на
    источник: идентификатор вычисляется из текста и адреса фрагмента.
    """
    path = KNOWLEDGE_DIR / "claim_temporal_links.json"
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    items = data.get("links") if isinstance(data, dict) else data
    if isinstance(items, dict):
        items = list(items.values())
    return [
        str(item.get("claim_id") or "")
        for item in items or []
        if isinstance(item, dict) and item.get("claim_id")
    ]


def _registry_refs(name: str, key: str) -> list[str]:
    """Ссылки из реестров: идентификаторы утверждений и чанков сцен."""
    path = KNOWLEDGE_DIR / name
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    items = data.get(key) if isinstance(data, dict) else data
    if isinstance(items, dict):
        items = list(items.values())
    refs: list[str] = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        chunk_id = str(item.get("book_chunk_id") or "")
        if chunk_id:
            refs.append(f"book:{chunk_id}")
    return refs


def _format_of(ref: str) -> str:
    if ":" not in ref:
        return "(без префикса)"
    prefix = ref.split(":", 1)[0]
    if prefix.endswith(".json"):
        return prefix
    if prefix == "book" and ref.startswith("book:chunk:"):
        return "book:chunk:<id>"
    return prefix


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

    by_consumer: dict[str, list[str]] = defaultdict(list)
    card_refs = _card_refs_by_source(builder, entities)
    for source_name, refs in card_refs.items():
        by_consumer[f"Knowledge Cards (источник «{source_name}»)"] = list(refs)
    for consumer, kind in CONSUMERS:
        if kind == "temporal":
            by_consumer[consumer] = _registry_refs(
                "claim_temporal_links.json", "links"
            )
        elif kind == "screenplay_links":
            by_consumer[consumer] = _registry_refs("screenplay_links.json", "links")

    print("=" * 96)
    print("ПОКРЫТИЕ ССЫЛОК НА ИСТОЧНИК")
    print("=" * 96)
    print(f"  сущностей для обхода: {len(entities)}")
    print()

    totals = Counter()
    per_format: dict[str, Counter] = defaultdict(Counter)
    per_format_consumers: dict[str, set] = defaultdict(set)
    unresolved: list[tuple[str, str, str]] = []
    ambiguous: list[tuple[str, str, str]] = []
    unsupported: list[tuple[str, str, str]] = []

    for consumer, refs in by_consumer.items():
        status_counter = Counter()
        for ref in refs:
            result = resolve_source_ref(ref)
            status_counter[result.status.value] += 1
            totals[result.status.value] += 1
            fmt = _format_of(ref)
            per_format[fmt][result.status.value] += 1
            per_format_consumers[fmt].add(consumer)
            if result.status in (
                SourceRefStatus.MISSING,
                SourceRefStatus.INVALID,
            ):
                unresolved.append((consumer, ref, result.reason))
            elif result.status is SourceRefStatus.AMBIGUOUS:
                ambiguous.append((consumer, ref, result.reason))
            elif result.status is SourceRefStatus.UNSUPPORTED:
                unsupported.append((consumer, ref, result.reason))
        total = sum(status_counter.values())
        print(f"  {consumer}: проверено {total}")
        for status, count in status_counter.most_common():
            print(f"      {status:12s} {count}")
    print()

    checked = sum(totals.values())
    resolved = totals.get("RESOLVED", 0)
    missing = totals.get("MISSING", 0)
    ambiguous_n = totals.get("AMBIGUOUS", 0)
    invalid = totals.get("INVALID", 0)
    unsupported_n = totals.get("UNSUPPORTED", 0)

    print("--- ИТОГ ---")
    print(f"  проверено ссылок: {checked}")
    print(f"  разрешается: {resolved} ({resolved * 100 // max(checked, 1)}%)")
    print(f"  не разрешается (MISSING): {missing}")
    print(f"  неоднозначно (AMBIGUOUS): {ambiguous_n}")
    print(f"  некорректно (INVALID): {invalid}")
    print(f"  формат не поддерживается (UNSUPPORTED): {unsupported_n}")
    print()

    print("--- ПО ФОРМАТАМ ---")
    for fmt in sorted(per_format):
        counter = per_format[fmt]
        total = sum(counter.values())
        parts = ", ".join(f"{k} — {v}" for k, v in counter.most_common())
        consumers = ", ".join(sorted(per_format_consumers[fmt]))
        print(f"  {fmt:28s} {total:4d}  ({parts})")
        print(f"      потребители: {consumers}")
    print()

    # Реестр «утверждение → событие» адресует утверждения идентификатором,
    # а не ссылкой: показываем, сколько из них соответствует реальному
    # фрагменту книги.
    claim_ids = _temporal_claim_ids()
    if claim_ids:
        from narrative_engine.provenance.claim import CanonClaim

        chunks = json.loads(
            (KNOWLEDGE_DIR / "enriched_chunks.json").read_text(encoding="utf-8")
        )
        if isinstance(chunks, dict):
            chunks = list(chunks.values())
        by_claim = {
            CanonClaim.make_id(
                str(chunk.get("text") or ""),
                source_id="book",
                location=f"chunk:{chunk.get('id')}",
            ): str(chunk.get("id"))
            for chunk in chunks
            if isinstance(chunk, dict) and chunk.get("id")
        }
        matched = [cid for cid in claim_ids if cid in by_claim]
        print("--- РЕЕСТР «УТВЕРЖДЕНИЕ → СОБЫТИЕ» ---")
        print(f"  утверждений в реестре: {len(claim_ids)}")
        print(f"  соответствуют реальному фрагменту книги: {len(matched)}")
        print("  (реестр адресует утверждения идентификатором, а не ссылкой на источник)")
        print()

    if unresolved:
        print("--- НЕРЕШАЁННЫЕ ССЫЛКИ ---")
        for consumer, ref, reason in unresolved:
            print(f"  [{consumer}] {ref}")
            print(f"      {reason}")
        print()
    if ambiguous:
        print("--- НЕОДНОЗНАЧНЫЕ ССЫЛКИ (автоматически не исправляются) ---")
        for consumer, ref, reason in ambiguous:
            print(f"  [{consumer}] {ref}")
            print(f"      {reason}")
        print()
    if unsupported:
        print("--- НЕПОДДЕРЖИВАЕМЫЕ ФОРМАТЫ ---")
        for consumer, ref, reason in unsupported:
            print(f"  [{consumer}] {ref}")
            print(f"      {reason}")
        print()

    return 0


if __name__ == "__main__":
    sys.exit(main())
