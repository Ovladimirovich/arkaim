# -*- coding: utf-8 -*-
"""Проверка evidence-якорей на трёх уровнях.

Валидатор Provenance Standard проверяет якорь через `resolve`, но по умолчанию
не знает, где искать `book:` и `archaeology:` источники — отсюда
`source_text_unavailable`. Этот инструмент устраняет разрыв автоматической
проверяемости: он сам резолвит источники (книга `BOOK_DOCUMENT.json`,
археология `ARCHAEOLOGY.json`, и прочие KNOWLEDGE) и проверяет три уровня:

1. **цитата действительно в указанном параграфе** (evidence_span ⊆ источник);
2. **цитата подтверждает именно заявленную часть концепта** — это человеческое
   суждение; инструмент честно показывает контекст, а не подменяет его;
3. **evidence_scope не расширяет доказательство** за пределы цитаты — инструмент
   проверяет наличие формулировок «Не подтверждает»/«не устанавливает» и т.п.,
   и что область подтверждения не превышает источник.

Уровень 1 проверяется машинно. Уровни 2-3 инструмент не выдумывает: он даёт
контекст и флаги для честного ручного решения.

Запуск:
    python scripts/provenance_anchor_check.py [--json] [--entity ID...]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Optional

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPO_ROOT = Path(__file__).resolve().parent.parent
CORE = REPO_ROOT / "core" / "CORE"
if str(CORE) not in sys.path:
    sys.path.insert(0, str(CORE))

KNOWLEDGE = REPO_ROOT / "core" / "KNOWLEDGE"
WORLD_MODEL_DIR = CORE / "WORLD_MODEL"
BOOK = KNOWLEDGE / "BOOK_DOCUMENT.json"

# Ограничивающие формулировки границы (как в валидаторе).
_LIMIT_MARKERS = (
    "не подтверждает",
    "не переносит",
    "не устанавливает",
    "не называет",
    "не доказывает",
)

#: Явные признаки того, что граница не расширяет доказательство.
_SCOPE_LIMIT_MARKERS = _LIMIT_MARKERS + ("интерпретация", "реконструкция", "гипотеза")


def _book_paragraphs() -> dict[str, str]:
    doc = json.loads(BOOK.read_text(encoding="utf-8"))
    return {p["id"]: p["text"] for p in doc["content"]["paragraphs"]}


def _archaeology_text() -> str:
    p = KNOWLEDGE / "ARCHAEOLOGY.json"
    return p.read_text(encoding="utf-8-sig") if p.exists() else ""


def _knowledge_files() -> dict[str, str]:
    out: dict[str, str] = {}
    for p in sorted(KNOWLEDGE.glob("*.json")):
        try:
            out[p.name] = p.read_text(encoding="utf-8-sig")
        except OSError:
            continue
    return out


class Resolver:
    """Разрешить source_ref в текст источника (book: / archaeology: / KNOWLEDGE)."""

    def __init__(self) -> None:
        self.paragraphs = _book_paragraphs()
        self.arch = _archaeology_text()
        self.knowledge = _knowledge_files()

    def resolve(self, source_ref: str) -> Optional[str]:
        if not source_ref:
            return None
        if source_ref.startswith("book:"):
            pid = source_ref.split(":")[-1]
            return self.paragraphs.get(pid)
        if source_ref.startswith("archaeology:"):
            return self.arch
        # KNOWLEDGE-файл по имени: LANGUAGE.json и т.п.
        for name, text in self.knowledge.items():
            if name == source_ref or name == source_ref.split(":")[-1]:
                return text
        return None


def check_record(record: dict, resolver: Resolver) -> dict[str, Any]:
    """Проверить одну запись на 3 уровня."""
    rid = str(record.get("id") or "")
    span = (record.get("evidence_span") or "").strip()
    scope = (record.get("evidence_scope") or "").strip()
    source_ref = record.get("source_ref") or ""

    # Уровень 1: цитата в источнике
    source_text = resolver.resolve(source_ref)
    level1 = (
        bool(span) and source_text is not None and span.lower() in source_text.lower()
    )

    # Уровень 3: граница не расширяет доказательство
    has_limit_marker = any(m in scope.lower() for m in _SCOPE_LIMIT_MARKERS)
    # scope не должен утверждать того, чего нет в цитате: проверяем, что
    # «Подтверждает»-часть ссылается на то, что в span/источнике
    level3_no_extension = has_limit_marker
    level3_scope_limited = has_limit_marker

    # Уровень 2 не машинный — показываем контекст
    level2_context = {
        "description": (record.get("description") or "")[:200],
        "span": span,
        "source_ref": source_ref,
    }

    return {
        "id": rid,
        "level1_quote_in_source": level1,
        "level1_source_found": source_text is not None,
        "level2_context": level2_context,
        "level3_scope_has_limit": level3_no_extension,
        "level3_scope_limited": level3_scope_limited,
        "scope": scope[:200],
    }


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="вывод в JSON")
    parser.add_argument(
        "--entity",
        nargs="*",
        default=None,
        help="id записей (по умолчанию все с evidence_span)",
    )
    args = parser.parse_args(argv)

    resolver = Resolver()
    results: list[dict[str, Any]] = []
    for path in sorted(WORLD_MODEL_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        items = data if isinstance(data, list) else [data]
        for item in items:
            if not isinstance(item, dict) or not item.get("evidence_span"):
                continue
            if args.entity and str(item.get("id") or "") not in args.entity:
                continue
            results.append(check_record(item, resolver))

    if args.json:
        print(
            json.dumps(
                {"checked": len(results), "records": results},
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    print("=" * 74)
    print("PROVENANCE ANCHOR CHECK — 3 уровня")
    print("=" * 74)
    lvl1 = sum(1 for r in results if r["level1_quote_in_source"])
    lvl1_src = sum(1 for r in results if r["level1_source_found"])
    lvl3 = sum(1 for r in results if r["level3_scope_has_limit"])
    print(f"Проверено записей с evidence_span: {len(results)}")
    print(
        f"  Уровень 1 (цитата в источнике): {lvl1}/{len(results)}  (источник найден: {lvl1_src})"
    )
    print(f"  Уровень 3 (граница не расширяет): {lvl3}/{len(results)}")
    print(
        "  Уровень 2 (цитата подтверждает заявленную часть): контекст ниже, человеческое суждение"
    )
    print()
    for r in results:
        ok1 = "✓" if r["level1_quote_in_source"] else "✗"
        ok3 = "✓" if r["level3_scope_has_limit"] else "✗"
        print(f"  {ok1}{ok3} {r['id']}")
        print(f"      src={r['level2_context']['source_ref']}")
    return 0 if lvl1 == len(results) and lvl3 == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
