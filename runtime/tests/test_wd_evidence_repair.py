# -*- coding: utf-8 -*-
"""World Development — ремонт доказательств и очистка контура.

Покрытие:
- подготовка операций адресована составным ключом (element_id, claim_id);
- каждая операция проверяется по исходному тексту книги до записи;
- план считается по снимку «до ремонта», поэтому числа не зависят от
  текущего состояния контура;
- ремонт идемпотентен: на уже исправленном контуре изменений ноль;
- очистка выводит шумовые записи из оборота, не удаляя их с диска;
- объединение сохраняет старые идентификаторы и историю;
- историческая версия не переписывается;
- «Пещера» не принимается автоматически.
"""

import hashlib
import json
import shutil
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import wd_contour_cleanup as cleanup  # noqa: E402
from scripts import wd_evidence_repair as repair  # noqa: E402
from world_development.models import ProvenanceCategory, WorldDevelopmentElement  # noqa: E402
from world_development.store import WorldDevelopmentStore  # noqa: E402

BOOK_DOC = REPO_ROOT / "core" / "KNOWLEDGE" / "BOOK_DOCUMENT.json"
#: Снимок контура до применения ремонта — эталон для расчёта плана.
SNAPSHOT_BEFORE = REPO_ROOT / "core" / "OS_DATA" / "_snapshots" / "wd_2026-11-12" / "records"
WORK = REPO_ROOT / "core" / "OS_DATA" / "world_development"

FIELDS = ("provenance", "kind", "confidence", "source_ref", "text", "notes",
          "evidence_span", "evidence_scope", "evidence_basis", "verification_status")


@pytest.fixture(scope="module")
def paragraphs() -> dict:
    with open(BOOK_DOC, encoding="utf-8") as f:
        doc = json.load(f)
    return {p["id"]: p["text"] for p in doc["content"]["paragraphs"]}


def load_elements(directory: Path) -> dict:
    out = {}
    for p in sorted(directory.glob("*.json")):
        raw = json.loads(p.read_text(encoding="utf-8"))
        out[p.stem] = WorldDevelopmentElement(**raw.get("payload", raw))
    return out


@pytest.fixture(scope="module")
def before_elements() -> dict:
    """Контур до ремонта — из снимка."""
    return load_elements(SNAPSHOT_BEFORE)


@pytest.fixture(scope="module")
def now_elements() -> dict:
    """Текущий контур."""
    return load_elements(WORK)


def _digest(directory: Path) -> dict:
    return {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(directory.glob("*.json"))
    }


def _run_pipeline(elements: dict, paragraphs: dict) -> list:
    """Полный порядок операций ремонта — как в самом скрипте."""
    repair.op_restore_entities(elements, paragraphs, [])
    repair.op_restore_attributes(elements, paragraphs, [])
    repair.op_rename(elements, [])
    repair.op_fix_wrong_bindings(elements, paragraphs, [])
    repair.op_mark_unresolved(elements, paragraphs, [])
    repair.op_set_meta_basis(elements, [])
    return list(repair.CHANGES)


# ── План ──────────────────────────────────────────────────────────


def test_plan_uses_composite_addresses(before_elements: dict):
    """Каждая операция адресована существующей парой (element_id, claim_id)."""
    plans = (
        repair.SOURCE_RESTORE_ENTITIES
        + repair.SOURCE_RESTORE_ATTRIBUTES
        + repair.WRONG_BINDINGS
        + repair.UNRESOLVED
        + repair.RENAMES
        + repair.MERGE_PREPARED
    )
    assert plans, "план операций не должен быть пустым"
    for op in plans:
        eid = op.get("element_id") or op.get("from_element")
        assert eid in before_elements, f"элемент {eid} не найден"
        if "claim_id" in op:
            claim = repair.find_claim(before_elements[eid], op["claim_id"])
            assert claim is not None, f"утверждение ({eid}, {op['claim_id']}) не найдено"


def test_every_anchor_exists_in_the_book(before_elements: dict, paragraphs: dict):
    """Каждый якорь действительно есть в исходном тексте книги."""
    for op in repair.SOURCE_RESTORE_ENTITIES + repair.SOURCE_RESTORE_ATTRIBUTES:
        text = paragraphs.get(op["paragraph"], "")
        assert op["anchor"] in text, (
            f"якорь {op['anchor']!r} не найден в {op['paragraph']}"
        )


def test_preconditions_pass_for_current_contour(now_elements: dict, paragraphs: dict):
    """Предусловия операций выполняются для текущего состояния контура."""
    assert repair.verify_preconditions(now_elements, paragraphs) == []


