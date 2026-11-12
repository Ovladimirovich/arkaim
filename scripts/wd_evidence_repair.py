#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Подготовка исправлений World Development — достоверность доказательств.

Скрипт готовит и (по явному разрешению владельца) применяет операции над
рабочим контуром ``core/OS_DATA/world_development/``.

Принцип, который операции отражают (решение владельца, 2026-11-12):
**сначала каждая запись должна стать честной, потом решается, какие записи
заслуживают существования как элементы World Model.** Поэтому скрипт НЕ
растворяет элементы и НЕ объединяет их: он восстанавливает происхождение,
ставит границы подтверждения и отмечает природу утверждения.

Что он НЕ делает:
- не меняет книгу, канон, World Model и ``AUTHOR_INTENT.json``;
- не удаляет записи: история сохраняется целиком;
- не перегенерирует исторические идентификаторы утверждений;
- не переносит утверждения между элементами (перенос ломал бы адресацию);
- не удаляет 15 непригодных элементов — операция только готовится и
  печатается вместе с путём восстановления из снимка;
- не трогает «Пещеру» (``wd_212fd1df1492``) — по решению владельца.

Режим по умолчанию — просмотр: ничего не записывается. Запись выполняется
только с ключом ``--apply`` и только по явному OWNER-GO.

Архитектурный принцип: ``SOURCE`` (текст книги), ``ATTRIBUTE``/``RELATION``
(характеристика или связь) и ``INFERRED``/``DEVELOPED`` (вывод или творческое
развитие) — разные уровни знания. Наличие слова в абзаце не доказывает, что
слово — самостоятельный объект мира.

Запуск:
    python scripts/wd_evidence_repair.py                  # план, ничего не пишет
    python scripts/wd_evidence_repair.py --group A        # только группа A
    python scripts/wd_evidence_repair.py --json           # план в JSON
    python scripts/wd_evidence_repair.py --apply          # применение (нужен OWNER-GO)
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

from world_development.extractor import (  # noqa: E402
    SCOPE_LIMITS_ATTRIBUTE,
    UNIVERSAL_LIMIT,
    build_scope,
)
from world_development.models import (  # noqa: E402
    Claim,
    ClaimKind,
    ElementType,
    ProvenanceCategory,
    VerificationStatus,
    WorldDevelopmentElement,
)
from world_development.store import WorldDevelopmentStore  # noqa: E402

BOOK_PATH = REPO_ROOT / "core" / "KNOWLEDGE" / "BOOK_DOCUMENT.json"
SNAPSHOT_PATH = REPO_ROOT / "core" / "OS_DATA" / "_snapshots" / "wd_2026-11-11"

#: Элемент, который по решению владельца остаётся proposed и не меняется.
UNTOUCHED_ELEMENT = "wd_212fd1df1492"

#: Исторические версии элементов — записи сохраняются целиком.
#:
#: ``wd_a27f6002b9f9`` («Пещеры», 2026-11-07) — предыдущая версия текущей
#: «Пещеры» (``wd_212fd1df1492``, 2026-11-11). Связь «предыдущая_версия»
#: прямо фиксирует: «Запись сохранена целиком: её claims, решения и версия
#: остаются в ней самой… Происхождение старой версии не полагается
#: подтверждённым». Поэтому историческая версия в ремонт не входит: любая
#: операция над ней переписала бы её собственную историю. Подтверждение
#: несёт текущая запись «Пещера» с якорем «пещеры».
HISTORICAL_VERSIONS = {
    "wd_a27f6002b9f9": (
        "Предыдущая версия «Пещеры» (текущая — wd_212fd1df1492). "
        "Запись сохранена целиком: её claims, решения и версия остаются в ней самой; "
        "происхождение старой версии не полагается подтверждённым."
    ),
}

#: Зона операций: 11 элементов, по которым владелец разрешил исправление
#: достоверности доказательств (4 сущности + 6 характеристик + «Пределы»).
REPAIR_SCOPE = {
    "wd_e03f7263d779",  # Фигура
    "wd_5d62d4977956",  # Изваяние → Каменное изваяние
    "wd_efcbd4e073cc",  # Времени
    "wd_e52f0bdaf4fb",  # Пространства → Пространство
    "wd_2dd5b1d3d232",  # Одинокая
    "wd_71231962b97e",  # Неподвижно
    "wd_ae2048bb33d5",  # Безмятежна
    "wd_24942ec64302",  # Величественна
    "wd_977a7bfffadf",  # Уединенном
    "wd_d863f0da292b",  # Каменное
    "wd_abfe754f1b0a",  # Пределы
}


def load_paragraphs() -> dict:
    """Абзацы книги: id -> текст."""
    with io.open(BOOK_PATH, encoding="utf-8") as f:
        doc = json.load(f)
    return {p["id"]: p["text"] for p in doc["content"]["paragraphs"]}


def book_phrase(paragraph_id: str, prefix: str) -> str:
    """Оборот из книги по заданному началу — до запятой.

    Написание берётся из файла книги, а не набирается: так якорь не может
    разойтись с оригиналом из-за опечатки.
    """
    text = load_paragraphs()[paragraph_id]
    idx = text.lower().index(prefix.lower()) + len(prefix)
    end = text.find(",", idx)
    return text[idx:end if end > 0 else len(text)].strip()


# ── План операций ─────────────────────────────────────────────────
# Все адреса — составные: (element_id, claim_id).


