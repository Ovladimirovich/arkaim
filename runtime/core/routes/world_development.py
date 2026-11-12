"""World Development API — авторское управление расширенным миром (Этап C).

Изолированный контур: не меняет исходную книгу, канон или основной World Model.
Все данные хранятся в core/OS_DATA/world_development/ (WorldDevelopmentStore).

RBAC:
  - reader  — просмотр элементов, карточек, истории;
  - editor  — просмотр + создание элементов, accept/reject/modify;
  - admin   — просмотр + создание + решение.
"""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from auth.rbac import require_role

from world_development.models import (
    Claim,
    ClaimKind,
    ElementType,
    ProvenanceCategory,
    SourceScene,
    VerificationStatus,
    WorldDevelopmentElement,
)
from world_development.consistency import _semantic_conflict

log = logging.getLogger("routes.world_development")

router = APIRouter(
    prefix="/book/world-development",
    tags=["World Development (Author)"],
)


def _get_store():
    """Ленивый singleton WorldDevelopmentStore."""
    from world_development.store import WorldDevelopmentStore

    return WorldDevelopmentStore()


# ── Модели запросов/ответов ────────────────────────────────────


class SceneExtractRequest(BaseModel):
    scene_text: str = Field(..., min_length=1, description="Текст сцены из книги")
    chapter: Optional[str] = Field(None, description="Номер/название главы")
    paragraph: Optional[str] = Field(None, description="Номер абзаца")
    source: str = Field("book", description="Источник сцены")


class ElementClaimRequest(BaseModel):
    text: str = Field(..., min_length=1)
    provenance: str = Field("DEVELOPED", description="SOURCE | AUTHOR_INTENT | INFERRED | HYPOTHESIS | DEVELOPED")
    kind: str = Field(
        "ENTITY",
        description="Природа утверждения: ENTITY (объект) | ATTRIBUTE (характеристика) | RELATION (связь)",
    )
    confidence: float = Field(0.7, ge=0.0, le=1.0)
    source_ref: str = Field("")
    notes: Optional[str] = None
    evidence_basis: Optional[str] = Field(
        None,
        description="Явное основание вывода. Обязательно для INFERRED: ссылка на сцену сама по себе основанием не является.",
    )


class ElementLinkRequest(BaseModel):
    target_element_id: str = Field(..., min_length=1)
    relation: str = Field(..., min_length=1)
    notes: Optional[str] = None


class ElementDecisionRequest(BaseModel):
    by: str = Field("author")
    note: Optional[str] = None


class ElementCreateRequest(BaseModel):
    type: str = Field(..., description="PERSON | PLACE | EVENT | ARTIFACT | IMAGE | CONCEPT")
    name: str = Field(..., min_length=1)
    source_scene_chapter: Optional[str] = None
    source_scene_paragraph: Optional[str] = None
    source_scene_text: str = Field(..., min_length=1)
    source: str = Field("book")
    author_constraints: Optional[list[str]] = Field(None, description="Авторские смысловые ограничения")


class AuthorConstraintRequest(BaseModel):
    intent_id: str = Field(..., min_length=1, description="ID записи AUTHOR_INTENT")


class OwnerAssignRequest(BaseModel):
    """Назначение владельца признака."""

    owner_element_id: Optional[str] = Field(
        None,
        description="ID элемента-владельца; пусто — оставить характеристику без владельца",
    )
    basis: str = Field("", description="Основание решения автора")
    by: str = Field("owner", description="Кем принято решение")


class ResearchRequest(BaseModel):
    element_id: str = Field(..., min_length=1)


class ConsistencyRequest(BaseModel):
    element_id: str = Field(..., min_length=1)


# ── Вспомогательные преобразования ─────────────────────────────


def _resolve_intents(refs: list[str]) -> list[dict]:
    """Разрешить ссылки author_intent:<id> в записи AUTHOR_INTENT."""
    from world_development.author_intent import resolve_ref

    result: list[dict] = []
    for ref in refs:
        intent = resolve_ref(ref)
        if intent is not None:
            result.append(intent)
    return result