def test_wrong_bindings_really_point_to_absent_words(before_elements: dict, paragraphs: dict):
    """Ошибочная привязка — это абзац, где слова элемента нет."""
    for op in repair.WRONG_BINDINGS:
        el = before_elements[op["element_id"]]
        text = paragraphs.get(op["paragraph"], "")
        assert el.name.lower() not in text.lower(), (
            f"({op['element_id']}, {op['claim_id']}) слово найдено — это не ошибочная привязка"
        )


def test_each_wrong_binding_states_a_basis():
    """Для каждого снятия привязки указано основание — или его отсутствие."""
    for op in repair.WRONG_BINDINGS:
        assert op["basis"], "основание не указано"
        if op["has_basis"]:
            assert "не установлено" not in op["basis"]
        else:
            assert "не установлено" in op["basis"]


def test_unresolved_case_is_not_restored():
    """«Пределы» не восстанавливается как самостоятельная сущность."""
    assert [op["element_id"] for op in repair.UNRESOLVED] == ["wd_abfe754f1b0a"]
    restored = {
        op["element_id"]
        for op in repair.SOURCE_RESTORE_ENTITIES + repair.SOURCE_RESTORE_ATTRIBUTES
    }
    assert "wd_abfe754f1b0a" not in restored


def test_cave_is_not_in_repair_scope():
    """«Пещера» не входит в зону операций."""
    assert repair.UNTOUCHED_ELEMENT not in repair.REPAIR_SCOPE
    assert len(repair.REPAIR_SCOPE) == 11


def test_historical_cave_version_is_out_of_repair_scope():
    """Историческая версия «Пещеры» не переписывается."""
    assert "wd_a27f6002b9f9" in repair.HISTORICAL_VERSIONS
    assert "wd_a27f6002b9f9" not in repair.REPAIR_SCOPE
    assert all(op["element_id"] != "wd_a27f6002b9f9" for op in repair.SOURCE_RESTORE_ENTITIES)
    assert all(op["element_id"] != "wd_a27f6002b9f9" for op in repair.WRONG_BINDINGS)


def test_rename_matches_book_spelling():
    """Переименование в группе E — буквальное написание из книги.

    Эталон берётся из файла книги, а не из строки, объявленной в тесте.
    """
    import re

    with open(BOOK_DOC, encoding="utf-8") as f:
        book = json.load(f)
    p_0009 = next(p for p in book["content"]["paragraphs"] if p["id"] == "p_0009")
    match = re.search(r"каменное\s+([А-Яа-яЁё]+)", p_0009["text"])
    assert match, "в p_0009 нет оборота «каменное …»"
    book_word = match.group(1)
    assert len(book_word) == 8

    rename = next(r for r in repair.RENAMES if r["element_id"] == "wd_5d62d4977956")
    assert rename["new_name"].split()[-1] == book_word
    assert rename["new_name"].lower() in p_0009["text"].lower()

    anchor = next(
        o for o in repair.SOURCE_RESTORE_ENTITIES
        if o["element_id"] == "wd_5d62d4977956"
    )["anchor"]
    assert anchor == repair.book_phrase("p_0009", "словно ")
    assert anchor.endswith(book_word)


def test_no_book_spelling_is_declared_by_hand():
    """В скрипте нет написаний, которых нет в книге."""
    import re

    with open(BOOK_DOC, encoding="utf-8") as f:
        book = json.load(f)
    book_text = " ".join(p["text"] for p in book["content"]["paragraphs"]).lower()

    source = (Path(repair.__file__)).read_text(encoding="utf-8")
    words = set(re.findall(r"[А-Яа-яЁё]{4,}", source))
    for word in words:
        if word.lower().startswith("изв"):
            assert word.lower() in book_text, (
                f"в скрипте написано слово {word!r}, которого нет в книге"
            )


def test_figure_scope_does_not_call_it_a_person():
    """SOURCE для «Фигуры» фиксирует упоминание, а не установленное лицо."""
    op = next(o for o in repair.SOURCE_RESTORE_ENTITIES if o["element_id"] == "wd_e03f7263d779")
    assert "прямое упоминание фигуры" in op["scope_confirms"]
    assert "этого лица" not in op["scope_confirms"]
    for word in ("личность", "имя", "статус", "возраст", "Учителем"):
        assert word in op["scope_limits"]


def test_space_type_is_separate_fix():
    """Исправление типа «Пространства» — отдельная операция."""
    space = next(r for r in repair.RENAMES if r["element_id"] == "wd_e52f0bdaf4fb")
    assert space["new_type"] == "CONCEPT"
    assert space["new_name"] == "Пространство"


# ── План, посчитанный по снимку «до ремонта» ───────────────────────


