#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Очистка контура World Development: группы F и G, историческая версия, база вывода.

Операции обратимые: записи не удаляются с диска, а переводятся в состояние
``rejected`` / ``superseded``. Полная история остаётся в записях и в
снимках ``core/OS_DATA/_snapshots/``.

Что делает:
- **F** — 15 непригодных элементов выводятся из активного контура
  (состояние ``rejected``, запись и её история сохраняются);
- **G** — «Каменное» объединяется с «Каменным изваянием»: якорь образа
  расширяется до полного оборота из книги, старая запись переводится в
  состояние ``superseded`` с указанием, кем она заменена;
- **историческая версия** «Пещеры» переводится в ``superseded``: подтверждение
  несёт текущая «Пещера»;
- **«Пещера»** получает явное основание вывода; статус не меняется —
  принятие остаётся решением владельца.

Режим по умолчанию — просмотр. Запись выполняется только с ``--apply``.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import sys
from pathlib import Path
from typing import Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
CORE = REPO_ROOT / "core" / "CORE"
if str(CORE) not in sys.path:
    sys.path.insert(0, str(CORE))
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from world_development.extractor import (  # noqa: E402
    UNIVERSAL_LIMIT,
    build_scope,
)
from world_development.models import (  # noqa: E402
    ElementType,
    ProvenanceCategory,
    VerificationStatus,
    WorldDevelopmentElement,
)
from world_development.store import WorldDevelopmentStore  # noqa: E402

from scripts.wd_evidence_repair import book_phrase  # noqa: E402

SNAPSHOT = REPO_ROOT / "core" / "OS_DATA" / "_snapshots" / "wd_2026-11-12" / "records"

#: 15 непригодных элементов: шумовые слова сцены без якорей и связей.
UNUSABLE = [
    "wd_432a5395ee5c",  # Сидящая
    "wd_4a12a7db0af8",  # Глубине
    "wd_1a69d43199ef",  # Была
    "wd_2850878bee8b",  # Давно
    "wd_1d4234bd00ed",  # Очень
    "wd_069f9417d5f6",  # Уйдя
    "wd_3c3325766ddd",  # Изменённом
    "wd_776abc7796b4",  # Состоянии
    "wd_dcb25ded6470",  # Тело
    "wd_11ef94e99009",  # Нашло
    "wd_0375e48638d1",  # Приют
    "wd_c08650b37e4c",  # Этот
    "wd_e5a1d39dd7ea",  # Земной
    "wd_afa4142b62c1",  # Суеты
    "wd_7ee11cd14a7a",  # Месте
]

#: Решение владельца (2026-11-12): «Пределы» выводится из активного контура
#: как неподтверждённый самостоятельный элемент. Запись, утверждения, статус
#: UNVERIFIED и история сохраняются; физическое удаление запрещено.
UNCONFIRMED = [
    {
        "element_id": "wd_abfe754f1b0a",   # Пределы
        "reason": (
            "Решение владельца: элемент выводится из активного контура как "
            "неподтверждённый самостоятельный элемент. Слово «пределы» в абзаце "
            "p_0010 употреблено, но общее слово в обороте не доказывает объекта "
            "мира. Запись, утверждения, статус UNVERIFIED и история сохраняются; "
            "физическое удаление запрещено."
        ),
    },
]

#: Объединение G: «Каменное» → «Каменное изваяние».
MERGE = {
    "from": "wd_d863f0da292b",       # Каменное
    "to": "wd_5d62d4977956",         # Каменное изваниие
    "from_claim": "claim_63c0b469",
    "anchor": book_phrase("p_0009", "словно "),   # полный оборот из книги
    "paragraph": "p_0009",
}

#: Историческая версия «Пещеры» заменена текущей «Пещерой».
HISTORICAL_CAVE = {"old": "wd_a27f6002b9f9", "current": "wd_212fd1df1492"}

#: Текущая «Пещера» — только основание вывода, без принятия.
CAVE_CURRENT = "wd_212fd1df1492"


def load_paragraphs() -> dict:
    with io.open(REPO_ROOT / "core" / "KNOWLEDGE" / "BOOK_DOCUMENT.json", encoding="utf-8") as f:
        doc = json.load(f)
    return {p["id"]: p["text"] for p in doc["content"]["paragraphs"]}


