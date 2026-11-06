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


from knowledge.correction_repository import CorrectionRepository
from knowledge.id_validation import (
    CorrectionIdValidator,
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


# ── Валидация внешних ссылок (reasoning/evidence/claims/temporal) ─────────────


class _ReasoningRecord:
    """Минимальная запись reasoning для проверки принадлежности контексту."""

    def __init__(
        self,
        reasoning_id: str,
        subject_id: str | None = None,
        subjects: list[str] | None = None,
    ):
        self.id = reasoning_id
        self.subject_id = subject_id
        self.metadata = {"subjects": [{"subject_id": s} for s in (subjects or [])]}


class _MockReasoningLookup:
    def __init__(self, existing: set[str] | dict[str, object]):
        if isinstance(existing, set):
            self._existing = {rid: _ReasoningRecord(rid) for rid in existing}
        else:
            self._existing = existing

    def get(self, reasoning_id: str):
        return self._existing.get(reasoning_id)


class _MockClaimLookup:
    def __init__(self, existing: set[str]):
        self._existing = existing
        self.calls: list[tuple[str, str | None]] = []

    def exists(self, claim_id: str, subject_id: str | None = None) -> bool:
        self.calls.append((claim_id, subject_id))
        return claim_id in self._existing


class _MockEvidenceLookup:
    def __init__(self, existing: set[str]):
        self._existing = existing

    def exists(self, evidence_id: str, subject_id: str | None = None) -> bool:
        return evidence_id in self._existing


class _MockTemporalLookup:
    """node_id → entity_ids (пустой список = глобальный узел)."""

    def __init__(self, nodes: dict[str, list[str]]):
        self._nodes = nodes

    def exists(self, temporal_id: str, subject_id: str | None = None) -> bool:
        if temporal_id not in self._nodes:
            return False
        entity_ids = self._nodes[temporal_id]
        if not entity_ids or not subject_id:
            return True
        return subject_id in entity_ids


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


# ── Валидация temporal-ссылок ─────────────────────────────────────────────────


class TestTemporalReferenceValidation:
    def test_missing_temporal_rejected(self):
        validator = CorrectionIdValidator(
            temporal_lookup=_MockTemporalLookup({"temporal_today": []}),
        )
        record = _make_pending()
        result = validator.validate_patch(record, temporal_reference_ids=["temporal_missing"])
        assert not result.ok
        assert any("temporal_missing" in e.reason for e in result.errors)

    def test_global_temporal_node_passes_for_any_subject(self):
        validator = CorrectionIdValidator(
            temporal_lookup=_MockTemporalLookup({"temporal_today": []}),
        )
        record = _make_pending()
        result = validator.validate_patch(record, temporal_reference_ids=["temporal_today"])
        assert result.ok, [str(e) for e in result.errors]

    def test_entity_scoped_temporal_requires_matching_subject(self):
        validator = CorrectionIdValidator(
            temporal_lookup=_MockTemporalLookup({"temporal_satya_yuga": ["region_hyperborea", "region_oceania"]}),
        )
        record = _make_pending()  # subject_id = region_arkaim
        result = validator.validate_patch(record, temporal_reference_ids=["temporal_satya_yuga"])
        assert not result.ok
        assert any("temporal_satya_yuga" in e.reason and "контексте" in e.reason for e in result.errors)

    def test_entity_scoped_temporal_passes_for_owning_subject(self):
        validator = CorrectionIdValidator(
            temporal_lookup=_MockTemporalLookup({"temporal_satya_yuga": ["region_hyperborea", "region_arkaim"]}),
        )
        record = _make_pending()
        result = validator.validate_patch(record, temporal_reference_ids=["temporal_satya_yuga"])
        assert result.ok, [str(e) for e in result.errors]

    def test_empty_temporal_list_does_not_call_lookup(self):
        class _Boom:
            def exists(self, temporal_id: str, subject_id: str | None = None) -> bool:
                raise AssertionError("lookup не должен вызываться для пустого списка")

        record = _make_pending()
        result = CorrectionIdValidator(temporal_lookup=_Boom()).validate_patch(record)
        assert result.ok, [str(e) for e in result.errors]


# ── Принадлежность reasoning контексту знания ─────────────────────────────────


class TestReasoningOwnership:
    def test_reasoning_of_other_subject_rejected(self):
        validator = CorrectionIdValidator(
            reasoning_lookup=_MockReasoningLookup({"r1": _ReasoningRecord("r1", subject_id="other_entity")}),
        )
        record = _make_pending()  # subject_id = region_arkaim
        result = validator.validate_patch(record, affected_reasoning_ids=["r1"])
        assert not result.ok
        assert any("другому контексту" in e.reason for e in result.errors)

    def test_reasoning_of_same_subject_passes(self):
        validator = CorrectionIdValidator(
            reasoning_lookup=_MockReasoningLookup({"r1": _ReasoningRecord("r1", subject_id="region_arkaim")}),
        )
        record = _make_pending()
        result = validator.validate_patch(record, affected_reasoning_ids=["r1"])
        assert result.ok, [str(e) for e in result.errors]

    def test_reasoning_scoped_via_metadata_subjects_passes(self):
        validator = CorrectionIdValidator(
            reasoning_lookup=_MockReasoningLookup({"r1": _ReasoningRecord("r1", subjects=["region_arkaim"])}),
        )
        record = _make_pending()
        result = validator.validate_patch(record, affected_reasoning_ids=["r1"])
        assert result.ok, [str(e) for e in result.errors]

    def test_unscoped_reasoning_is_global_and_passes(self):
        """Запись без привязки (subject_id и metadata.subjects пусты) — глобальная."""
        validator = CorrectionIdValidator(
            reasoning_lookup=_MockReasoningLookup({"r1": _ReasoningRecord("r1", subject_id=None, subjects=[])}),
        )
        record = _make_pending()
        result = validator.validate_patch(record, affected_reasoning_ids=["r1"])
        assert result.ok, [str(e) for e in result.errors]

    def test_missing_reasoning_reports_not_exists(self):
        validator = CorrectionIdValidator(reasoning_lookup=_MockReasoningLookup(set()))
        record = _make_pending()
        result = validator.validate_patch(record, affected_reasoning_ids=["nope"])
        assert not result.ok
        assert any("не существует" in e.reason for e in result.errors)


# ── Принадлежность claims/evidence контексту знания ───────────────────────────


class TestSubjectScopedLookups:
    def test_claim_lookup_receives_subject_context(self):
        lookup = _MockClaimLookup({"claim_own"})
        validator = CorrectionIdValidator(claim_lookup=lookup)
        record = _make_pending()
        result = validator.validate_patch(record, superseded_claim_ids=["claim_own"])
        assert result.ok, [str(e) for e in result.errors]
        assert lookup.calls == [("claim_own", "region_arkaim")]

    def test_claim_of_foreign_context_rejected(self):
        """Claim, которого нет в контексте субъекта, — чужой объект."""
        validator = CorrectionIdValidator(claim_lookup=_MockClaimLookup(set()))
        record = _make_pending()
        result = validator.validate_patch(record, superseded_claim_ids=["claim_from_other_card"])
        assert not result.ok
        assert any("claim_from_other_card" in e.reason and "контексте 'region_arkaim'" in e.reason for e in result.errors)

    def test_evidence_of_foreign_context_rejected(self):
        validator = CorrectionIdValidator(evidence_lookup=_MockEvidenceLookup(set()))
        record = _make_pending()
        result = validator.validate_patch(record, evidence_ids=["ev_foreign"])
        assert not result.ok
        assert any("ev_foreign" in e.reason for e in result.errors)


# ── Понятность ошибок: без каскада при неверном контексте ─────────────────────


class TestErrorClarity:
    def test_invalid_subject_suppresses_reference_cascade(self):
        """Если контекст не найден — одна понятная причина, без шума по ссылкам."""
        validator = CorrectionIdValidator(
            subject_exists=lambda sid: False,
            claim_lookup=_MockClaimLookup({"c1"}),
            temporal_lookup=_MockTemporalLookup({"temporal_today": []}),
        )
        record = _make_pending()
        record.subject_id = "unknown_entity"
        result = validator.validate_patch(
            record,
            superseded_claim_ids=["c1"],
            temporal_reference_ids=["temporal_today"],
        )
        assert not result.ok
        assert len(result.errors) == 1, [str(e) for e in result.errors]
        assert "unknown_entity" in result.errors[0].reason