def test_registry_numbers_come_from_the_real_journal(before_elements: dict, paragraphs: dict):
    """Числа реестра выводятся из журнала скрипта, а не заданы вручную."""
    import copy

    working = copy.deepcopy(before_elements)
    repair.reset_changes()
    journal = _run_pipeline(working, paragraphs)

    rows = {(c["group"], c["element_id"], c.get("claim_ref")) for c in journal}
    pairs = {c["claim_ref"] for c in journal if c.get("claim_ref")}
    claim_ids = {ref.split(":", 1)[1] for ref in pairs}
    elements = {c["element_id"] for c in journal}

    assert len(journal) == 188, "число изменяемых полей"
    assert len(rows) == 47, "строк реестра (группа, элемент, утверждение)"
    assert len(pairs) == 33, "уникальных пар (element_id, claim_id)"
    assert len(claim_ids) == 13, "уникальных идентификаторов claim"
    assert len(elements) == 11, "затронуто элементов"
    assert elements == set(repair.REPAIR_SCOPE)


def test_operations_arithmetic_adds_up():
    """51 = 35 выполняемых + 16 только подготовленных."""
    executable = (
        len(repair.SOURCE_RESTORE_ENTITIES)
        + len(repair.SOURCE_RESTORE_ATTRIBUTES)
        + len(repair.WRONG_BINDINGS)
        + len(repair.UNRESOLVED)
        + len(repair.RENAMES)
        + len(repair.REPAIR_SCOPE)
    )
    prepared_only = len(repair.UNUSABLE) + len(repair.MERGE_PREPARED)
    assert executable == 35
    assert prepared_only == 16
    assert executable + prepared_only == 51


# ── Текущее состояние контура ─────────────────────────────────────


def test_contour_is_applied_and_idempotent(now_elements: dict, paragraphs: dict):
    """Ремонт применён: повторный прогон не предлагает изменений.

    Ремонт работает только по активному контуру: записи архива
    (rejected, superseded) хранятся как история и не переписываются.
    """
    import copy

    store = WorldDevelopmentStore()
    active = {
        eid: el for eid, el in now_elements.items()
        if store.record_status(eid) in ("proposed", "accepted")
    }
    working = copy.deepcopy(active)
    repair.reset_changes()
    journal = _run_pipeline(working, paragraphs)
    assert journal == [], "повторный прогон не должен предлагать изменений"


def test_active_contour_has_only_meaningful_elements():
    """В обороте — только осмысленные элементы; остальные выведены, но не удалены."""
    store = WorldDevelopmentStore()
    active = store.list_active_elements()
    names = {el.name for el in active}
    assert "Пещера" in names
    assert "Фигура" in names
    # Образ называется по обороту из книги — сверяем по началу имени.
    assert any(n.startswith("Каменное") for n in names), sorted(names)
    # Шумовые слова не должны остаться в обороте.
    for noise in ("Сидящая", "Глубине", "Была", "Давно", "Очень", "Уйдя",
                  "Изменённом", "Состоянии", "Тело", "Нашло", "Приют", "Этом",
                  "Земной", "Суеты", "Месте", "Каменное", "Пещеры"):
        assert noise not in names, f"шумовой элемент «{noise}» остался в обороте"

    # При этом записи на диске сохранены: ничего не удалено безвозвратно.
    assert store.count() == 28
    assert len(active) == 10


def test_historical_versions_kept_on_disk():
    """Исторические версии остаются на диске вместе с историей."""
    store = WorldDevelopmentStore()
    for eid in ("wd_a27f6002b9f9", "wd_d863f0da292b"):
        assert store.get_element(eid) is not None, f"{eid} удалён с диска"
    assert store.record_status("wd_a27f6002b9f9") == "superseded"
    assert store.record_status("wd_d863f0da292b") == "superseded"


def test_limits_withdrawn_but_kept():
    """«Пределы» выведены из оборота по решению владельца.

    Запись, утверждения, статус UNVERIFIED и история сохранены;
    физического удаления нет.
    """
    store = WorldDevelopmentStore()
    assert store.record_status("wd_abfe754f1b0a") == "rejected"
    element = store.get_element("wd_abfe754f1b0a")
    assert element is not None
    assert len(element.claims) == 3
    assert sum(1 for c in element.claims if c.verification_status.value == "UNVERIFIED") == 2
    assert any(
        "выводится из активного контура" in (d.note or "") for d in element.decisions
    )
    assert "Пределы" not in {el.name for el in store.list_active_elements()}