def _relevant_book_claims(ctx, element_name: str) -> list[dict]:
    """Книжные цитаты, действительно упоминающие элемент.

    Карточка знаний, если сущность в базе знаний не найдена, возвращает
    произвольные фрагменты книги. Такие цитаты не могут считаться
    подтверждением элемента и отбрасываются на уровне World Development —
    общий Knowledge Card builder не затрагивается.
    """
    from world_development.extractor import mentions_entity

    relevant: list[dict] = []
    for bc in ctx.book_claims:
        bc_text = bc.get("text", "") if isinstance(bc, dict) else str(bc)
        if bc_text and mentions_entity(bc_text, element_name):
            relevant.append(bc)
    return relevant


def _element_summary(el, lifecycle_status: Optional[str] = None) -> dict:
    return {
        "id": el.id,
        "type": el.type,
        "name": el.name,
        "nature": el.nature().value,
        "status": el.status,
        "lifecycle_status": lifecycle_status or el.status,
        "version": el.version,
        "claims_count": len(el.claims),
        "links_count": len(el.links),
        "author_constraints_count": len(el.author_constraints),
        "decisions_count": len(el.decisions),
        "created_at": el.created_at.isoformat() if el.created_at else None,
        "updated_at": el.updated_at.isoformat() if el.updated_at else None,
        "source_scene": el.source_scene,
    }


def _claim_payload(element_id: str, c: Claim) -> dict:
    """Единый формат утверждения с составным адресом.

    Утверждение адресуется парой (element_id, claim_id): идентификаторы
    claim исторически не уникальны между элементами, поэтому одного
    claim_id недостаточно. Составной адрес отдаётся и отдельным полем
    ``claim_ref``, чтобы его не приходилось собирать на стороне клиента.
    """
    return {
        "id": c.id,
        "element_id": element_id,
        "claim_ref": f"{element_id}:{c.id}",
        "text": c.text,
        "provenance": c.provenance,
        "kind": c.kind,
        "confidence": c.confidence,
        "source_ref": c.source_ref,
        "notes": c.notes,
        "evidence_span": c.evidence_span,
        "evidence_scope": c.evidence_scope,
        "evidence_basis": c.evidence_basis,
        "verification_status": c.verification_status,
        "owner_element_id": c.owner_element_id,
        "owner_basis": c.owner_basis,
        "owner_decided_at": c.owner_decided_at,
        "owner_decided_by": c.owner_decided_by,
    }


# ── Авторские намерения ─────────────────────────────────────────


@router.get("/author-intents", summary="Список структурированных авторских намерений")
async def list_author_intents(
    _: None = Depends(require_role("reader", "editor", "admin")),
):
    from world_development.author_intent import list_intents

    return {
        "ok": True,
        "data": {"author_intents": list_intents()},
    }


# ── Элементы ───────────────────────────────────────────────────


@router.get("/elements", summary="Список элементов расширенного мира")
async def list_elements(
    status: Optional[str] = Query(None, description="Фильтр по статусу: proposed/accepted/rejected/modified"),
    limit: int = Query(50, ge=1, le=200),
    include_inactive: bool = Query(
        False,
        description="Показывать и выведенные из оборота записи (rejected, superseded)",
    ),
    _: None = Depends(require_role("reader", "editor", "admin")),
):
    store = _get_store()
    if include_inactive:
        elements = store.list_elements(status=status, limit=limit)
    elif status is not None:
        elements = [
            el for el in store.list_elements(status=status, limit=limit)
            if store.record_status(el.id) in ("proposed", "accepted")
        ]
    else:
        elements = store.list_active_elements(limit=limit)
    return {
        "ok": True,
        "data": {
            "elements": [_element_summary(el, store.record_status(el.id)) for el in elements],
            "total": len(elements),
            "status_filter": status,
            "include_inactive": include_inactive,
            "active_total": len(store.list_active_elements()),
            "records_total": store.count(),
        },
    }


@router.get("/elements/{element_id}", summary="Карточка элемента")
async def get_element(
    element_id: str,
    _: None = Depends(require_role("reader", "editor", "admin")),
):
    store = _get_store()
    el = store.get_element(element_id)
    if el is None:
        raise HTTPException(404, f"Element '{element_id}' not found")
    return {
        "ok": True,
        "data": {
            "id": el.id,
            "type": el.type,
            "name": el.name,
            "status": el.status,
            "version": el.version,
            "source_scene": el.source_scene,
            "author_constraints": el.author_constraints,
            "author_intents": _resolve_intents(el.author_constraints),
            "nature": el.nature().value,
            "lifecycle_status": store.record_status(el.id) or el.status,
            "claims": [_claim_payload(el.id, c) for c in el.claims],
            "links": el.links,
            "decisions": [
                {
                    "version": d.version,
                    "action": d.action,
                    "by": d.by,
                    "at": d.at.isoformat() if d.at else None,
                    "note": d.note,
                }
                for d in el.decisions
            ],
            "created_at": el.created_at.isoformat() if el.created_at else None,
            "updated_at": el.updated_at.isoformat() if el.updated_at else None,
        },
    }


