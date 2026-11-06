"""M7 (Вариант А) — реальные lookups + endpoint-регрессия.

Что защищает:
  * existence + принадлежность контексту для claims/evidence/reasoning/temporal
    на РЕАЛЬНЫХ источниках Knowledge Card / WorldModel / реестрах (read-only);
  * 422 с понятным перечнем ошибок и без потери введённых данных;
  * RBAC: reader не может PATCH, editor может;
  * пустой GET /knowledge/reasoning → 200 [] (404 возможен только как
    отсутствие страницы, но не как ответ API).

Изоляция: репозиторий коррекций подменяется на tmp_path — рабочие данные
runtime_data/knowledge не трогаются. Валидатор остаётся ШТАТНЫМ (реальные
lookups читают источники только на чтение).
"""

from __future__ import annotations

import sys
from pathlib import Path

CORE_DIR = Path(__file__).resolve().parent.parent.parent / "core" / "CORE"
if str(CORE_DIR) not in sys.path:
    sys.path.insert(0, str(CORE_DIR))

import pytest
from fastapi.testclient import TestClient

from auth.rbac import get_current_user
from knowledge.correction_repository import CorrectionRepository
from schemas.correction import CorrectionRecord, CorrectionStatus


# ── Реальные lookup-адаптеры (read-only) ──────────────────────────────────────


class TestRealLookups:
    def test_subject_exists_real_sources(self):
        from core.routes.correction_lookups import subject_exists

        assert subject_exists("world_model") is True  # метаконтекст WorldModel
        assert subject_exists("region_arkaim") is True  # entity-resolution карточки
        assert subject_exists("nonexistent_entity_xyz_2026") is False
        assert subject_exists("") is False

    def test_temporal_lookup_against_world_model(self):
        from core.routes.correction_lookups import WorldTemporalLookup

        lookup = WorldTemporalLookup()
        # canonical узлы источника GET /book/temporal/nodes
        assert lookup.exists("temporal_today") is True  # глобальный anchor
        assert lookup.exists("temporal_nonexistent_xyz") is False
        # узел с entity_ids не принадлежит чужому контексту
        scoped = "temporal_satya_yuga"  # entity_ids: hyperborea, oceania
        if lookup.exists(scoped):
            assert lookup.exists(scoped, "region_hyperborea") is True
            assert lookup.exists(scoped, "region_arkaim") is False

    def test_claim_lookup_scoped_to_subject(self):
        from core.routes.correction_lookups import (
            CardClaimLookup,
            _card_index,
            _linker_claim_nodes,
        )

        region_claims, _ = _card_index("region_arkaim")
        if not region_claims:
            pytest.skip("карточка региона не отдала claims — нет данных для проверки")
        other_claims, _ = _card_index("knowledge_аркаим")
        linker_claims = set(_linker_claim_nodes())

        lookup = CardClaimLookup()
        own_claim = next(iter(region_claims))
        assert lookup.exists(own_claim, "region_arkaim") is True

        # Чужой объект: claim есть в карточке региона, но не в карточке другого
        # контекста и не подтверждён M17-линкером → в чужом контексте не существует.
        foreign = region_claims - other_claims - linker_claims
        if foreign:
            claim = next(iter(foreign))
            assert lookup.exists(claim, "knowledge_аркаим") is False

        assert lookup.exists("claim_nonexistent_xyz_2026", "region_arkaim") is False

    def test_evidence_lookup_scoped_to_subject(self):
        from core.routes.correction_lookups import CardEvidenceLookup, _card_index

        _, region_evidence = _card_index("region_arkaim")
        if not region_evidence:
            pytest.skip("карточка региона не отдала evidence — нет данных для проверки")
        _, other_evidence = _card_index("knowledge_аркаим")

        lookup = CardEvidenceLookup()
        own = next(iter(region_evidence))
        assert lookup.exists(own, "region_arkaim") is True

        foreign = region_evidence - other_evidence
        if foreign:
            assert lookup.exists(next(iter(foreign)), "knowledge_аркаим") is False

        assert lookup.exists("evidence_nonexistent_xyz_2026", "region_arkaim") is False


# ── Endpoint-регрессия (штатный app + штатный валидатор, tmp-репозиторий) ────


def _reader_user():
    return {
        "user_id": "reader-user",
        "role": "reader",
        "provider": "test",
        "username": "reader",
        "display_name": "Reader",
    }