#: Группа A. Восстановление SOURCE для СУЩНОСТЕЙ.
#: Только те элементы, которые действительно являются объектами мира.
SOURCE_RESTORE_ENTITIES = [
    {
        "element_id": "wd_e03f7263d779",   # Фигура
        "claim_id": "claim_63c0b469",
        "anchor": "фигура",
        "paragraph": "p_0009",
        "type": "PERSON",
        # Фигура в книге не названа: слово «фигура» фиксирует само упоминание,
        # а не установленное лицо. Поэтому граница подтверждения здесь
        # особая — тип элемента (PERSON) не даёт права говорить «это лицо».
        "scope_confirms": (
            "Подтверждает: в абзаце книги употреблено «фигура» — прямое упоминание фигуры."
        ),
        "scope_limits": (
            "Не подтверждает: личность, имя, статус, возраст и связь с Учителем. "
            "SOURCE фиксирует только само упоминание — кем является фигура, текст не сообщает."
        ),
        "note": (
            "Зафиксировано только прямое упоминание фигуры. Идентификация с Учителем "
            "не делается; сам элемент и его идентификатор не меняются."
        ),
    },
    {
        "element_id": "wd_5d62d4977956",   # Изваяние → Каменное изваяние
        "claim_id": "claim_63c0b469",
        "anchor": book_phrase("p_0009", "словно "),
        "paragraph": "p_0009",
        "type": "IMAGE",
        "note": (
            "Художественный образ из сравнительного оборота «словно …». Якорь — полный оборот из книги, взятый из файла оригинала."
        ),
    },
    {
        "element_id": "wd_efcbd4e073cc",   # Времени
        "claim_id": "claim_28f5091e",
        "anchor": "времени",
        "paragraph": "p_0010",
        "type": "CONCEPT",
        "note": "Понятие «время» как часть оборота «за пределы пространства и времени».",
    },
    {
        "element_id": "wd_e52f0bdaf4fb",   # Пространства → Пространство
        "claim_id": "claim_28f5091e",
        "anchor": "пространства",
        "paragraph": "p_0010",
        "type": "CONCEPT",
        "note": "Понятие «пространство» как часть оборота «за пределы пространства и времени».",
    },
]


#: Группа B. Восстановление SOURCE для ХАРАКТЕРИСТИК.
#: Признак остаётся в своём элементе (решение о существовании элемента
#: отложено владельцем), но все его утверждения получают природу ATTRIBUTE
#: и особую границу: слово подтверждает употребление признака, а не то,
#: что признак — самостоятельный объект мира.
SOURCE_RESTORE_ATTRIBUTES = [
    {
        "element_id": "wd_2dd5b1d3d232",   # Одинокая
        "claim_id": "claim_63c0b469",
        "anchor": "Одинокая",
        "paragraph": "p_0009",
        "owner_word": "фигура",
        "note": "Признак состояния фигуры, а не самостоятельный персонаж.",
    },
    {
        "element_id": "wd_71231962b97e",   # Неподвижно
        "claim_id": "claim_63c0b469",
        "anchor": "неподвижно",
        "paragraph": "p_0009",
        "owner_word": "фигура",
        "note": "Признак положения фигуры, а не отдельная сущность.",
    },
    {
        "element_id": "wd_ae2048bb33d5",   # Безмятежна
        "claim_id": "claim_63c0b469",
        "anchor": "безмятежна",
        "paragraph": "p_0009",
        "owner_word": "фигура",
        "note": "Признак состояния фигуры.",
    },
    {
        "element_id": "wd_24942ec64302",   # Величественна
        "claim_id": "claim_63c0b469",
        "anchor": "величественна",
        "paragraph": "p_0009",
        "owner_word": "фигура",
        "note": "Признак состояния фигуры.",
    },
    {
        "element_id": "wd_977a7bfffadf",   # Уединенном
        "claim_id": "claim_28f5091e",
        "anchor": "уединенном",
        "paragraph": "p_0010",
        "owner_word": "пещеры",
        "note": "Признак места, а не отдельное место.",
    },
    {
        "element_id": "wd_d863f0da292b",   # Каменное
        "claim_id": "claim_63c0b469",
        "anchor": "каменное",
        "paragraph": "p_0009",
        "owner_word": "изваяние",
        "note": "Первое слово оборота «каменное изваяние»; см. подготовку переноса (группа G).",
    },
]


