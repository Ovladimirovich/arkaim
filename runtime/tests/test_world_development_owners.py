# -*- coding: utf-8 -*-
"""Этап 1 — авторская разметка владельцев характеристик.

Проверяется главное правило этапа: **назначение владельца не меняет
доказательство**. Якорь, граница, основание вывода и статус проверки после
назначения остаются ровно теми, какими были.

Также проверяется:
- владелец назначается только признаку (kind=ATTRIBUTE);
- решение попадает в историю элемента;
- назначение можно отменить;
- подсказки пилота не являются решением и ничего не сохраняют;
- пилот содержит 15 пунктов и хранится отдельно от контура.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
CORE = REPO_ROOT / "core" / "CORE"
if str(CORE) not in sys.path:
    sys.path.insert(0, str(CORE))

from world_development.models import ClaimKind  # noqa: E402
from world_development.owners import OwnerDecision, OwnerItem, PilotStore  # noqa: E402
from world_development.store import WorldDevelopmentStore  # noqa: E402

PILOT_FILE = CORE / "world_development" / "pilot" / "owners.json"

EVIDENCE_FIELDS = (
    "evidence_span",
    "evidence_scope",
    "evidence_basis",
    "verification_status",
    "source_ref",
    "provenance",
    "text",
)


def _evidence_of(claim) -> dict:
    return {f: getattr(claim, f) for f in EVIDENCE_FIELDS}


@pytest.fixture
def store(tmp_path) -> WorldDevelopmentStore:
    """Хранилище на временном каталоге с одной характеристикой."""
    from world_development.models import (
        ElementType,
        ProvenanceCategory,
        SourceScene,
        VerificationStatus,
        WorldDevelopmentElement,
    )

    element = WorldDevelopmentElement(
        id="wd_test_attr",
        type=ElementType.CONCEPT,
        name="Одинокая",
        source_scene=SourceScene(chapter="ch_01", paragraph="p_0009", text="тест"),
    )
    from world_development.models import Claim

    element.add_claim(
        Claim(
            id="claim_attr",
            text="Одинокая, словно каменное изваяние.",
            provenance=ProvenanceCategory.SOURCE,
            kind=ClaimKind.ATTRIBUTE,
            source_ref="book:chapter_ch_01:p_0009",
            evidence_span="Одинокая",
            evidence_scope="Подтверждает: упоминание признака. Не подтверждает: владельца.",
            verification_status=VerificationStatus.SUPPORTED,
            confidence=1.0,
        )
    )
    element.add_claim(
        Claim(
            id="claim_entity",
            text="Фигура в глубине пещеры.",
            provenance=ProvenanceCategory.SOURCE,
            kind=ClaimKind.ENTITY,
            source_ref="book:chapter_ch_01:p_0009",
            evidence_span="фигура",
            evidence_scope="Подтверждает: прямое упоминание. Не подтверждает: личность.",
            verification_status=VerificationStatus.SUPPORTED,
            confidence=1.0,
        )
    )

    target = WorldDevelopmentStore(data_dir=tmp_path)
    target.propose_element(element)
    return target


# ── Механизм назначения ───────────────────────────────────────────


def test_owner_assignment_does_not_change_evidence(store):
    """Назначение владельца не трогает ни одного поля доказательства."""
    before = _evidence_of(store.get_element("wd_test_attr").claims[0])
    store.assign_claim_owner("wd_test_attr", "claim_attr", owner_element_id="wd_figure", basis="фигура в том же предложении")
    after = _evidence_of(store.get_element("wd_test_attr").claims[0])
    assert after == before


def test_owner_assignment_sets_owner_fields(store):
    claim = store.get_element("wd_test_attr").claims[0]
    store.assign_claim_owner("wd_test_attr", "claim_attr", owner_element_id="wd_figure", basis="основание")
    claim = store.get_element("wd_test_attr").claims[0]
    assert claim.owner_element_id == "wd_figure"
    assert claim.owner_basis == "основание"
    assert claim.owner_decided_at
    assert claim.owner_decided_by == "owner"


def test_owner_assignment_is_recorded_in_history(store):
    element = store.get_element("wd_test_attr")
    assert element.decisions == []
    store.assign_claim_owner("wd_test_attr", "claim_attr", owner_element_id="wd_figure")
    element = store.get_element("wd_test_attr")
    assert len(element.decisions) == 1
    assert "владелец" in (element.decisions[-1].note or "").lower()


def test_owner_can_be_cancelled(store):
    store.assign_claim_owner("wd_test_attr", "claim_attr", owner_element_id="wd_figure")
    before = _evidence_of(store.get_element("wd_test_attr").claims[0])
    store.clear_claim_owner("wd_test_attr", "claim_attr")
    claim = store.get_element("wd_test_attr").claims[0]
    assert claim.owner_element_id is None
    assert _evidence_of(claim) == before
    assert len(store.get_element("wd_test_attr").decisions) == 2


def test_owner_is_refused_for_non_attribute(store):
    with pytest.raises(ValueError):
        store.assign_claim_owner("wd_test_attr", "claim_entity", owner_element_id="wd_x")


def test_unknown_claim_is_refused(store):
    with pytest.raises(KeyError):
        store.assign_claim_owner("wd_test_attr", "claim_missing", owner_element_id="wd_x")


# ── Пилот ─────────────────────────────────────────────────────────


def test_pilot_file_exists_and_has_fifteen_items():
    assert PILOT_FILE.exists(), "файл пилота не создан"
    raw = json.loads(PILOT_FILE.read_text(encoding="utf-8"))
    items = raw["items"]
    assert len(items) == 15, len(items)


def test_pilot_items_carry_fragment_and_boundary():
    items = PilotStore().load()
    assert len(items) == 15
    for item in items:
        assert item.characteristic
        assert item.anchor
        assert item.paragraph_ref.startswith("book:")
        assert "Не подтверждает" in item.evidence_scope
        assert "Не переносит" in item.evidence_scope


def test_pilot_without_decision_has_none():
    """Пункт без решения автора: решения нет и владельца нет.

    Проверяется инвариант, а не момент��ное состояние: как только автор
    начнёт разметку, пункты без решения обязаны остаться без решения.
    """
    items = PilotStore().load()
    for item in items:
        if not item.decision.decided:
            assert item.decision.owner_element_id is None
            assert item.decision.decided_at is None


def test_pilot_suggestions_alone_are_not_decisions():
    """Подсказки сами по себе не являются решением."""
    items = PilotStore().load()
    with_suggestions = [i for i in items if i.suggestions]
    assert with_suggestions, "в пилоте должны быть пункты с подсказками"
    for item in with_suggestions:
        if not item.decision.decided:
            # Подсказки есть, решения нет — решение принимает автор.
            assert item.decision.owner_element_id is None
        assert item.suggestion_note


def test_pilot_saved_decisions_are_complete():
    """Каждое сохранённое решение полно и указывает на существующего владельца.

    Владелец либо назначен (тогда это действующий элемент мира), либо
    решение «оставить без владельца» — и тогда основание обязано быть.
    """
    from world_development.store import WorldDevelopmentStore

    active = {el.id for el in WorldDevelopmentStore().list_active_elements()}
    items = PilotStore().load()
    decided = [i for i in items if i.decision.decided]
    for item in decided:
        d = item.decision
        assert d.decided_at, f"{item.id}: решение без даты"
        assert d.decided_by, f"{item.id}: решение без автора"
        if d.owner_element_id:
            assert d.owner_element_id in active, f"{item.id}: владелец {d.owner_element_id} не является действующим элементом"
        else:
            assert d.basis, f"{item.id}: «без владельца» должно быть с основанием"


def test_pilot_decision_does_not_change_evidence():
    """Решение автора не меняет доказательство пункта."""
    items = PilotStore().load()
    for item in items:
        if not item.decision.decided:
            continue
        assert item.anchor, f"{item.id}: якорь исчез после решения"
        assert item.paragraph_ref.startswith("book:"), f"{item.id}: адрес источника изменён"
        assert "Не подтверждает" in item.evidence_scope, f"{item.id}: граница изменилась"
        assert "Не переносит" in item.evidence_scope, f"{item.id}: граница изменилась"


def test_pilot_decision_is_saved_and_cancellable(tmp_path):
    pilot = PilotStore(path=tmp_path / "owners.json")
    pilot.save(
        [
            OwnerItem(
                id="pilot_x",
                characteristic="Признак",
                anchor="признак",
                paragraph_ref="book:chapter_ch_01:p_0001",
                paragraph_id="p_0001",
                evidence_scope="Не подтверждает: владельца.",
                suggestions=["фигура"],
            )
        ]
    )
    item = pilot.decide("pilot_x", owner_element_id="wd_figure", basis="основание")
    assert item.decision.decided
    assert item.decision.owner_element_id == "wd_figure"
    assert item.decision.decided_at
    assert item.decision.describe() == "владелец: wd_figure"
    # Доказательство пункта не изменилось.
    assert item.evidence_scope == "Не подтверждает: владельца."
    assert item.anchor == "признак"

    reread = PilotStore(path=tmp_path / "owners.json").load()[0]
    assert reread.decision.owner_element_id == "wd_figure"

    cancelled = pilot.cancel("pilot_x")
    assert cancelled.decision.owner_element_id is None
    assert cancelled.decision.decided
    assert cancelled.decision.describe() == "оставлено без владельца"


def test_pilot_decision_description():
    assert OwnerDecision(decided=False).describe() == "решение не принято"
    assert OwnerDecision(decided=True).describe() == "оставлено без владельца"
    assert OwnerDecision(decided=True, owner_element_id="wd_x").describe() == "владелец: wd_x"


# ── API ───────────────────────────────────────────────────────────


def test_pilot_api_matches_stored_decisions():
    """API отдаёт ровно то, что лежит в файле пилота.

    Счётчики проверяются против файла, а не против «нуля»: разметка идёт,
    и тест должен ломаться только при настоящем расхождении.
    """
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

    resp = client.get("/book/world-development/pilot/owners")
    assert resp.status_code == 200
    data = resp.json()["data"]

    stored = PilotStore().load()
    decided = [i for i in stored if i.decision.decided]
    with_owner = [i for i in decided if i.decision.owner_element_id]

    assert data["total"] == len(stored) == 15
    assert data["decided"] == len(decided)
    assert data["with_owner"] == len(with_owner)
    assert data["owner_options"], "владельцы выбираются из действующих элементов"
    first = data["items"][0]
    assert first["anchor"]
    assert "Не подтверждает" in first["evidence_scope"]
    # Решение пункта отдаётся ровно таким, каким лежит в файле.
    stored_first = next(i for i in stored if i.id == first["id"])
    assert first["decision"]["decided"] == stored_first.decision.decided
    assert first["decision"]["owner_element_id"] == stored_first.decision.owner_element_id
    assert first["evidence_scope"] == stored_first.evidence_scope
    assert first["anchor"] == stored_first.anchor


def test_owner_api_rejects_non_attribute():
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
        "/book/world-development/elements/wd_e03f7263d779/claims/claim_63c0b469/owner",
        json={"owner_element_id": "wd_x", "basis": "основание"},
    )
    # У «Фигуры» утверждение — сущность, а не признак: назначение запрещено.
    assert resp.status_code == 400
    assert "признак" in resp.json()["detail"].lower()

    resp404 = client.post(
        "/book/world-development/elements/wd_212fd1df1492/claims/claim_missing/owner",
        json={"owner_element_id": "wd_x"},
    )
    assert resp404.status_code == 404
