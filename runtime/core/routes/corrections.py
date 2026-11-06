"""M7 — Public API for Knowledge correction proposals.

Предложения исправления (correction proposals) приходят из находок M10.
Каждое предложение создаётся в статусе PENDING: решение принимает человек.
Мутация WorldModel остаётся исключительно за менеджером подтверждения M10 —
этот модуль WorldModel не трогает.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query

from auth.rbac import require_role
from knowledge.correction_repository import CorrectionRepository
from knowledge.id_validation import CorrectionIdValidator
from schemas.correction import CorrectionRecord, CorrectionStatus

router = APIRouter(prefix="/knowledge/corrections", tags=["Corrections"])


def get_correction_repository() -> CorrectionRepository:
    """Factory for the existing CorrectionRepository (no new decision logic)."""
    from config import config

    return CorrectionRepository(data_dir=config.knowledge_repo_dir("KNOWLEDGE_CORRECTION_DIR"))


def get_id_validator() -> CorrectionIdValidator:
    """Factory: реальные lookups через DI (Вариант А).

    Подключает существующие реестры Knowledge Core — без собственного поиска
    и без второго хранилища (источники и честные границы описаны в
    ``core/routes/correction_lookups.py``):
      claims/evidence → Knowledge Card субъекта (+ M17-линкер, M2-store),
      reasoning       → ReasoningRepository (+ принадлежность контексту),
      temporal        → canonical temporal nodes WorldModel,
      subject         → entity-resolution Knowledge Card / WorldKnowledgeResolver.
    """
    from core.routes.correction_lookups import (
        CardClaimLookup,
        CardEvidenceLookup,
        RepositoryReasoningLookup,
        WorldTemporalLookup,
        subject_exists,
    )

    return CorrectionIdValidator(
        claim_lookup=CardClaimLookup(),
        evidence_lookup=CardEvidenceLookup(),
        reasoning_lookup=RepositoryReasoningLookup(),
        temporal_lookup=WorldTemporalLookup(),
        subject_exists=subject_exists,
    )


@router.post(
    "",
    summary="Создать новое предложение исправления",
    response_model=CorrectionRecord,
)
async def create_correction(
    finding_id: str = Body(..., min_length=1),
    subject_id: str = Body(..., min_length=1),
    reason: str = Body(..., min_length=1),
    superseded_claim_ids: list[str] = Body(default_factory=list),
    evidence_ids: list[str] = Body(default_factory=list),
    temporal_reference_ids: list[str] = Body(default_factory=list),
    affected_reasoning_ids: list[str] = Body(default_factory=list),
    repo: CorrectionRepository = Depends(get_correction_repository),
    _: None = Depends(require_role("editor", "admin")),
) -> CorrectionRecord:
    """Создать новое предложение исправления в статусе PENDING.

    WorldModel при этом не меняется — это делает только M10 после подтверждения.
    """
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
    return repo.add(record)


@router.get(
    "",
    summary="Список предложений исправления",
    response_model=list[CorrectionRecord],
)
async def list_corrections(
    status: Optional[str] = Query(None, max_length=32),
    subject_id: Optional[str] = Query(None, max_length=200),
    repo: CorrectionRepository = Depends(get_correction_repository),
    _: None = Depends(require_role("reader")),
) -> list[CorrectionRecord]:
    """Все предложения исправления (по статусу и по сущности)."""
    return repo.list(status=status, subject_id=subject_id)


@router.get(
    "/{correction_id}",
    summary="Получить предложение исправления",
    response_model=CorrectionRecord,
)
async def get_correction(
    correction_id: str,
    repo: CorrectionRepository = Depends(get_correction_repository),
    _: None = Depends(require_role("reader")),
) -> CorrectionRecord:
    """Одно предложение исправления по идентификатору."""
    record = repo.get(correction_id)
    if record is None:
        raise HTTPException(404, f"Correction '{correction_id}' not found")
    return record


@router.post(
    "/{correction_id}/confirm",
    summary="Подтвердить предложение исправления",
    response_model=CorrectionRecord,
)
async def confirm_correction(
    correction_id: str,
    replacement_claim_id: str = Body(..., min_length=1),
    decision_by: str = Body(..., min_length=1),
    decided_at: str = Body(..., min_length=1),
    affected_reasoning_ids: Optional[list[str]] = Body(None),
    repo: CorrectionRepository = Depends(get_correction_repository),
    _: None = Depends(require_role("editor", "admin")),
) -> CorrectionRecord:
    """Подтвердить предложение: обязательна ссылка на заменяющую претензию.

    WorldModel при этом не меняется — это по-прежнему делает только M10.
    """
    try:
        return repo.confirm(
            correction_id,
            replacement_claim_id=replacement_claim_id,
            decision_by=decision_by,
            decided_at=decided_at,
            affected_reasoning_ids=affected_reasoning_ids,
        )
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post(
    "/{correction_id}/reject",
    summary="Отклонить предложение исправления",
    response_model=CorrectionRecord,
)
async def reject_correction(
    correction_id: str,
    reason: str = Body(..., min_length=1),
    decision_by: str = Body(..., min_length=1),
    decided_at: str = Body(..., min_length=1),
    repo: CorrectionRepository = Depends(get_correction_repository),
    _: None = Depends(require_role("editor", "admin")),
) -> CorrectionRecord:
    """Отклонить предложение с указанием причины."""
    try:
        return repo.reject(
            correction_id,
            reason=reason,
            decision_by=decision_by,
            decided_at=decided_at,
        )
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.patch(
    "/{correction_id}",
    summary="Обновить PENDING-предложение об исправлении (без смены статуса)",
    response_model=CorrectionRecord,
)
async def update_correction(
    correction_id: str,
    reason: Optional[str] = Body(None),
    superseded_claim_ids: Optional[list[str]] = Body(None),
    evidence_ids: Optional[list[str]] = Body(None),
    temporal_reference_ids: Optional[list[str]] = Body(None),
    affected_reasoning_ids: Optional[list[str]] = Body(None),
    repo: CorrectionRepository = Depends(get_correction_repository),
    validator: CorrectionIdValidator = Depends(get_id_validator),
    _: None = Depends(require_role("editor", "admin")),
) -> CorrectionRecord:
    """PATCH: обновить PENDING-предложение без смены статуса.

    Статусные переходы (PENDING→CONFIRMED/REJECTED) происходят только через
    /confirm и /reject. Здесь — уточнение содержимого.
    decision_by/decided_at не обновляются: это метаданные принятого решения,
    а PENDING означает, что решение ещё не принято.

    Строгая валидация ID: перед сохранением проверяется формат всех ID-ссылок.
    Ошибки валидации возвращаются как 422 (Bad Request) с перечнем проблем,
    чтобы пользователь мог их устранить без потери введённых данных.
    """
    record = repo.get(correction_id)
    if record is None:
        raise HTTPException(404, f"correction not found: {correction_id}")

    # Строгая валидация ID-ссылок (формат + принадлежность)
    result = validator.validate_patch(
        record,
        superseded_claim_ids=superseded_claim_ids,
        evidence_ids=evidence_ids,
        temporal_reference_ids=temporal_reference_ids,
        affected_reasoning_ids=affected_reasoning_ids,
    )
    if not result.ok:
        problems = [f"{e.field_name}: {e.reason}" for e in result.errors]
        raise HTTPException(
            status_code=422,
            detail={
                "message": "ID-ссылки не прошли валидацию",
                "errors": problems,
            },
        )

    try:
        return repo.update(
            correction_id,
            reason=reason,
            superseded_claim_ids=superseded_claim_ids,
            evidence_ids=evidence_ids,
            temporal_reference_ids=temporal_reference_ids,
            affected_reasoning_ids=affected_reasoning_ids,
        )
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.delete(
    "/{correction_id}",
    summary="Удалить PENDING-предложение об исправлении",
    response_model=dict,
)
async def delete_correction(
    correction_id: str,
    repo: CorrectionRepository = Depends(get_correction_repository),
    _: None = Depends(require_role("editor", "admin")),
) -> dict:
    """DELETE: отозвать PENDING-предложение. CONFIRMED/REJECTED (lineage) не удаляются."""
    try:
        repo.delete(correction_id)
        return {"id": correction_id, "deleted": True}
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


__all__ = ["router", "get_correction_repository", "CorrectionStatus"]