@router.post("/elements", summary="Создать элемент вручную")
async def create_element(
    req: ElementCreateRequest,
    _: None = Depends(require_role("editor", "admin")),
):

    try:
        etype = ElementType(req.type)
    except ValueError:
        raise HTTPException(400, f"Неизвестный тип элемента: {req.type}")

    el = WorldDevelopmentElement(
        type=etype,
        name=req.name,
        source_scene=SourceScene(
            chapter=req.source_scene_chapter,
            paragraph=req.source_scene_paragraph,
            text=req.source_scene_text,
            source=req.source,
        ),
        author_constraints=req.author_constraints or [],
    )
    el.add_claim(Claim(
        text=f"Элемент '{req.name}' типа {req.type} создан автором",
        provenance=ProvenanceCategory.SOURCE,
        confidence=1.0,
        source_ref=f"scene:{req.source_scene_chapter or 'unknown'}:{req.source_scene_paragraph or 'unknown'}",
    ))
    el.record_decision("propose", by="author")

    store = _get_store()
    rec = store.propose_element(el)
    return {
        "ok": True,
        "data": {
            "id": el.id,
            "record_id": rec.record_id,
            "status": rec.status,
            "summary": _element_summary(el),
        },
    }


@router.post("/extract", summary="Извлечь элементы из сцены")
async def extract_scene(
    req: SceneExtractRequest,
    _: None = Depends(require_role("editor", "admin")),
):
    from world_development.extractor import extract_from_scene

    result = extract_from_scene(
        req.scene_text,
        chapter=req.chapter,
        paragraph=req.paragraph,
        source=req.source,
    )

    store = _get_store()
    saved = []
    for el in result.all_elements():
        el.record_decision("propose", by="system")
        rec = store.propose_element(el)
        saved.append(
            {
                "id": el.id,
                "record_id": rec.record_id,
                "type": el.type,
                "name": el.name,
                "kind": ("image" if el.type == "IMAGE" else "attribute" if el.type == "CONCEPT" else "entity"),
                "status": rec.status,
            }
        )

    return {
        "ok": True,
        "data": {
            "scene_text": result.scene_text,
            "elements": saved,
            "total": len(saved),
            "unresolved": result.unresolved,
        },
    }


