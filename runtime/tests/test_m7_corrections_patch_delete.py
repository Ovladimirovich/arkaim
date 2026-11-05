"""M7 — corrections PATCH/DELETE endpoint tests."""

from __future__ import annotations

import sys
from pathlib import Path

CORE_DIR = Path(__file__).resolve().parent.parent.parent / "core" / "CORE"
if str(CORE_DIR) not in sys.path:
    sys.path.insert(0, str(CORE_DIR))

import pytest
from fastapi import FastAPI, Body
from fastapi.testclient import TestClient

from knowledge.correction_repository import CorrectionRepository
from schemas.correction import CorrectionRecord, CorrectionStatus


@pytest.fixture
def app_with_repo(tmp_path):
    """Create minimal app with PATCH/DELETE endpoints and inject test repo."""
    test_repo = CorrectionRepository(tmp_path)

    app = FastAPI()

    @app.patch("/knowledge/corrections/{correction_id}", response_model=CorrectionRecord)
    async def update_correction(
        correction_id: str,
        reason: str | None = Body(None),
        superseded_claim_ids: list[str] | None = Body(None),
        evidence_ids: list[str] | None = Body(None),
    ):
        try:
            return test_repo.update(
                correction_id,
                reason=reason,
                superseded_claim_ids=superseded_claim_ids,
                evidence_ids=evidence_ids,
            )
        except KeyError as exc:
            from fastapi import HTTPException
            raise HTTPException(404, str(exc)) from exc
        except ValueError as exc:
            from fastapi import HTTPException
            raise HTTPException(409, str(exc)) from exc

    @app.delete("/knowledge/corrections/{correction_id}")
    async def delete_correction(correction_id: str):
        try:
            test_repo.delete(correction_id)
            return {"id": correction_id, "deleted": True}
        except KeyError as exc:
            from fastapi import HTTPException
            raise HTTPException(404, str(exc)) from exc
        except ValueError as exc:
            from fastapi import HTTPException
            raise HTTPException(409, str(exc)) from exc

    return app, test_repo


def _make_pending(repo: CorrectionRepository, correction_id: str = "corr_upd") -> CorrectionRecord:
    record = CorrectionRecord(
        id=correction_id,
        finding_id="f_upd",
        subject_id="region_arkaim",
        superseded_claim_ids=["claim_old"],
        evidence_ids=["ev_1"],
        reason="old reason",
        created_at="2026-11-01T00:00:00Z",
    )
    return repo.add(record)


def test_patch_pending_correction(app_with_repo):
    app, repo = app_with_repo
    _make_pending(repo, "corr_upd")
    client = TestClient(app)

    response = client.patch(
        "/knowledge/corrections/corr_upd",
        json={
            "reason": "updated reason",
            "evidence_ids": ["ev_1", "ev_2"],
        },
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["reason"] == "updated reason"
    assert data["evidence_ids"] == ["ev_1", "ev_2"]
    assert data["status"] == "PENDING"  # статус не меняется через PATCH

    # Persisted
    record = repo.get("corr_upd")
    assert record is not None
    assert record.reason == "updated reason"
    assert record.evidence_ids == ["ev_1", "ev_2"]


def test_patch_non_pending_correction_rejected(app_with_repo):
    app, repo = app_with_repo
    _make_pending(repo, "corr_done")
    repo.confirm("corr_done", replacement_claim_id="claim_new", decision_by="owner", decided_at="2026-11-02T00:00:00Z")
    client = TestClient(app)

    response = client.patch(
        "/knowledge/corrections/corr_done",
        json={"reason": "late update"},
    )

    assert response.status_code == 409
    assert "not pending" in response.json()["detail"]


def test_patch_missing_correction_404(app_with_repo):
    app, repo = app_with_repo
    client = TestClient(app)

    response = client.patch(
        "/knowledge/corrections/nonexistent",
        json={"reason": "x"},
    )

    assert response.status_code == 404


def test_delete_pending_correction(app_with_repo):
    app, repo = app_with_repo
    _make_pending(repo, "corr_del")
    client = TestClient(app)

    response = client.delete("/knowledge/corrections/corr_del")

    assert response.status_code == 200, response.text
    assert response.json()["deleted"] is True
    # Запись удалена
    assert repo.get("corr_del") is None


def test_delete_non_pending_correction_rejected(app_with_repo):
    app, repo = app_with_repo
    _make_pending(repo, "corr_done2")
    repo.confirm("corr_done2", replacement_claim_id="claim_new", decision_by="owner", decided_at="2026-11-02T00:00:00Z")
    client = TestClient(app)

    response = client.delete("/knowledge/corrections/corr_done2")

    # CONFIRMED (lineage) не удаляется
    assert response.status_code == 409
    assert repo.get("corr_done2") is not None


def test_delete_missing_correction_404(app_with_repo):
    app, repo = app_with_repo
    client = TestClient(app)

    response = client.delete("/knowledge/corrections/unknown")

    assert response.status_code == 404