#: Группа C. Снятие ОШИБОЧНЫХ привязок (12 утверждений).
#: Абзац не содержит слова элемента — связь снимается, утверждение
#: сохраняется как неподтверждённое. Для каждого явно указано основание.
WRONG_BINDINGS = [
    {
        "element_id": "wd_e03f7263d779",
        "claim_id": "claim_28f5091e",
        "paragraph": "p_0010",
        "basis": (
            "Косвенное основание: в p_0010 та же фигура названа анафорой «его тело» "
            "(позиция 82). Слово «фигура» в абзаце не употреблено, поэтому подтверждение "
            "прямым упоминанием не является."
        ),
        "has_basis": True,
    },
    {
        "element_id": "wd_5d62d4977956",
        "claim_id": "claim_28f5091e",
        "paragraph": "p_0010",
        "basis": "Основание не установлено: в абзаце p_0010 слово «изваяние» не употреблено.",
        "has_basis": False,
    },
    {
        "element_id": "wd_d863f0da292b",
        "claim_id": "claim_28f5091e",
        "paragraph": "p_0010",
        "basis": "Основание не установлено: в абзаце p_0010 слово «каменное» не употреблено.",
        "has_basis": False,
    },
    {
        "element_id": "wd_71231962b97e",
        "claim_id": "claim_28f5091e",
        "paragraph": "p_0010",
        "basis": "Основание не установлено: в абзаце p_0010 слово «неподвижно» не употреблено.",
        "has_basis": False,
    },
    {
        "element_id": "wd_2dd5b1d3d232",
        "claim_id": "claim_28f5091e",
        "paragraph": "p_0010",
        "basis": "Основание не установлено: в абзаце p_0010 слово «Одинокая» не употреблено.",
        "has_basis": False,
    },
    {
        "element_id": "wd_ae2048bb33d5",
        "claim_id": "claim_28f5091e",
        "paragraph": "p_0010",
        "basis": "Основание не установлено: в абзаце p_0010 слово «безмятежна» не употреблено.",
        "has_basis": False,
    },
    {
        "element_id": "wd_24942ec64302",
        "claim_id": "claim_28f5091e",
        "paragraph": "p_0010",
        "basis": "Основание не установлено: в абзаце p_0010 слово «величественна» не употреблено.",
        "has_basis": False,
    },
    {
        "element_id": "wd_abfe754f1b0a",
        "claim_id": "claim_63c0b469",
        "paragraph": "p_0009",
        "basis": "Основание не установлено: в абзаце p_0009 слово «Пределы» не употреблено.",
        "has_basis": False,
    },
    {
        "element_id": "wd_e52f0bdaf4fb",
        "claim_id": "claim_63c0b469",
        "paragraph": "p_0009",
        "basis": "Основание не установлено: в абзаце p_0009 слово «Пространства» не употреблено.",
        "has_basis": False,
    },
    {
        "element_id": "wd_efcbd4e073cc",
        "claim_id": "claim_63c0b469",
        "paragraph": "p_0009",
        "basis": "Основание не установлено: в абзаце p_0009 слово «Времени» не употреблено.",
        "has_basis": False,
    },
    {
        "element_id": "wd_977a7bfffadf",
        "claim_id": "claim_63c0b469",
        "paragraph": "p_0009",
        "basis": "Основание не установлено: в абзаце p_0009 слово «Уединенном» не употреблено.",
        "has_basis": False,
    },
]


#: Группа D. Нерешённый случай — «Пределы». Не восстанавливается, не удаляется.
UNRESOLVED = [
    {
        "element_id": "wd_abfe754f1b0a",
        "claim_id": "claim_28f5091e",
        "paragraph": "p_0010",
        "anchor": "пределы",
        "reason": (
            "Решение владельца: «Пределы» не восстанавливается как самостоятельная сущность. "
            "Слово «пределы» в абзаце p_0010 употреблено, но общее слово в обороте не доказывает "
            "объекта мира. Элемент остаётся неподтверждённым и не удаляется."
        ),
    },
]


#: Группа E. Переименование и исправление типа — отдельно от исправления SOURCE.
RENAMES = [
    {
        "element_id": "wd_5d62d4977956",
        "new_name": book_phrase("p_0009", "словно ").capitalize(),
        "new_type": None,
        "reason": (
            "Написание берётся из книги: «словно каменное изваяние». Исходный текст книги "
            "не правится, правится только имя элемента."
        ),
    },
    {
        "element_id": "wd_e52f0bdaf4fb",
        "new_name": "Пространство",
        "new_type": "CONCEPT",
        "reason": (
            "Решение владельца: исправить тип PLACE → CONCEPT. Слово употреблено как часть "
            "оборота «за пределы пространства и времени», а не как название места. "
            "Исправление типа не смешивается с исправлением происхождения."
        ),
    },
]


#: Группа F. 15 непригодных элементов — только подготовка, удаление не разрешено.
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
    "wd_c08650b37e4c",  # Этом
    "wd_e5a1d39dd7ea",  # Земной
    "wd_afa4142b62c1",  # Суеты
    "wd_7ee11cd14a7a",  # Месте
]


#: Группа G. Подготовка переноса «Каменного» в «Каменное изваяние».
#: Объединение не выполняется: владелец разрешил только подготовку.
MERGE_PREPARED = [
    {
        "from_element": "wd_d863f0da292b",   # Каменное
        "from_claim": "claim_63c0b469",
        "to_element": "wd_5d62d4977956",     # → Каменное изваяние
        "anchor": "каменное",
        "paragraph": "p_0009",
        "reason": (
            "Решение владельца: не объединять автоматически; подготовить перенос истории "
            "с сохранением исходного ID и утверждений."
        ),
    },
]


# ── Вспомогательное ───────────────────────────────────────────────


#: Журнал изменений — точный реестр того, что меняет скрипт.
#: Живёт только в памяти: на диск пишется только содержимое элементов.
#: Заполняется через ``_set`` — поэтому в журнале нет «пустых» записей:
#: попадают только реально состоявшиеся изменения.
CHANGES: list[dict] = []


def reset_changes() -> None:
    """Очистить журнал изменений (перед новым прогоном)."""
    CHANGES.clear()


def _set(target, field: str, value, *, group: str, element_id: str,
         claim_id: Optional[str] = None) -> None:
    """Записать изменение поля с проверкой «а не изменилось ли что-то».

    Если новое значение совпадает со старым, изменение не вносится и в
    журнал не попадает. Это делает операции идемпотентными: повторный прогон
    по уже применённому состоянию не даёт ни одной записи.
    """
    old = getattr(target, field)
    if old == value:
        return
    setattr(target, field, value)
    CHANGES.append({
        "group": group,
        "element_id": element_id,
        "claim_id": claim_id,
        "claim_ref": f"{element_id}:{claim_id}" if claim_id else None,
        "field": field,
        "old": old,
        "new": value,
    })


def book_ref(paragraph_id: str, chapter_id: str = "ch_01") -> str:
    return f"book:chapter_{chapter_id}:{paragraph_id}"


def find_claim(element: WorldDevelopmentElement, claim_id: str) -> Optional[Claim]:
    """Утверждение по составному ключу (element_id, claim_id)."""
    for c in element.claims:
        if c.id == claim_id:
            return c
    return None