def atomic_write(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _meta_snapshot(element: WorldDevelopmentElement) -> tuple:
    """Состояние системного утверждения элемента — для проверки изменений."""
    meta = next(
        (c for c in element.claims
         if c.provenance == ProvenanceCategory.INFERRED and c.source_ref.startswith("scene:")),
        None,
    )
    if meta is None:
        return ()
    return (meta.evidence_span, meta.evidence_basis, meta.evidence_scope,
            meta.verification_status.value)


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true",
                        help="выполнить операции (по умолчанию — только план)")
    parser.add_argument("--data-dir", default=None, help="каталог хранилища")
    args = parser.parse_args(argv)

    store = WorldDevelopmentStore(data_dir=Path(args.data_dir) if args.data_dir else None)
    elements = {el.id: el for el in store.list_elements()}
    paragraphs = load_paragraphs()
    report: list[str] = []

    # ── F: 15 непригодных ──────────────────────────────────────────
    for eid in UNUSABLE:
        el = elements.get(eid)
        if el is None:
            report.append(f"F  {eid}: ОТСУТСТВУЕТ — пропущено")
            continue
        copy = SNAPSHOT / f"{eid}.json"
        report.append(
            f"F  {eid} «{el.name}»: вывод из активного контура. "
            f"связей: {len(el.links)}, решений: {len(el.decisions)}, "
            f"копия в снимке: {'есть' if copy.exists() else 'НЕТ'}"
        )
        if args.apply:
            if store.record_status(eid) in ("rejected", "superseded"):
                pass  # уже выведен — повторно ничего не делаем
            else:
                store.reject_element(
                    eid,
                    by="author",
                    note=(
                        "Элемент не содержит самостоятельной ценности: имя — шумовое слово "
                        "сцены, утверждения не имеют якорей в книге, связей нет. "
                        "Запись и её история сохранены; копия — в снимке wd_2026-11-12."
                    ),
                )

    # ── U: «Пределы» — неподтверждённый самостоятельный элемент ─────
    for op in UNCONFIRMED:
        eid = op["element_id"]
        el = elements.get(eid)
        if el is None:
            report.append(f"U  {eid}: ОТСУТСТВУЕТ — пропущено")
            continue
        unverified = sum(
            1 for c in el.claims if c.verification_status == VerificationStatus.UNVERIFIED
        )
        report.append(
            f"U  {eid} «{el.name}»: вывод из активного контура как "
            f"неподтверждённый самостоятельный элемент. "
            f"утверждений с UNVERIFIED: {unverified}, история сохраняется"
        )
        if args.apply and store.record_status(eid) not in ("rejected", "superseded"):
            store.reject_element(eid, by="author", note=op["reason"])

    # ── G: объединение «Каменного» с «Каменным изванием» ─────────
    src = elements.get(MERGE["from"])
    dst = elements.get(MERGE["to"])
    if src is None or dst is None:
        report.append("G: элементы объединения не найдены — пропущено")
    else:
        text = paragraphs[MERGE["paragraph"]]
        pos = text.lower().find(MERGE["anchor"])
        claim = next((c for c in dst.claims if c.provenance == ProvenanceCategory.SOURCE
                      and c.evidence_span), None)
        report.append(
            f"G  {MERGE['from']} «{src.name}» → {MERGE['to']} «{dst.name}»: "
            f"якорь образа расширен до полного оборота «{MERGE['anchor']}» "
            f"[{pos}:{pos + len(MERGE['anchor'])}]; старая запись станет superseded"
        )
        if args.apply:
            changed = False
            if claim is not None:
                if claim.evidence_span != MERGE["anchor"]:
                    claim.evidence_span = MERGE["anchor"]
                    changed = True
                # Граница подтверждения — тем же построением, что и в ремонте:
                # иначе тексты разойдутся и повторный прогон будет не нулевым.
                scope = build_scope(ElementType.IMAGE, MERGE["anchor"])
                if claim.evidence_scope != scope:
                    claim.evidence_scope = scope
                    changed = True
            link_notes = (
                "История перенесена в «Каменное изваниие»: якорь образа — полный "
                f"оборот «{MERGE['anchor']}». Идентификаторы утверждений сохранены."
            )
            if not any(
                link.get("element_id") == dst.id and link.get("relation") == "объединено_с"
                for link in src.links
            ):
                src.add_link(dst.id, "объединено_с", link_notes)
                changed = True
            # Системное утверждение образа приводится к тому же якорю.
            from scripts.wd_evidence_repair import op_set_meta_basis  # noqa: E402

            before_meta = _meta_snapshot(dst)
            op_set_meta_basis({MERGE["to"]: dst}, [])
            if _meta_snapshot(dst) != before_meta:
                changed = True
            if changed:
                dst.record_decision(
                    "modify",
                    by="author",
                    note="Объединение с «Каменное» (группа G): якорь образа расширен до полного оборота.",
                )
                record = store.get(dst.id)
                record.payload = dst.model_dump(mode="json")
                atomic_write(store.record_path(dst.id),
                             json.dumps(record.model_dump(mode="json"),
                                        ensure_ascii=False, indent=2))
            # Связь на объединение сохраняется в самой старой записи.
            if any(link.get("relation") == "объединено_с" for link in src.links):
                src_record = store.get(src.id)
                src_record.payload = src.model_dump(mode="json")
                atomic_write(store.record_path(src.id),
                             json.dumps(src_record.model_dump(mode="json"),
                                        ensure_ascii=False, indent=2))
            if store.record_status(MERGE["from"]) not in ("rejected", "superseded"):
                store.supersede_element(
                    MERGE["from"],
                    superseded_by=MERGE["to"],
                    by="author",
                    note="Объединено с «Каменное изванием». Запись сохранена целиком.",
                )

    # ── Историческая версия «Пещеры» ───────────────────────────────
    old = elements.get(HISTORICAL_CAVE["old"])
    if old is None:
        report.append("H: историческая версия не найдена — пропущено")
    else:
        report.append(
            f"H  {HISTORICAL_CAVE['old']} «{old.name}»: историческая версия, "
            f"заменена «{HISTORICAL_CAVE['current']}» → superseded. "
            "Запись не переписывается."
        )
        if args.apply:
            store.supersede_element(
                HISTORICAL_CAVE["old"],
                superseded_by=HISTORICAL_CAVE["current"],
                by="author",
                note=(
                    "Предыдущая версия элемента. Подтверждение несёт текущая запись. "
                    "Запись сохранена целиком, история не переписывается."
                ),
            )

    # ── Текущая «Пещера»: только основание вывода ──────────────────
    cave = elements.get(CAVE_CURRENT)
    if cave is None:
        report.append("C: текущая «Пещера» не найдена — пропущено")
    else:
        meta = next(
            (c for c in cave.claims
             if c.provenance == ProvenanceCategory.INFERRED and c.source_ref.startswith("scene:")),
            None,
        )
        if meta is None:
            report.append("C: у «Пещеры» нет системного мета-утверждения — пропущено")
        else:
            basis = (
                "Основание вывода: опорный фрагмент «пещеры» дословно встречается "
                "в абзаце книги p_0009 — подтверждается само упоминание элемента, "
                "а не его свойства. Личность, статус и назначение места текстом "
                "не установлены; намерение автора остаётся отдельным уровнем."
            )
            report.append(
                f"C  {CAVE_CURRENT} «{cave.name}»: основание вывода указано явно, "
                f"статус элемента не меняется ({cave.status}), принятие — решение владельца"
            )
            if args.apply:
                before = _meta_snapshot(cave)
                meta.evidence_basis = basis
                meta.evidence_scope = (
                    "Подтверждает: само наличие упоминания «пещеры» в абзаце p_0009. "
                    "Это вывод системы, а не цитата книги. "
                    f"{UNIVERSAL_LIMIT}"
                )
                meta.verification_status = VerificationStatus.PARTIAL
                if _meta_snapshot(cave) != before:
                    cave.record_decision(
                        "modify",
                        by="author",
                        note="Указано явное основание вывода. Принятие элемента не выполняется.",
                    )
                    record = store.get(cave.id)
                    record.payload = cave.model_dump(mode="json")
                    atomic_write(
                        store.record_path(cave.id),
                        json.dumps(record.model_dump(mode="json"), ensure_ascii=False, indent=2),
                    )

    print("=" * 78)
    print("ОЧИСТКА КОНТУРА WORLD DEVELOPMENT" + (" (ПРИМЕНЕНО)" if args.apply else " (ПЛАН)"))
    print("=" * 78)
    for line in report:
        print(f"  {line}")
    print()
    if not args.apply:
        print("РЕЖИМ ПРОСМОТРА: ничего не записано.")
        return 0
    print("Запись выполнена.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
