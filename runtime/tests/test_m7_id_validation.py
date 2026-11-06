"""M7 — строгая валидация ID в correction-предложениях (regression tests).

Защищает от:
  - некорректного формата ID (пробелы, недопустимые символы, слишком длинных)
  - отсутствия subject-контекста (несуществующие сущности)
  - несуществующих reasoning-ссылок
  - чужих/несовместимых ID
"""

from __future__ import annotations

import sys
from pathlib import Path

CORE_DIR = Path(__file__).resolve().parent.parent.parent / "core" / "CORE"
if str(CORE_DIR) not in sys.path:
    sys.path.insert(0, str(CORE_DIR))

import pytest

from knowledge.correction_repository import CorrectionRepository
from knowledge.id_validation import (
    CorrectionIdValidator,
    EvidenceLookup,
    IdFormatError,
    ReasoningLookup,
)
from schemas.correction import CorrectionRecord, CorrectionStatus


def _make_pending(correction_id: str = "corr_test") -> CorrectionRecord:
    return CorrectionRecord(
        id=correction_id,
        finding_id="finding_1",
        subject_id="region_arkaim",
        superseded_claim_ids=["claim_old"],
        evidence_ids=["ev_1"],
        affected_reasoning_ids=[],
        reason="test",
        created_at="2026-11-05T00:00:00Z",
    )


# ── Формат ID ──────────────────────────────────────────────────────────────────

class TestIdFormat:
    def setup_method(self):
        self.validator = CorrectionIdValidator()
        self.repo = CorrectionRepository(Path("/tmp"))

    def test_valid_id_passes(self):
        record = _make_pending()
        result = self.validator.validate(record)
        assert result.ok, [str(e) for e in result.errors]

    def test_empty_finding_id_rejected(self):
        record = _make_pending()
        record.finding_id = ""
        result = self.validator.validate(record)
        assert not result.ok
        assert any("finding_id" in e.field_name for e in result.errors)

    def test_whitespace_id_rejected(self):
        record = _make_pending()
        record.superseded_claim_ids = ["claim_old "]  # пробел в конце
        result = self.validator.validate(record)
        assert not result.ok
        assert any("superseded_claim_ids" in e.field_name for e in result.errors)

    def test_too_long_id_rejected(self):
        record = _make_pending()
        record.superseded_claim_ids = ["a" * 250]
        result = self.validator.validate(record)
        assert not result.ok

    def test_sha256_hash_rejected_as_claim_id(self):
        """SHA-256 hash — это fingerprint, не корректный claim ID."""
        record = _make_pending()
        record.superseded_claim_ids = ["a" * 64]
        result = self.validator.validate(record)
        assert not result.ok


# ── Валидация PATCH ────────────────────────────────────────────────────────────

class TestPatchValidation:
    def setup_method(self):
        self.validator = CorrectionIdValidator()
        self.repo = CorrectionRepository(Path("/tmp"))

    def test_patch_with_valid_ids_passes(self):
        record = _make_pending()
        result = self.validator.validate_patch(
            record,
            superseded_claim_ids=["claim_a", "claim_b"],
            affected_reasoning_ids=["reasoning_1"],
        )
        assert result.ok, [str(e) for e in result.errors]

    def test_patch_with_invalid_format_rejected(self):
        record = _make_pending()
        result = self.validator.validate_patch(
            record,
            superseded_claim_ids=["invalid id with space!"],
        )
        assert not result.ok

    def test_patch_non_pending_rejected(self):
        record = _make_pending()
        confirmed = record.model_copy(
            update={
                "status": CorrectionStatus.CONFIRMED,
                "replacement_claim_id": "new",
                "decision_by": "editor",
                "decided_at": "2026-11-05T00:00:00Z",
            }
        )
        result = self.validator.validate_patch(confirmed)
        assert not result.ok
        assert any("PATCH" in e.reason or "PENDING" in e.reason for e in result.errors)

    def test_patch_only_pending_update_allowed(self):
        record = _make_pending()
        # Пустой update (без изменений) — нормально
        result = self.validator.validate_patch(record)
        assert result.ok


# ── Валидация внешних ссылок (reasoning/evidence/claims) ────────────────────────

class _MockReasoningLookup:
    def __init__(self, existing: set[str]):
        self._existing = existing

    def exists(self, reasoning_id: str) -> bool:
        return reasoning_id in self._existing


class _MockClaimLookup:
    def __init__(self, existing: set[str]):
        self._existing = existing

    def exists(self, claim_id: str) -> bool:
        return claim_id in self._existing


class _MockEvidenceLookup:
    def __init__(self, existing: set[str]):
        self._existing = existing

    def exists(self, evidence_id: str) -> bool:
        return evidence_id in self._existing


class TestReferenceValidation:
    def test_missing_reasoning_rejected(self):
        validator = CorrectionIdValidator(
            reasoning_lookup=_MockReasoningLookup({"reasoning_1"}),
        )
        record = _make_pending()
        result = validator.validate_patch(
            record,
            affected_reasoning_ids=["reasoning_1", "reasoning_missing"],
        )
        assert not result.ok
        assert any("reasoning_missing" in e.reason for e in result.errors)

    def test_missing_claim_rejected(self):
        validator = CorrectionIdValidator(
            claim_lookup=_MockClaimLookup({"claim_a"}),
        )
        record = _make_pending()
        result = validator.validate_patch(
            record,
            superseded_claim_ids=["claim_a", "claim_nonexistent"],
        )
        assert not result.ok
        assert any("claim_nonexistent" in e.reason for e in result.errors)

    def test_missing_evidence_rejected(self):
        validator = CorrectionIdValidator(
            evidence_lookup=_MockEvidenceLookup({"ev_1"}),
        )
        record = _make_pending()
        result = validator.validate_patch(
            record,
            evidence_ids=["ev_1", "ev_missing"],
        )
        assert not result.ok
        assert any("ev_missing" in e.reason for e in result.errors)

    def test_all_valid_references_pass(self):
        validator = CorrectionIdValidator(
            reasoning_lookup=_MockReasoningLookup({"r1"}),
            claim_lookup=_MockClaimLookup({"c1"}),
            evidence_lookup=_MockEvidenceLookup({"e1"}),
        )
        record = _make_pending()
        result = validator.validate_patch(
            record,
            superseded_claim_ids=["c1"],
            evidence_ids=["e1"],
            affected_reasoning_ids=["r1"],
        )
        assert result.ok, [str(e) for e in result.errors]


# ── Валидация subject-контекста ─────────────────────────────────────────────────

class TestSubjectOwnership:
    def test_unknown_subject_rejected(self):
        validator = CorrectionIdValidator(
            subject_exists=lambda sid: sid in {"region_arkaim", "world_model"},
        )
        record = _make_pending()
        record.subject_id = "unknown_entity"
        result = validator.validate(record)
        assert not result.ok
        assert any("unknown_entity" in e.reason for e in result.errors)

    def test_known_subject_passes(self):
        validator = CorrectionIdValidator(
            subject_exists=lambda sid: sid in {"region_arkaim", "world_model"},
        )
        record = _make_pending()
        record.subject_id = "region_arkaim"
        result = validator.validate(record)
        assert result.ok, [str(e) for e in result.errors]