def find_meta_claim(element: WorldDevelopmentElement) -> Optional[Claim]:
    """Системное мета-утверждение элемента (INFERRED со ссылкой на сцену)."""
    for c in element.claims:
        if c.provenance == ProvenanceCategory.INFERRED and c.source_ref.startswith("scene:"):
            return c
    return None


def scene_ref(element: WorldDevelopmentElement) -> str:
    chapter = element.source_scene.chapter or "unknown"
    paragraph = element.source_scene.paragraph or "unknown"
    return f"scene:{chapter}:{paragraph}"


def anchor_position(text: str, anchor: str) -> Optional[tuple]:
    """Позиция якоря в тексте абзаца (с учётом регистра)."""
    idx = text.find(anchor)
    if idx < 0:
        return None
    return idx, idx + len(anchor)


def is_attribute_element(element: WorldDevelopmentElement) -> bool:
    """Элемент состоит только из характеристик (признаков), а не из объектов."""
    kinds = {c.kind for c in element.claims}
    return bool(kinds) and kinds <= {ClaimKind.ATTRIBUTE}


# ── Проверки до операций ──────────────────────────────────────────


def verify_preconditions(elements: dict, paragraphs: dict) -> list[str]:
    """Проверить, что каждая операция адресована существующим записям."""
    problems: list[str] = []

    def _check_source_claim(op: dict, group: str, anchor: str, paragraph: str) -> None:
        eid, cid = op["element_id"], op["claim_id"]
        el = elements.get(eid)
        if el is None:
            problems.append(f"{group}: элемент {eid} не найден")
            return
        claim = find_claim(el, cid)
        if claim is None:
            problems.append(f"{group}: утверждение ({eid}, {cid}) не найдено")
            return
        if claim.provenance != ProvenanceCategory.SOURCE:
            problems.append(
                f"{group}: ({eid}, {cid}) ожидался SOURCE, получено {claim.provenance.value}"
            )
        pos = anchor_position(paragraphs.get(paragraph, ""), anchor)
        if pos is None:
            problems.append(f"{group}: якорь «{anchor}» не найден в абзаце {paragraph}")

    for op in SOURCE_RESTORE_ENTITIES:
        _check_source_claim(op, "A", op["anchor"], op["paragraph"])
    for op in SOURCE_RESTORE_ATTRIBUTES:
        _check_source_claim(op, "B", op["anchor"], op["paragraph"])

    for op in WRONG_BINDINGS:
        eid, cid = op["element_id"], op["claim_id"]
        el = elements.get(eid)
        if el is None:
            problems.append(f"C: элемент {eid} не найден")
            continue
        claim = find_claim(el, cid)
        if claim is None:
            problems.append(f"C: утверждение ({eid}, {cid}) не найдено")
            continue
        # Допустимое состояние: SOURCE (запись ещё не исправлена) либо
        # INFERRED с меткой снятой привязки (исправление уже применено).
        # Третье состояние — отказ: значит, запись меняли не мы.
        already_applied = (
            claim.provenance == ProvenanceCategory.INFERRED
            and (claim.text or "").startswith("Связь с абзацем")
        )
        if claim.provenance != ProvenanceCategory.SOURCE and not already_applied:
            problems.append(
                f"C: ({eid}, {cid}) ожидался SOURCE или уже снятая привязка, "
                f"получено {claim.provenance.value}"
            )
        anchor = op["paragraph"] and paragraphs.get(op["paragraph"], "")
        if anchor and el.name.lower() in anchor.lower():
            problems.append(
                f"C: ({eid}, {cid}) слово «{el.name}» найдено в {op['paragraph']} — "
                "это не ошибочная привязка"
            )

    for op in UNRESOLVED:
        el = elements.get(op["element_id"])
        if el is None:
            problems.append(f"D: элемент {op['element_id']} не найден")
            continue
        if find_claim(el, op["claim_id"]) is None:
            problems.append(
                f"D: утверждение ({op['element_id']}, {op['claim_id']}) не найдено"
            )

    for op in RENAMES:
        if op["element_id"] not in elements:
            problems.append(f"E: элемент {op['element_id']} не найден")

    for op in MERGE_PREPARED:
        if op["from_element"] not in elements or op["to_element"] not in elements:
            problems.append(f"G: элементы переноса не найдены ({op['from_element']} → {op['to_element']})")

    for eid in UNUSABLE:
        if eid not in elements:
            problems.append(f"F: элемент {eid} не найден в рабочем контуре")

    if UNTOUCHED_ELEMENT not in elements:
        problems.append(f"«Пещера» ({UNTOUCHED_ELEMENT}) не найдена — контур изменён")

    return problems


# ── Операции ─────────────────────────────────────────────────────