@router.post("/elements/{element_id}/claims", summary="Добавить утверждение элементу")
async def add_claim(
    element_id: str,
    req: ElementClaimRequest,
    _: None = Depends(require_role("editor", "admin")),
):
    from world_development.models import Claim

    try:
        prov = ProvenanceCategory(req.provenance)
    except ValueError:
        raise HTTPException(400, f"Неизвестная категория происхождения: {req.provenance}")

    try:
        claim_kind = ClaimKind(req.kind)
    except ValueError:
        raise HTTPException(400, f"Неизвестная природа утверждения: {req.kind}")

    store = _get_store()
    el = store.get_element(element_id)
    if el is None:
        raise HTTPException(404, f"Element '{element_id}' not found")

    # ── Семантическая проверка: не подменяет ли не-SOURCE утверждение исходный смысл ──
    warnings: list[str] = []
    conflict_detected = False
    if prov in (ProvenanceCategory.DEVELOPED, ProvenanceCategory.HYPOTHESIS, ProvenanceCategory.INFERRED):
        # Проверяем конфликт с существующими SOURCE-утверждениями этого элемента
        for existing in el.claims:
            if existing.provenance == ProvenanceCategory.SOURCE:
                if _semantic_conflict(req.text, existing.text):
                    conflict_detected = True
                    warnings.append(
                        f"Утверждение смыслово расходится с исходным материалом: "
                        f"'{existing.text[:60]}...' (происхождение: SOURCE)"
                    )
        # Проверяем конфликт с авторскими намерениями (ссылки разрешаются в тексты)
        from world_development.author_intent import resolve_texts

        for constraint in resolve_texts(el.author_constraints):
            if _semantic_conflict(req.text, constraint):
                conflict_detected = True
                warnings.append(
                    f"Утверждение расходится с авторским смысловым указанием: "
                    f"'{constraint[:60]}...' (происхождение: AUTHOR_INTENT)"
                )
        # Проверяем конфликт с SOURCE-утверждениями из контекста (Knowledge Cards)
        try:
            from world_development.context import research_element as _research
            ctx = _research(el)
            for bc in _relevant_book_claims(ctx, el.name):
                bc_text = bc.get("text", "") if isinstance(bc, dict) else str(bc)
                if bc_text and _semantic_conflict(req.text, bc_text):
                    conflict_detected = True
                    warnings.append(
                        f"Утверждение расходится с книгой: '{bc_text[:60]}...' "
                        f"(источник: книга)"
                    )
        except Exception:
            # Контекст недоступен — не блокируем добавление, но и не добавляем предупреждений
            pass

    if conflict_detected:
        new_status = VerificationStatus.CONFLICT
    elif prov == ProvenanceCategory.SOURCE:
        # Ручное утверждение со ссылкой на книгу не проверено автоматически.
        new_status = VerificationStatus.UNVERIFIED
    elif prov == ProvenanceCategory.INFERRED:
        # Вывод без явного основания обоснованным не считается:
        # одна ссылка на сцену основанием не является.
        basis = (req.evidence_basis or "").strip()
        if basis:
            new_status = VerificationStatus.PARTIAL
        else:
            new_status = VerificationStatus.UNVERIFIED
            warnings.append(
                "Для вывода (INFERRED) не указано явное основание: ссылка на сцену "
                "сама по себе основанием не является. Утверждение сохранено как "
                "неподтверждённое."
            )
    else:
        new_status = VerificationStatus.NOT_APPLICABLE

    scope = (
        "Утверждение добавлено вручную; автоматической проверки "
        "происхождения по фрагменту источника не выполнялось."
    )
    if claim_kind == ClaimKind.ATTRIBUTE:
        scope += (
            " Утверждение — характеристика, а не самостоятельный объект мира."
        )
    elif claim_kind == ClaimKind.RELATION:
        scope += " Утверждение — связь между объектами."

    el.add_claim(
        Claim(
            text=req.text,
            provenance=prov,
            kind=claim_kind,
            confidence=req.confidence,
            source_ref=req.source_ref,
            notes=req.notes,
            evidence_scope=scope,
            evidence_basis=(req.evidence_basis or None),
            verification_status=new_status,
        )
    )
    store.propose_element(el)  # идемпотентно: обновляет existing proposed
    return {
        "ok": True,
        "warnings": warnings,
        "data": {
            "element_id": element_id,
            "claims_count": len(el.claims),
            "last_claim": {
                "text": req.text,
                "provenance": req.provenance,
                "kind": claim_kind.value,
                "confidence": req.confidence,
                "claim_ref": f"{element_id}:{el.claims[-1].id}",
            },
        },
    }


@router.post("/elements/{element_id}/links", summary="Добавить связь между элементами")
async def add_link(
    element_id: str,
    req: ElementLinkRequest,
    _: None = Depends(require_role("editor", "admin")),
):
    store = _get_store()
    el = store.get_element(element_id)
    if el is None:
        raise HTTPException(404, f"Element '{element_id}' not found")

    # Проверяем, что целевой элемент существует
    target = store.get_element(req.target_element_id)
    if target is None:
        raise HTTPException(404, f"Target element '{req.target_element_id}' not found")

    el.add_link(req.target_element_id, req.relation, req.notes)
    store.propose_element(el)
    return {
        "ok": True,
        "data": {
            "element_id": element_id,
            "target_element_id": req.target_element_id,
            "relation": req.relation,
            "links_count": len(el.links),
        },
    }


@router.post("/elements/{element_id}/author-constraints", summary="Привязать авторское намерение к элементу")
async def add_author_constraint(
    element_id: str,
    req: AuthorConstraintRequest,
    _: None = Depends(require_role("editor", "admin")),
):
    from world_development.author_intent import get_intent, make_ref

    store = _get_store()
    el = store.get_element(element_id)
    if el is None:
        raise HTTPException(404, f"Element '{element_id}' not found")

    if get_intent(req.intent_id) is None:
        raise HTTPException(404, f"AUTHOR_INTENT '{req.intent_id}' not found")

    el.add_author_constraint(make_ref(req.intent_id))
    store.propose_element(el)
    return {
        "ok": True,
        "data": {
            "element_id": element_id,
            "author_constraints": el.author_constraints,
            "author_constraints_count": len(el.author_constraints),
        },
    }