def _editor_user():
    return {
        "user_id": "editor-user",
        "role": "editor",
        "provider": "test",
        "username": "editor",
        "display_name": "Editor",
    }


@pytest.fixture()
def corrections_app(tmp_path):
    """Штатный app: репозиторий коррекций → tmp, валидатор — реальный."""
    from core.main import app
    from core.routes.corrections import get_correction_repository

    repo = CorrectionRepository(tmp_path)
    app.dependency_overrides[get_correction_repository] = lambda: repo
    try:
        yield app, repo
    finally:
        app.dependency_overrides.pop(get_correction_repository, None)


def _seed(repo: CorrectionRepository, correction_id: str, subject_id: str) -> None:
    repo.add(
        CorrectionRecord(
            id=correction_id,
            finding_id="finding_itest",
            status=CorrectionStatus.PENDING,
            subject_id=subject_id,
            reason="integration test",
            created_at="2026-11-06T00:00:00Z",
        )
    )


def _error_payload(resp) -> tuple[str, list[str]]:
    """(message, details) из штатного envelope глобального HTTPException-handler.

    Фронтенд (parseErrorBody, формат 1) читает ровно эти поля:
    ``error.message`` → ApiError.message, ``error.details`` → ApiError.details.
    """
    error = resp.json()["error"]
    assert error["code"] == f"HTTP_{resp.status_code}"
    return str(error.get("message", "")), list(error.get("details") or [])