def op_restore_entities(elements: dict, paragraphs: dict, report: list) -> set:
    """Группа A: восстановить точный якорь SOURCE для сущностей."""
    touched: set = set()
    for op in SOURCE_RESTORE_ENTITIES:
        el = elements.get(op["element_id"])
        if el is None:
            continue
        claim = find_claim(el, op["claim_id"])
        text = paragraphs[op["paragraph"]]
        pos = anchor_position(text, op["anchor"])
        eid, cid = op["element_id"], op["claim_id"]
        _set(claim, "kind", ClaimKind.ENTITY, group="A", element_id=eid, claim_id=cid)
        _set(claim, "evidence_span", op["anchor"], group="A", element_id=eid, claim_id=cid)
        if op.get("scope_confirms"):
            # Особая граница: тип элемента не даёт права представить
            # неопознанное упоминание как установленное лицо.
            scope = (
                f"{op['scope_confirms']} {op.get('scope_limits', '')} {UNIVERSAL_LIMIT}"
            )
        else:
            scope = build_scope(ElementType(op["type"]), op["anchor"])
        _set(claim, "evidence_scope", scope, group="A", element_id=eid, claim_id=cid)
        _set(claim, "evidence_basis", None, group="A", element_id=eid, claim_id=cid)
        _set(claim, "verification_status", VerificationStatus.SUPPORTED,
             group="A", element_id=eid, claim_id=cid)
        _set(claim, "confidence", 1.0, group="A", element_id=eid, claim_id=cid)
        _set(claim, "source_ref", book_ref(op["paragraph"]), group="A", element_id=eid, claim_id=cid)
        touched.add(el.id)
        report.append(
            f"A  ({eid}, {cid}): восстановлен якорь "
            f"«{op['anchor']}» [{pos[0]}:{pos[1]}] в {op['paragraph']}, "
            f"статус SUPPORTED. {op['note']}"
        )
    return touched


def op_restore_attributes(elements: dict, paragraphs: dict, report: list) -> set:
    """Группа B: восстановить якорь SOURCE для характеристик.

    Природа утверждений меняется на ATTRIBUTE, граница подтверждения —
    особая: слово подтверждает употребление признака, но не то, что
    признак — самостоятельный объект мира.
    """
    touched: set = set()
    for op in SOURCE_RESTORE_ATTRIBUTES:
        el = elements.get(op["element_id"])
        if el is None:
            continue
        claim = find_claim(el, op["claim_id"])
        text = paragraphs[op["paragraph"]]
        pos = anchor_position(text, op["anchor"])
        eid, cid = op["element_id"], op["claim_id"]

        for c in el.claims:
            _set(c, "kind", ClaimKind.ATTRIBUTE, group="B", element_id=eid, claim_id=c.id)

        _set(claim, "evidence_span", op["anchor"], group="B", element_id=eid, claim_id=cid)
        _set(claim, "evidence_scope", build_scope(
            ElementType.CONCEPT, op["anchor"], attribute=True
        ), group="B", element_id=eid, claim_id=cid)
        _set(claim, "evidence_basis", None, group="B", element_id=eid, claim_id=cid)
        _set(claim, "verification_status", VerificationStatus.SUPPORTED,
             group="B", element_id=eid, claim_id=cid)
        _set(claim, "confidence", 1.0, group="B", element_id=eid, claim_id=cid)
        _set(claim, "source_ref", book_ref(op["paragraph"]), group="B", element_id=eid, claim_id=cid)
        touched.add(el.id)
        report.append(
            f"B  ({eid}, {cid}): восстановлен якорь "
            f"«{op['anchor']}» [{pos[0]}:{pos[1]}] в {op['paragraph']}, природа "
            f"утверждения — ХАРАКТЕРИСТИКА, статус SUPPORTED. {op['note']} "
            "Решение о существовании элемента отложено владельцем."
        )
    return touched


def op_fix_wrong_bindings(elements: dict, paragraphs: dict, report: list) -> set:
    """Группа C: снять ошибочные привязки, сохранив утверждение неподтверждённым.

    Текст снятой привязки берётся из книги, а не из текущего поля
    утверждения: иначе повторный прогон подставил бы в комментарий уже
    изменённый текст и операция перестала бы быть идемпотентной.
    """
    touched: set = set()
    for op in WRONG_BINDINGS:
        el = elements.get(op["element_id"])
        if el is None:
            continue
        claim = find_claim(el, op["claim_id"])
        eid, cid = op["element_id"], op["claim_id"]
        kind = ClaimKind.ATTRIBUTE if is_attribute_element(el) else ClaimKind.ENTITY
        removed_text = paragraphs.get(op["paragraph"], "")

        _set(claim, "provenance", ProvenanceCategory.INFERRED, group="C", element_id=eid, claim_id=cid)
        _set(claim, "kind", kind, group="C", element_id=eid, claim_id=cid)
        _set(claim, "source_ref", scene_ref(el), group="C", element_id=eid, claim_id=cid)
        _set(claim, "evidence_span", None, group="C", element_id=eid, claim_id=cid)
        _set(claim, "text", (
            f"Связь с абзацем {op['paragraph']} снята: слово «{el.name}» "
            "в этом абзаце не употреблено."
        ), group="C", element_id=eid, claim_id=cid)
        _set(claim, "notes", (
            "Снятая ошибочная привязка. Исходный текст абзаца сохранён здесь:\n"
            f"{removed_text}"
        ), group="C", element_id=eid, claim_id=cid)
        _set(claim, "evidence_scope", (
            f"Не подтверждает: в абзаце {op['paragraph']} слово «{el.name}» "
            "не употреблено. Ошибочная связь снята, утверждение сохранено "
            "как неподтверждённое."
        ) + (f" {SCOPE_LIMITS_ATTRIBUTE}" if kind == ClaimKind.ATTRIBUTE else "")
          + f" {UNIVERSAL_LIMIT}", group="C", element_id=eid, claim_id=cid)
        _set(claim, "evidence_basis", op["basis"], group="C", element_id=eid, claim_id=cid)
        _set(claim, "verification_status", (
            VerificationStatus.PARTIAL if op["has_basis"] else VerificationStatus.UNVERIFIED
        ), group="C", element_id=eid, claim_id=cid)
        _set(claim, "confidence", 0.5 if op["has_basis"] else 0.3,
             group="C", element_id=eid, claim_id=cid)
        touched.add(el.id)
        report.append(
            f"C  ({eid}, {cid}): ошибочная привязка к "
            f"{op['paragraph']} снята, утверждение сохранено как "
            f"{'PARTIAL (основание указано)' if op['has_basis'] else 'UNVERIFIED (основания нет)'}. "
            f"{op['basis']}"
        )
    return touched


