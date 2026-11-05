"""M7 — corrections create endpoint tests."""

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
    """Create app with a minimal create endpoint and inject test repo."""
    test_repo = CorrectionRepository(tmp_path)

    app = FastAPI()

    @app.post("/knowledge/corrections", response_model=CorrectionRecord)
    async def create_correction(
        finding_id: str = Body(..., min_length=1),
        subject_id: str = Body(..., min_length=1),
        reason: str = Body(..., min_length=1),
        superseded_claim_ids: list[str] = Body(default_factory=list),
        evidence_ids: list[str] = Body(default_factory=list),
        temporal_reference_ids: list[str] = Body(default_factory=list),
        affected_reasoning_ids: list[str] = Body(default_factory=list),
    ):
        import uuid
        from datetime import datetime, timezone

        correction_id = f"corr_{datetime.now(timezone.utc).strftime('%Y%m%d')}_{uuid.uuid4().hex[:8]}"
        created_at = datetime.now(timezone.utc).isoformat()

        record = CorrectionRecord(
            id=correction_id,
            finding_id=finding_id,
            status=CorrectionStatus.PENDING,
            subject_id=subject_id,
            superseded_claim_ids=superseded_claim_ids,
            replacement_claim_id=None,
            evidence_ids=evidence_ids,
            temporal_reference_ids=temporal_reference_ids,
            affected_reasoning_ids=affected_reasoning_ids,
            reason=reason,
            decision_by=None,
            created_at=created_at,
            decided_at=None,
        )
        return test_repo.add(record)

    return app, test_repo


def test_create_correction_endpoint(app_with_repo):
    app, repo = app_with_repo
    client = TestClient(app)

    response = client.post(
        "/knowledge/corrections",
        json={
            "finding_id": "finding_test",
            "subject_id": "region_arkaim",
            "reason": "Testing new correction creation",
            "superseded_claim_ids": ["claim_old"],
            "evidence_ids": ["evidence_1"],
        },
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["status"] == "PENDING"
    assert data["subject_id"] == "region_arkaim"
    assert data["finding_id"] == "finding_test"
    assert data["superseded_claim_ids"] == ["claim_old"]
    assert data["evidence_ids"] == ["evidence_1"]
    assert data["replacement_claim_id"] is None
    assert data["decision_by"] is None

    # Verify persisted
    records = repo.list(subject_id="region_arkaim")
    assert len(records) == 1
    assert records[0].status is CorrectionStatus.PENDING


def test_create_correction_requires_required_fields(app_with_repo):
    app, repo = app_with_repo
    client = TestClient(app)

    # Missing finding_id
    response = client.post(
        "/knowledge/corrections",
        json={
            "subject_id": "region_arkaim",
            "reason": "Test",
        },
    )
    assert response.status_code == 422, "Should require finding_id"

    # Missing subject_id
    response = client.post(
        "/knowledge/corrections",
        json={
            "finding_id": "finding_1",
            "reason": "Test",
        },
    )
    assert response.status_code == 422, "Should require subject_id"

    # Missing reason
    response = client.post(
        "/knowledge/corrections",
        json={
            "finding_id": "finding_1",
            "subject_id": "region_arkaim",
        },
    )
    assert response.status_code == 422, "Should require reason"


def test_create_correction_generates_unique_ids(app_with_repo):
    app, repo = app_with_repo
    client = TestClient(app)

    # Create multiple corrections
    for i in range(3):
        response = client.post(
            "/knowledge/corrections",
            json={
                "finding_id": f"finding_{i}",
                "subject_id": "region_arkaim",
                "reason": f"Test {i}",
            },
        )
        assert response.status_code == 200, response.text

    records = repo.list(subject_id="region_arkaim")
    assert len(records) == 3

    # All IDs should be unique
    ids = [record.id for record in records]
    assert len(set(ids)) == 3, "All correction IDs should be unique"