class TestCorrectionEndpointsWithRealLookups:
    def test_empty_reasoning_returns_200_with_empty_list(self):
        """Пустой реестр — это 200 [], а не 404 (404 был только у Next.js)."""
        from core.main import app

        client = TestClient(app)
        resp = client.get("/knowledge/reasoning")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_corrections_list_returns_200(self, corrections_app):
        app, repo = corrections_app
        _seed(repo, "corr_list_itest", "world_model")
        client = TestClient(app)
        resp = client.get("/knowledge/corrections")
        assert resp.status_code == 200
        assert any(item["id"] == "corr_list_itest" for item in resp.json())

    def test_patch_nonexistent_claim_rejected_422(self, corrections_app):
        app, repo = corrections_app
        _seed(repo, "corr_claim_itest", "region_arkaim")
        client = TestClient(app)

        resp = client.patch(
            "/knowledge/corrections/corr_claim_itest",
            json={"superseded_claim_ids": ["claim_nonexistent_xyz_2026"]},
        )
        assert resp.status_code == 422
        message, details = _error_payload(resp)
        assert message  # понятная шапка ошибки
        # Регрессия: dict-detail больше не превращается в Python-repr в тосте
        assert message == "ID-ссылки не прошли валидацию"
        assert any("claim_nonexistent_xyz_2026" in e for e in details)

    def test_patch_nonexistent_evidence_rejected_422(self, corrections_app):
        app, repo = corrections_app
        _seed(repo, "corr_ev_itest", "region_arkaim")
        client = TestClient(app)

        resp = client.patch(
            "/knowledge/corrections/corr_ev_itest",
            json={"evidence_ids": ["evidence_nonexistent_xyz_2026"]},
        )
        assert resp.status_code == 422
        _message, details = _error_payload(resp)
        assert any("evidence_nonexistent_xyz_2026" in e for e in details)

    def test_patch_nonexistent_reasoning_rejected_422(self, corrections_app):
        app, repo = corrections_app
        _seed(repo, "corr_reasoning_itest", "region_arkaim")
        client = TestClient(app)

        resp = client.patch(
            "/knowledge/corrections/corr_reasoning_itest",
            json={"affected_reasoning_ids": ["reasoning_nonexistent_xyz_2026"]},
        )
        assert resp.status_code == 422
        _message, details = _error_payload(resp)
        assert any("reasoning_nonexistent_xyz_2026" in e for e in details)

    def test_patch_nonexistent_temporal_rejected_422(self, corrections_app):
        app, repo = corrections_app
        _seed(repo, "corr_temporal_itest", "region_arkaim")
        client = TestClient(app)

        resp = client.patch(
            "/knowledge/corrections/corr_temporal_itest",
            json={"temporal_reference_ids": ["temporal_nonexistent_xyz_2026"]},
        )
        assert resp.status_code == 422
        _message, details = _error_payload(resp)
        assert any("temporal_nonexistent_xyz_2026" in e for e in details)

    def test_patch_foreign_temporal_rejected_422(self, corrections_app):
        """Temporal-узел чужого контекста (entity_ids не содержит субъект)."""
        from core.routes.correction_lookups import WorldTemporalLookup

        lookup = WorldTemporalLookup()
        if not lookup.exists("temporal_satya_yuga"):
            pytest.skip("узел temporal_satya_yuga отсутствует в WorldModel")
        if lookup.exists("temporal_satya_yuga", "region_arkaim"):
            pytest.skip("узел не является entity-scoped в текущих данных")

        app, repo = corrections_app
        _seed(repo, "corr_foreign_itest", "region_arkaim")
        client = TestClient(app)

        resp = client.patch(
            "/knowledge/corrections/corr_foreign_itest",
            json={"temporal_reference_ids": ["temporal_satya_yuga"]},
        )
        assert resp.status_code == 422
        _message, details = _error_payload(resp)
        assert any("temporal_satya_yuga" in e for e in details)

    def test_patch_valid_global_temporal_and_reason_change_passes(self, corrections_app):
        app, repo = corrections_app
        _seed(repo, "corr_valid_itest", "world_model")
        client = TestClient(app)

        resp = client.patch(
            "/knowledge/corrections/corr_valid_itest",
            json={
                "reason": "уточнение формулировки",
                "temporal_reference_ids": ["temporal_today"],
            },
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["reason"] == "уточнение формулировки"
        assert body["temporal_reference_ids"] == ["temporal_today"]
        # PENDING не меняется, метаданные решения не появляются
        assert body["status"] == "PENDING"
        assert body["decision_by"] is None
        assert body["decided_at"] is None

    def test_patch_invalid_id_keeps_record_unchanged(self, corrections_app):
        """Ошибка валидации не сохраняет частичных изменений (данные не теряются)."""
        app, repo = corrections_app
        _seed(repo, "corr_atomic_itest", "region_arkaim")
        client = TestClient(app)

        resp = client.patch(
            "/knowledge/corrections/corr_atomic_itest",
            json={
                "reason": "новая причина",
                "superseded_claim_ids": ["claim_nonexistent_xyz_2026"],
            },
        )
        assert resp.status_code == 422
        stored = repo.get("corr_atomic_itest")
        assert stored is not None
        assert stored.reason == "integration test"  # не записано
        assert stored.superseded_claim_ids == []

    def test_patch_not_found_returns_404(self, corrections_app):
        app, _repo = corrections_app
        client = TestClient(app)
        resp = client.patch("/knowledge/corrections/corr_missing_itest", json={"reason": "x"})
        assert resp.status_code == 404


class TestCorrectionRbac:
    def test_reader_cannot_patch(self, corrections_app):
        app, repo = corrections_app
        _seed(repo, "corr_rbac_reader", "world_model")
        client = TestClient(app)

        saved = app.dependency_overrides.get(get_current_user)
        app.dependency_overrides[get_current_user] = _reader_user
        try:
            resp = client.patch("/knowledge/corrections/corr_rbac_reader", json={"reason": "x"})
            assert resp.status_code == 403
        finally:
            if saved is not None:
                app.dependency_overrides[get_current_user] = saved
            else:
                app.dependency_overrides.pop(get_current_user, None)

        # запись не изменена
        assert repo.get("corr_rbac_reader").reason == "integration test"

    def test_editor_can_patch(self, corrections_app):
        app, repo = corrections_app
        _seed(repo, "corr_rbac_editor", "world_model")
        client = TestClient(app)

        saved = app.dependency_overrides.get(get_current_user)
        app.dependency_overrides[get_current_user] = _editor_user
        try:
            resp = client.patch("/knowledge/corrections/corr_rbac_editor", json={"reason": "от редактора"})
            assert resp.status_code == 200, resp.text
        finally:
            if saved is not None:
                app.dependency_overrides[get_current_user] = saved
            else:
                app.dependency_overrides.pop(get_current_user, None)

        assert repo.get("corr_rbac_editor").reason == "от редактора"

    def test_reader_cannot_delete(self, corrections_app):
        app, repo = corrections_app
        _seed(repo, "corr_rbac_delete", "world_model")
        client = TestClient(app)

        saved = app.dependency_overrides.get(get_current_user)
        app.dependency_overrides[get_current_user] = _reader_user
        try:
            resp = client.delete("/knowledge/corrections/corr_rbac_delete")
            assert resp.status_code == 403
        finally:
            if saved is not None:
                app.dependency_overrides[get_current_user] = saved
            else:
                app.dependency_overrides.pop(get_current_user, None)

        assert repo.get("corr_rbac_delete") is not None