def op_mark_unresolved(elements: dict, paragraphs: dict, report: list) -> set:
    """Группа D: «Пределы» остаётся неподтверждённым и не удаляется.

    Слово в абзаце есть, поэтому якорь фиксируется — иначе утверждение
    осталось бы SOURCE без проверяемого следа. Но элемент не восстанавливается
    как самостоятельная сущность: статус UNVERIFIED, граница подтверждения
    прямо фиксирует решение владельца.
    """
    touched: set = set()
    for op in UNRESOLVED:
        el = elements.get(op["element_id"])
        if el is None:
            continue
        claim = find_claim(el, op["claim_id"])
        eid, cid = op["element_id"], op["claim_id"]
        text = paragraphs.get(op["paragraph"], "")
        pos = anchor_position(text, op["anchor"])
        _set(claim, "evidence_span", op["anchor"], group="D", element_id=eid, claim_id=cid)
        _set(claim, "evidence_scope", (
            f"Подтверждает: в абзаце {op['paragraph']} употреблено «{op['anchor']}» — "
            "употребление этого слова. "
            f"Не подтверждает: что «{el.name}» — самостоятельная сущность мира. "
            + op["reason"]
        ) + f" {UNIVERSAL_LIMIT}", group="D", element_id=eid, claim_id=cid)
        _set(claim, "evidence_basis", (
            "Основание для вывода не установлено: по решению владельца элемент "
            "не восстанавливается как сущность."
        ), group="D", element_id=eid, claim_id=cid)
        _set(claim, "verification_status", VerificationStatus.UNVERIFIED,
             group="D", element_id=eid, claim_id=cid)
        _set(claim, "confidence", 0.3, group="D", element_id=eid, claim_id=cid)
        touched.add(el.id)
        report.append(
            f"D  ({eid}, {cid}): оставлен неподтверждённым "
            f"(UNVERIFIED), якорь «{op['anchor']}» [{pos[0]}:{pos[1]}] зафиксирован, "
            f"элемент не удалён. {op['reason']}"
        )
    return touched


def op_set_meta_basis(elements: dict, report: list) -> set:
    """Основание вывода для системных мета-утверждений в зоне операций.

    Зона операций — 12 элементов, по которым владелец разрешил исправление
    достоверности. Остальные элементы (в том числе «Пещера» и 15
    непригодных) не трогаются: они перечислены в замечаниях вне зоны.
    """
    touched: set = set()
    for eid in sorted(REPAIR_SCOPE):
        el = elements.get(eid)
        if el is None:
            continue
        meta = find_meta_claim(el)
        if meta is None:
            continue
        anchor = None
        paragraph = None
        for c in el.claims:
            if c.provenance == ProvenanceCategory.SOURCE and c.evidence_span:
                anchor = c.evidence_span
                paragraph = c.source_ref.rsplit(":", 1)[-1]
                break
        if anchor:
            _set(meta, "evidence_span", anchor, group="H", element_id=eid, claim_id=meta.id)
            basis = (
                f"Основание вывода: опорный фрагмент «{anchor}» дословно встречается "
                f"в абзаце книги {paragraph} — подтверждается само упоминание элемента, "
                "а не его свойства."
            )
            if meta.kind == ClaimKind.ATTRIBUTE:
                basis += " Признак — характеристика, а не самостоятельный объект мира."
            _set(meta, "evidence_basis", basis, group="H", element_id=eid, claim_id=meta.id)
            _set(meta, "verification_status", VerificationStatus.PARTIAL,
                 group="H", element_id=eid, claim_id=meta.id)
        else:
            _set(meta, "evidence_basis", (
                "Основание вывода не установлено: в абзацах p_0009 и p_0010 слово "
                f"«{el.name}» не употреблено. Ссылка на сцену сама по себе основанием "
                "не является."
            ), group="H", element_id=eid, claim_id=meta.id)
            _set(meta, "verification_status", VerificationStatus.UNVERIFIED,
                 group="H", element_id=eid, claim_id=meta.id)
        # Граница подтверждения системного утверждения: у характеристики она
        # особая — признак не становится самостоятельным объектом мира.
        chapter = el.source_scene.chapter or "unknown"
        paragraph_id = el.source_scene.paragraph or "unknown"
        meta_scope = (
            f"Подтверждает: само наличие упоминания «{anchor or el.name}» в сцене "
            f"{chapter}/{paragraph_id}. Это вывод системы, а не цитата книги."
        )
        if el.nature() == ClaimKind.ATTRIBUTE:
            meta_scope += f" {SCOPE_LIMITS_ATTRIBUTE}"
        meta_scope += f" {UNIVERSAL_LIMIT}"
        _set(meta, "evidence_scope", meta_scope, group="H", element_id=eid, claim_id=meta.id)
        touched.add(eid)
        report.append(
            f"H  ({eid}, {meta.id}): основание вывода указано явно, статус "
            f"{meta.verification_status.value}."
        )
    return touched


def op_rename(elements: dict, report: list) -> set:
    """Группа E: переименование и исправление типа — отдельно от SOURCE."""
    touched: set = set()
    for op in RENAMES:
        el = elements.get(op["element_id"])
        if el is None:
            continue
        eid = op["element_id"]
        old_name = el.name
        _set(el, "name", op["new_name"], group="E", element_id=eid)
        if op["new_type"]:
            _set(el, "type", ElementType(op["new_type"]), group="E", element_id=eid)
        touched.add(eid)
        report.append(
            f"E  ({eid}): «{old_name}» → «{el.name}»"
            + (f", тип → {el.type.value}" if op["new_type"] else "")
            + f". {op['reason']}"
        )
    return touched