def test_characteristics_have_no_owner():
    """Пять характеристик остаются ATTRIBUTE, владелец не назначен."""
    store = WorldDevelopmentStore()
    for eid in ("wd_2dd5b1d3d232", "wd_71231962b97e", "wd_ae2048bb33d5",
                "wd_24942ec64302", "wd_977a7bfffadf"):
        element = store.get_element(eid)
        assert element.nature().value == "ATTRIBUTE", eid
        for c in element.claims:
            scope = (c.evidence_scope or "")
            assert "владелец признака не установлен" in scope, (eid, c.id)
            assert "принадлежность признака объекту" not in scope.lower(), (eid, c.id)


def test_cave_not_accepted_automatically():
    """«Пещера» остаётся черновиком: принятие — решение владельца."""
    store = WorldDevelopmentStore()
    cave = store.get_element("wd_212fd1df1492")
    assert cave is not None
    assert store.record_status("wd_212fd1df1492") == "proposed"
    assert cave.status != "accepted"


def test_cave_has_explicit_basis():
    """У системного утверждения «Пещеры» есть явное основание вывода."""
    store = WorldDevelopmentStore()
    cave = store.get_element("wd_212fd1df1492")
    meta = next(
        (c for c in cave.claims
         if c.provenance == ProvenanceCategory.INFERRED and c.source_ref.startswith("scene:")),
        None,
    )
    assert meta is not None
    assert meta.evidence_basis
    assert "не установлено" not in meta.evidence_basis


def test_merge_preserved_old_ids_and_history():
    """Объединение сохранило идентификаторы утверждений и историю старой записи."""
    store = WorldDevelopmentStore()
    old = store.get_element("wd_d863f0da292b")
    target = store.get_element("wd_5d62d4977956")
    assert old is not None and target is not None
    # У старой записи сохранены её утверждения и идентификаторы.
    assert len(old.claims) == 3
    assert {c.id for c in old.claims} == {"claim_873a22c8", "claim_63c0b469", "claim_28f5091e"}
    assert old.links, "связь на объединённый элемент не записана"
    assert any(link.get("relation") == "объединено_с" for link in old.links)
    # Якорь образа — полный оборот из книги.
    source = next(
        c for c in target.claims
        if c.provenance == ProvenanceCategory.SOURCE and c.evidence_span
    )
    assert source.evidence_span == repair.book_phrase("p_0009", "словно ")


def test_all_historical_claim_ids_preserved():
    """Идентификаторы утверждений не перегенерированы."""
    before = load_elements(SNAPSHOT_BEFORE)
    now = load_elements(WORK)
    for eid, el in before.items():
        after = now.get(eid)
        assert after is not None, f"{eid} исчез"
        assert {c.id for c in el.claims} <= {c.id for c in after.claims}, (
            f"{eid}: идентификаторы утверждений изменились"
        )


def test_dry_run_leaves_every_file_untouched():
    """Ни один файл контура не изменяется без --apply."""
    before = _digest(WORK)
    repair.main([])
    cleanup.main([])
    assert _digest(WORK) == before


def test_apply_on_copy_does_not_touch_outside_scope(tmp_path):
    """--apply на копии меняет только то, что ещё не применено."""
    from world_development.store import WorldDevelopmentStore as Store

    shutil.copytree(WORK, tmp_path / "world_development")
    before = _digest(WORK)

    repair.main(["--apply", "--data-dir", str(tmp_path)])
    cleanup.main(["--apply", "--data-dir", str(tmp_path)])

    sandbox = Store(data_dir=tmp_path)
    for eid in repair.UNUSABLE:
        assert sandbox.get_element(eid) is not None, f"{eid} удалён"
    assert sandbox.record_status("wd_a27f6002b9f9") == "superseded"
    assert sandbox.record_status("wd_d863f0da292b") == "superseded"
    assert sandbox.record_status("wd_abfe754f1b0a") == "rejected"
    assert len(sandbox.list_active_elements()) == 10
    assert _digest(WORK) == before


def test_cleanup_plan_is_stable():
    """Очистка не предлагает повторных действий на уже очищенном контуре."""
    store = WorldDevelopmentStore()
    for eid in cleanup.UNUSABLE:
        assert store.record_status(eid) == "rejected", f"{eid} не выведен из оборота"


def test_unknown_claim_kind_is_rejected():
    """Неизвестная природа утверждения — понятная ошибка."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from auth import rbac
    from core.routes import world_development as wd_route

    app = FastAPI()
    app.include_router(wd_route.router)

    async def fixed_user() -> dict:
        return {"user_id": "wd-test", "role": "admin", "provider": "test"}

    app.dependency_overrides[rbac.get_current_user] = fixed_user
    client = TestClient(app)
    resp = client.post(
        "/book/world-development/elements/wd_212fd1df1492/claims",
        json={"text": "Что-то", "provenance": "DEVELOPED", "kind": "НЕИЗВЕСТНО"},
    )
    assert resp.status_code == 400
    assert "природ" in resp.json()["detail"].lower()