@router.post("/elements/{element_id}/decisions/{action}", summary="Авторское решение по элементу")
async def element_decision(
    element_id: str,
    action: str,
    req: ElementDecisionRequest,
    _: None = Depends(require_role("editor", "admin")),
):
    store = _get_store()
    el = store.get_element(element_id)
    if el is None:
        raise HTTPException(404, f"Element '{element_id}' not found")

    if action == "accept":
        result = store.accept_element(element_id, by=req.by, note=req.note or "")
    elif action == "reject":
        result = store.reject_element(element_id, by=req.by, note=req.note or "")
    elif action == "modify":
        result = store.modify_element(element_id, by=req.by, note=req.note or "")
    else:
        raise HTTPException(400, f"Неизвестное действие: {action}")

    if not result.ok:
        raise HTTPException(409, result.reason or "Решение не применено")

    updated = store.get_element(element_id)
    return {
        "ok": True,
        "data": {
            "element_id": element_id,
            "action": action,
            "status": updated.status,
            "version": updated.version,
            "decision": updated.decisions[-1] if updated.decisions else None,
        },
    }


@router.get("/elements/{element_id}/history", summary="История версий и решений")
async def element_history(
    element_id: str,
    _: None = Depends(require_role("reader", "editor", "admin")),
):
    store = _get_store()
    el = store.get_element(element_id)
    if el is None:
        raise HTTPException(404, f"Element '{element_id}' not found")

    return {
        "ok": True,
        "data": {
            "element_id": element_id,
            "name": el.name,
            "current_version": el.version,
            "current_status": el.status,
            "decisions": [
                {
                    "version": d.version,
                    "action": d.action,
                    "by": d.by,
                    "at": d.at.isoformat() if d.at else None,
                    "note": d.note,
                }
                for d in el.decisions
            ],
            "claims": [_claim_payload(el.id, c) for c in el.claims],
        },
    }


# ── Исследование и проверка ────────────────────────────────────


@router.post("/research", summary="Исследовать контекст элемента")
async def research_element(
    req: ResearchRequest,
    _: None = Depends(require_role("reader", "editor", "admin")),
):
    from world_development.context import research_element as _research

    store = _get_store()
    el = store.get_element(req.element_id)
    if el is None:
        raise HTTPException(404, f"Element '{req.element_id}' not found")

    ctx = _research(el)
    book_claims = _relevant_book_claims(ctx, el.name)
    context_found = bool(book_claims)
    return {
        "ok": True,
        "data": {
            "element_id": ctx.element_id,
            "element_name": ctx.element_name,
            "element_type": ctx.element_type,
            "element_kind": ctx.element_kind,
            "context_found": context_found,
            "context_note": (
                "Книжные фрагменты, действительно упоминающие элемент."
                if context_found
                else "Подтверждающих книжных фрагментов не найдено: элемент "
                     "не упоминается в найденных фрагментах книги. Отсутствие "
                     "подтверждения не означает отсутствия упоминания."
            ),
            "book_claims": book_claims,
            "genome_claims": ctx.genome_claims,
            "world_claims": ctx.world_claims,
            "archaeology_claims": ctx.archaeology_claims,
            "related_entities": ctx.related_entities,
            "unresolved": ctx.unresolved,
        },
    }


@router.post("/consistency", summary="Проверить согласованность элемента")
async def check_consistency(
    req: ConsistencyRequest,
    _: None = Depends(require_role("reader", "editor", "admin")),
):
    from world_development.consistency import check_consistency as _check

    store = _get_store()
    el = store.get_element(req.element_id)
    if el is None:
        raise HTTPException(404, f"Element '{req.element_id}' not found")

    report = _check(el)
    return {
        "ok": True,
        "data": {
            "element_id": report.element_id,
            "element_name": report.element_name,
            "element_type": report.element_type,
            "is_consistent": report.is_consistent,
            "overall_score": report.overall_score,
            "checks": [
                {
                    "checker": c.checker,
                    "passed": c.passed,
                    "score": c.score,
                    "details": c.details,
                    "violations": c.violations,
                    "warnings": c.warnings,
                    "recommendations": c.recommendations,
                }
                for c in report.checks
            ],
            "recommendations": report.recommendations,
        },
    }