def op_prepare_removal(elements: dict, report: list) -> set:
    """Группа F: подготовить удаление 15 непригодных элементов.

    Само удаление НЕ выполняется: владелец его не разрешил.
    """
    touched: set = set()
    for eid in UNUSABLE:
        el = elements.get(eid)
        if el is None:
            continue
        snapshot_copy = SNAPSHOT_PATH / "records" / f"{eid}.json"
        report.append(
            f"F  ({eid}): «{el.name}» — подготовка к удалению (НЕ ВЫПОЛНЯЕТСЯ). "
            f"связи: 0, решений владельца: {len(el.decisions)}, "
            f"копия в снимке: {'есть' if snapshot_copy.exists() else 'НЕТ'} "
            f"({snapshot_copy})"
        )
    return touched


def op_prepare_merge(elements: dict, paragraphs: dict, report: list) -> set:
    """Группа G: подготовить перенос «Каменного» в «Каменное изваяние».

    Объединение НЕ выполняется: владелец разрешил только подготовку.
    """
    touched: set = set()
    for op in MERGE_PREPARED:
        src = elements.get(op["from_element"])
        dst = elements.get(op["to_element"])
        if src is None or dst is None:
            # Запись вне активного контура: объединение уже выполнено
            # (см. scripts/wd_contour_cleanup.py).
            continue
        pos = anchor_position(paragraphs.get(op["paragraph"], ""), op["anchor"])
        report.append(
            f"G  ({op['from_element']}, {op['from_claim']}) → "
            f"({op['to_element']}, {op['from_claim']}): подготовка переноса истории "
            f"«{src.name}» в «{dst.name}» (НЕ ВЫПОЛНЯЕТСЯ). Якорь «{op['anchor']}» "
            f"[{pos[0]}:{pos[1]}] в {op['paragraph']}; идентификатор утверждения "
            "сохраняется. " + op["reason"]
        )
    return touched


# ── Проверки после операций ───────────────────────────────────────


def verify_invariants(elements: dict, paragraphs: dict, touched: set) -> tuple:
    """Инварианты после операций: в зоне операций и вне её."""
    problems: list[str] = []
    outside: list[str] = []

    for eid, el in elements.items():
        ids = [c.id for c in el.claims]
        if len(ids) != len(set(ids)):
            target = problems if eid in touched else outside
            target.append(f"{eid}: внутри элемента повторяются идентификаторы утверждений")
        for c in el.claims:
            if c.provenance == ProvenanceCategory.INFERRED and not c.evidence_basis:
                target = problems if eid in touched else outside
                target.append(f"({eid}, {c.id}): у INFERRED нет явного основания вывода")
            if (
                c.provenance == ProvenanceCategory.SOURCE
                and c.source_ref.startswith("book:")
                and c.evidence_span
            ):
                pid = c.source_ref.rsplit(":", 1)[-1]
                text = paragraphs.get(pid, "")
                if c.evidence_span.lower() not in text.lower():
                    target = problems if eid in touched else outside
                    target.append(
                        f"({eid}, {c.id}): SOURCE ссылается на абзац {pid}, "
                        f"где нет слова «{c.evidence_span}»"
                    )

    cave = elements.get(UNTOUCHED_ELEMENT)
    if cave is not None:
        # «Пещера» не принимается автоматически: состояние записи остаётся
        # черновиком. Технические решения по ней (например, основание вывода)
        # допустимы и отражены в истории решений.
        if cave.status == "accepted":
            problems.append("«Пещера» принята без решения владельца")

    return problems, outside


# ── Запись ────────────────────────────────────────────────────────


def _atomic_write(path: Path, text: str) -> None:
    """Записать файл атомарно: временный файл рядом, затем замена.

    Хранилище пишет обычным ``write_text`` — при аварии процесса файл может
    остаться обрезанным. Здесь запись идёт через временный файл в том же
    каталоге и ``os.replace``, поэтому читатель никогда не увидит
    полузаписанный JSON.
    """
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def apply_to_store(elements: dict, touched: set, data_dir: Optional[Path] = None) -> list[str]:
    """Записать изменённые элементы в хранилище.

    Порядок работы:
      1. **Предварительная проверка** — все новые payload собираются и
         перечитываются моделью до единой записи на диск. Ошибка в логике
         не может оставить контур наполовину изменённым.
      2. **Резервная копия** — текущие байты всех затрагиваемых файлов
         сохраняются в памяти.
      3. **Запись** — каждый файл пишется атомарно (временный файл + замена).
      4. **Откат** — при любом исключении файлы возвращаются из резервной
         копии, контур остаётся в исходном состоянии.

    Остаточный риск: жёсткое завершение процесса (питание, kill -9) между
    двумя записями может оставить часть элементов применёнными. Откат
    покрывает исключения Python, но не убийство процесса. Минимальная
    защита от этого — повторный запуск: операции идемпотентны, повторный
    прогон применяет только то, что ещё не применено.
    """
    store = WorldDevelopmentStore(data_dir=data_dir)

    # 1. Предварительная проверка: собрать и перечитать все payload.
    payloads: dict[str, dict] = {}
    for eid in sorted(touched):
        el = elements[eid]
        record = store.get(eid)
        if record is None:
            raise RuntimeError(f"Запись {eid} не найдена в хранилище")
        # Сначала — payload без нового решения: так видно, что именно
        # изменили операции.
        planned = el.model_dump(mode="json")
        WorldDevelopmentElement(**planned)  # перечитывание: ошибка — до записи
        if record.payload == planned:
            # Уже применено: содержимое совпадает — запись не нужна.
            # Иначе повторный запуск добавил бы лишнее решение и сдвинул
            # версию, то есть изменил бы историю элемента без причины.
            continue
        el.record_decision(
            "modify",
            by="author",
            note="Исправление достоверности доказательств по решению владельца (этап E, 2026-11-12).",
        )
        payload = el.model_dump(mode="json")
        WorldDevelopmentElement(**payload)  # перечитывание: ошибка — до записи
        payloads[eid] = payload

    if not payloads:
        return []

    # 2. Резервная копия текущих файлов.
    backups: dict[str, bytes] = {}
    for eid in payloads:
        path = store.record_path(eid)
        if path.exists():
            backups[eid] = path.read_bytes()

    # 3. Запись.
    written: list[str] = []
    try:
        for eid in sorted(payloads):
            record = store.get(eid)
            if record is None:
                raise RuntimeError(f"Запись {eid} не найдена в хранилище")
            record.payload = payloads[eid]
            _atomic_write(
                store.record_path(eid),
                json.dumps(record.model_dump(mode="json"), ensure_ascii=False, indent=2),
            )
            written.append(eid)
    except Exception:
        # 4. Откат: возвращаем исходные байты.
        for eid, data in backups.items():
            store.record_path(eid).write_bytes(data)
        raise

    return written


