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

    element.add_claim(Claim(
        id="claim_attr",
        text="Одинокая, словно каменное изваяние.",
        provenance=ProvenanceCategory.SOURCE,
        kind=ClaimKind.ATTRIBUTE,
        source_ref="book:chapter_ch_01:p_0009",
        evidence_span="Одинокая",
        evidence_scope="Подтверждает: упоминание признака. Не подтверждает: владельца.",
        verification_status=VerificationStatus.SUPPORTED,
        confidence=1.0,
    ))
    element.add_claim(Claim(
        id="claim_entity",
        text="Фигура в глубине пещеры.",
        provenance=ProvenanceCategory.SOURCE,
        kind=ClaimKind.ENTITY,
        source_ref="book:chapter_ch_01:p_0009",
        evidence_span="фигура",
        evidence_scope="Подтверждает: прямое упоминание. Не подтверждает: личность.",
        verification_status=VerificationStatus.SUPPORTED,
        confidence=1.0,
    ))

    target = WorldDevelopmentStore(data_dir=tmp_path)
    target.propose_element(element)
    return target


# ── Механизм назначения ───────────────────────────────────────────


def test_owner_assignment_does_not_change_evidence(store):
    """Назначение владельца не трогает ни одного поля доказательства."""
    before = _evidence_of(store.get_element("wd_test_attr").claims[0])
    store.assign_claim_owner(
        "wd_test_attr", "claim_attr", owner_element_id="wd_figure", basis="фигура в том же предложении"
    )
    after = _evidence_of(store.get_element("wd_test_attr").claims[0])
    assert after == before


def test_owner_assignment_sets_owner_fields(store):
    claim = store.get_element("wd_test_attr").claims[0]
    store.assign_claim_owner(
        "wd_test_attr", "claim_attr", owner_element_id="wd_figure", basis="основание"
    )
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


def test_pilot_has_no_saved_decisions():
    """Пилот подготовлен, но решений автора в нём ещё нет."""
    items = PilotStore().load()
    assert all(not item.decision.decided for item in items)


def test_pilot_suggestions_are_not_decisions():
    """Подсказки — подсказки: решение остаётся непринятым."""
    items = PilotStore().load()
    with_suggestions = [i for i in items if i.suggestions]
    assert with_suggestions, "в пилоте должны быть пункты с подсказками"
    for item in with_suggestions:
        assert not item.decision.decided
        assert item.decision.owner_element_id is None
        assert item.suggestion_note


def test_pilot_decision_is_saved_and_cancellable(tmp_path):
    pilot = PilotStore(path=tmp_path / "owners.json")
    pilot.save([OwnerItem(
        id="pilot_x",
        characteristic="Признак",
        anchor="признак",
        paragraph_ref="book:chapter_ch_01:p_0001",
        paragraph_id="p_0001",
        evidence_scope="Не подтверждает: владельца.",
        suggestions=["фигура"],
    )])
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


def test_pilot_api_lists_items_without_decisions():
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
    assert data["total"] == 15
    assert data["decided"] == 0
    assert data["owner_options"], "владельцы выбираются из действующих элементов"
    first = data["items"][0]
    assert first["anchor"]
    assert "Не подтверждает" in first["evidence_scope"]
    assert first["decision"]["decided"] is False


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