@router.post("/elements/{element_id}/claims/{claim_id}/owner", summary="Назначить владельца признака")
async def assign_owner(
    element_id: str,
    claim_id: str,
    req: OwnerAssignRequest,
    _: None = Depends(require_role("editor", "admin")),
):
    """Назначить владельца признака.

    Назначение — решение автора, отдельный слой: поля доказательства
    (якорь, граница, основание, статус проверки) не меняются.
    """
    store = _get_store()
    try:
        element = store.assign_claim_owner(
            element_id,
            claim_id,
            owner_element_id=req.owner_element_id,
            basis=req.basis,
            by=req.by,
        )
    except KeyError as exc:
        raise HTTPException(404, str(exc))
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    claim = next(c for c in element.claims if c.id == claim_id)
    return {
        "ok": True,
        "data": {
            "element_id": element_id,
            "claim_id": claim_id,
            "owner_element_id": claim.owner_element_id,
            "owner_basis": claim.owner_basis,
            "owner_decided_at": claim.owner_decided_at,
            "owner_decided_by": claim.owner_decided_by,
            "evidence_span": claim.evidence_span,
            "evidence_scope": claim.evidence_scope,
            "evidence_basis": claim.evidence_basis,
            "verification_status": claim.verification_status,
            "version": element.version,
            "decisions_count": len(element.decisions),
        },
    }


@router.delete("/elements/{element_id}/claims/{claim_id}/owner", summary="Отменить назначение владельца")
async def clear_owner(
    element_id: str,
    claim_id: str,
    _: None = Depends(require_role("editor", "admin")),
):
    """Отменить назначение: признак снова остаётся без владельца."""
    store = _get_store()
    try:
        element = store.clear_claim_owner(element_id, claim_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc))
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    claim = next(c for c in element.claims if c.id == claim_id)
    return {
        "ok": True,
        "data": {
            "element_id": element_id,
            "claim_id": claim_id,
            "owner_element_id": claim.owner_element_id,
            "evidence_span": claim.evidence_span,
            "verification_status": claim.verification_status,
        },
    }


# ── Пилот авторской разметки владельцев ───────────────────────────


@router.get("/pilot/owners", summary="Пилот разметки владельцев характеристик")
async def pilot_owners(
    _: None = Depends(require_role("reader", "editor", "admin")),
):
    """Пункты пилота: фрагмент, граница, подсказки и решение автора.

    Подсказки — подсказки: они не являются решением и ничего не сохраняют.
    """
    from world_development.owners import PilotStore

    items = PilotStore().load()
    store = _get_store()
    active = [
        {"id": el.id, "name": el.name, "type": el.type.value}
        for el in store.list_active_elements()
    ]
    return {
        "ok": True,
        "data": {
            "items": [
                {
                    **item.model_dump(mode="json"),
                    "decision_state": item.decision.describe(),
                }
                for item in items
            ],
            "total": len(items),
            "decided": sum(1 for i in items if i.decision.decided),
            "with_owner": sum(
                1 for i in items if i.decision.decided and i.decision.owner_element_id
            ),
            "owner_options": active,
        },
    }


@router.post("/pilot/owners/{item_id}", summary="Сохранить решение по пункту пилота")
async def pilot_decide(
    item_id: str,
    req: OwnerAssignRequest,
    _: None = Depends(require_role("editor", "admin")),
):
    """Сохранить решение автора: владелец либо «оставить без владельца»."""
    from world_development.owners import PilotStore

    pilot = PilotStore()
    try:
        item = pilot.decide(
            item_id,
            owner_element_id=req.owner_element_id,
            basis=req.basis,
            decided_by=req.by,
        )
    except KeyError as exc:
        raise HTTPException(404, str(exc))
    return {
        "ok": True,
        "data": {**item.model_dump(mode="json"), "decision_state": item.decision.describe()},
    }


@router.delete("/pilot/owners/{item_id}", summary="Отменить решение по пункту пилота")
async def pilot_cancel(
    item_id: str,
    _: None = Depends(require_role("editor", "admin")),
):
    """Отменить решение: пункт снова без владельца."""
    from world_development.owners import PilotStore

    pilot = PilotStore()
    try:
        item = pilot.cancel(item_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc))
    return {
        "ok": True,
        "data": {**item.model_dump(mode="json"), "decision_state": item.decision.describe()},
    }


__all__ = ["router"]