# ── Главный сценарий ──────────────────────────────────────────────


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="применить операции (по умолчанию — только план, ничего не пишется)",
    )
    parser.add_argument(
        "--group",
        default="ABCDEFGH",
        help="группы операций, которые нужно разобрать (по умолчанию все)",
    )
    parser.add_argument("--json", action="store_true", help="вывести план в JSON")
    parser.add_argument(
        "--data-dir",
        default=None,
        help="каталог хранилища (по умолчанию core/OS_DATA). Нужен для проверки на копии.",
    )
    args = parser.parse_args(argv)

    groups = set(args.group.upper())
    paragraphs = load_paragraphs()
    data_dir = Path(args.data_dir) if args.data_dir else None
    store = WorldDevelopmentStore(data_dir=data_dir)
    elements = {el.id: el for el in store.list_elements()}

    problems = verify_preconditions(elements, paragraphs)
    if problems:
        print("ПРЕДУСЛОВИЯ НЕ ВЫПОЛНЕНЫ — операции не запускаются:", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        return 2

    report: list[str] = []
    touched: set = set()
    reset_changes()

    # Ремонт применяется только к активному контуру: выведенные и
    # заменённые записи хранятся как история и не переписываются.
    active = {
        eid: el for eid, el in elements.items()
        if store.record_status(eid) in ("proposed", "accepted")
    }
    archived = sorted(set(elements) - set(active))
    if archived:
        report.append(
            "Записи вне активного контура не переписываются: "
            + ", ".join(archived)
        )
    elements = active

    if "A" in groups:
        touched |= op_restore_entities(elements, paragraphs, report)
    if "B" in groups:
        touched |= op_restore_attributes(elements, paragraphs, report)
    if "E" in groups:
        # Переименование и тип — до снятия привязок: иначе текст сообщения
        # группы C зависел бы от старого имени элемента, и повторный прогон
        # давал бы другой результат (операция перестала бы быть идемпотентной).
        touched |= op_rename(elements, report)
    if "C" in groups:
        touched |= op_fix_wrong_bindings(elements, paragraphs, report)
    if "D" in groups:
        touched |= op_mark_unresolved(elements, paragraphs, report)
    if "F" in groups:
        op_prepare_removal(elements, report)
    if "G" in groups:
        op_prepare_merge(elements, paragraphs, report)
    if "H" in groups:
        touched |= op_set_meta_basis(elements, report)


    invariant_problems, outside = verify_invariants(elements, paragraphs, touched)

    if args.json:
        print(
            json.dumps(
                {
                    "operations": report,
                    "invariants_ok": not invariant_problems,
                    "invariant_problems": invariant_problems,
                    "outside_scope": outside,
                    "touched_elements": sorted(touched),
                    "applied": False,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0 if not invariant_problems else 1

    print("=" * 78)
    print("ПЛАН ИСПРАВЛЕНИЙ WORLD DEVELOPMENT (подготовлен, не применён)")
    print("=" * 78)
    print(f"  Элементов в контуре: {len(elements)}")
    print(f"  Операций в этом запуске: {len(report)}")
    print(f"  Затронутых элементов: {len(touched)}")
    print(f"  Изменений полей по журналу: {len(CHANGES)}")
    print()
    for line in report:
        print(f"  {line}")
    print()
    if invariant_problems:
        print("ИНВАРИАНТЫ НАРУШЕНЫ (в зоне операций):")
        for p in invariant_problems:
            print(f"  - {p}")
        return 1
    print("Инварианты в зоне операций: выполнены.")
    if outside:
        print(f"Замечания вне зоны операций (не изменяются этим запуском): {len(outside)}")
        for p in outside[:5]:
            print(f"  - {p}")
        if len(outside) > 5:
            print(f"  … ещё {len(outside) - 5}")
    print()
    if not args.apply:
        print("РЕЖИМ ПРОСМОТРА: ничего не записано.")
        print("Для записи нужен явный OWNER-GO и ключ --apply.")
        return 0

    print("ПРИМЕНЕНИЕ. Записываются изменения в core/OS_DATA/world_development/.")
    written = apply_to_store(elements, touched, data_dir=data_dir)
    print(f"  Записано элементов: {len(written)}")
    print("  Группы F (удаление 15 элементов) и G (объединение) НЕ выполняются — "
          "владелец разрешил только подготовку.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
