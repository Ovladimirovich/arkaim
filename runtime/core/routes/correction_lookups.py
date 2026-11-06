"""Реальные lookup-адаптеры для строгой валидации ID-ссылок коррекций (M7, Вариант А).

Подключает ``CorrectionIdValidator`` к уже существующим реестрам Knowledge Core.
Новых механизмов поиска знаний здесь НЕ создаётся — адаптеры читают те же
источники, что и существующие API:

  субъект   → KnowledgeCardBuilder._resolve_entity + WorldKnowledgeResolver
              + WorldModel (метаконтекст ``world_model``)
  claims    → Knowledge Card (тот же мост ``_card_claim_id``, что в
              GET /knowledge/cards/{id}) + M17 ClaimTemporalLinker
  evidence  → Knowledge Card evidence-projection + EvidenceRepository (M2)
  reasoning → ReasoningRepository (принадлежность контексту проверяет
              валидатор по subject_id / metadata.subjects)
  temporal  → canonical temporal nodes WorldModel — тот же источник, что
              GET /book/temporal/nodes (эпохи + temporal_today)

Честные границы (без имитации проверок):
  * Источник недоступен → ссылка считается несуществующей (fail-closed)
    с warning в логе: мы никогда не сообщаем «проверено» без проверки.
  * ``subject_id=world_model`` — метаконтекст WorldModel: существование
    проверяется, принадлежность не ограничена (он не «чужой» контекст
    для системы в целом).
  * Глобального реестра claims нет (ProvenanceRegistry в рантайме не
    заполняется), поэтому claim, которого нет в карточке субъекта и который
    не подтверждён M17-линкером, в этом контексте считается несуществующим.
  * Записи EvidenceRepository без привязки к субъекту глобальны; их store
    подключается только если каталог уже существует (иначе конструктор
    создал бы каталог как побочный эффект валидации).
  * Производные индексы кэшируются на короткий TTL: источники меняются редко
    (M10 / расширение знаний), а сбор карточки стоит ~1–3 c.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any, Callable

log = logging.getLogger("routes.correction_lookups")

#: Метаконтекст WorldModel: существует, пока загружается WORLD_MODEL.
GLOBAL_SUBJECT = "world_model"

#: TTL производных индексов (сек). Достаточно, чтобы правка одного исправления
#: не пересобирала карточку на каждый запрос; данные меняются редко.
_CACHE_TTL = 60.0

# subject_id → (timestamp, claim_ids, evidence_ids)
_card_cache: dict[str, tuple[float, frozenset[str], frozenset[str]]] = {}
# (timestamp, node_id → entity_ids, ok)
_temporal_cache: tuple[float, dict[str, list[str]], bool] | None = None
# (timestamp, claim_id → temporal_node_ids)
_linker_cache: tuple[float, dict[str, list[str]]] | None = None


def clear_caches() -> None:
    """Сбросить кэши индексов (используется в тестах)."""
    _card_cache.clear()
    global _temporal_cache, _linker_cache
    _temporal_cache = None
    _linker_cache = None


# ── Индексы источников ────────────────────────────────────────────────────────


def _temporal_index() -> tuple[dict[str, list[str]], bool]:
    """Canonical temporal nodes: node_id → entity_ids. Второй элемент — ok.

    Источник тот же, что у GET /book/temporal/nodes: эпохи WorldModel
    (``temporal_{epoch.id}``) + canonical anchor ``temporal_today``.
    ok=False означает, что WORLD_MODEL недоступен (fail-closed).
    """
    global _temporal_cache
    now = time.monotonic()
    if _temporal_cache is not None and now - _temporal_cache[0] < _CACHE_TTL:
        return _temporal_cache[1], _temporal_cache[2]

    nodes: dict[str, list[str]] = {}
    ok = False
    try:
        from narrative_engine.temporal.node import TemporalNode
        from narrative_engine.world_model import WorldModel

        wm = WorldModel.load()
        for epoch in wm.get_epochs():
            node = wm.get_temporal_node(epoch.id)
            if node and node.get("id"):
                nodes[str(node["id"])] = [str(v) for v in (node.get("entity_ids") or [])]
        anchor = TemporalNode.present_anchor().to_dict()
        if anchor.get("id"):
            nodes[str(anchor["id"])] = [str(v) for v in (anchor.get("entity_ids") or [])]
        ok = True
    except Exception as exc:
        log.warning("temporal_index_unavailable error=%s", exc)

    _temporal_cache = (now, nodes, ok)
    return nodes, ok


def _linker_claim_nodes() -> dict[str, list[str]]:
    """M17: claim_id → temporal_node_ids (подтверждённые связи, без эвристик)."""
    global _linker_cache
    now = time.monotonic()
    if _linker_cache is not None and now - _linker_cache[0] < _CACHE_TTL:
        return _linker_cache[1]

    mapping: dict[str, list[str]] = {}
    try:
        from knowledge.claim_temporal_linker import ClaimTemporalLinker

        for link in ClaimTemporalLinker.from_json().links:
            if link.claim_id and link.temporal_node_id:
                mapping.setdefault(link.claim_id, []).append(link.temporal_node_id)
    except Exception as exc:
        log.warning("claim_temporal_linker_unavailable error=%s", exc)

    _linker_cache = (now, mapping)
    return mapping


def _card_index(subject_id: str) -> tuple[frozenset[str], frozenset[str]]:
    """(claim_ids, evidence_ids) карточки субъекта — кэш TTL.

    Claim-id берётся тем же мостом ``_card_claim_id``, что и API
    /knowledge/cards (без дублирования логики и расхождения контрактов);
    evidence — та же M2-projection, что показывается в карточке.
    """
    key = str(subject_id or "")
    now = time.monotonic()
    cached = _card_cache.get(key)
    if cached is not None and now - cached[0] < _CACHE_TTL:
        return cached[1], cached[2]

    claim_ids: set[str] = set()
    evidence_ids: set[str] = set()
    try:
        from core.routes import knowledge_cards as card_routes
        from knowledge_card import get_card_builder

        payload = get_card_builder().build(key).to_dict()
        for source in payload.get("sources", []):
            for claim in source.get("claims", []) or []:
                claim_id = card_routes._card_claim_id(claim)
                if claim_id:
                    claim_ids.add(str(claim_id))
        for row in card_routes._evidence_projection(payload):
            evidence_id = row.get("evidence_id") if isinstance(row, dict) else None
            if evidence_id:
                evidence_ids.add(str(evidence_id))
    except Exception as exc:
        # Ошибку не кэшируем: следующая попытка сможет построить карточку.
        log.warning("card_index_unavailable subject=%s error=%s", key, exc)
        return frozenset(), frozenset()

    _card_cache[key] = (now, frozenset(claim_ids), frozenset(evidence_ids))
    return frozenset(claim_ids), frozenset(evidence_ids)


def _entity_ids_allow(entity_ids: list[str], subject_id: str) -> bool:
    """Принадлежит ли узел/ссылка контексту субъекта.

    * Пустые entity_ids → глобальный объект (доступен любому контексту).
    * ``world_model`` → метаконтекст WorldModel, принадлежность не ограничена.
    * Иначе subject должен входить в entity_ids.
    """
    if not entity_ids:
        return True
    if not subject_id or subject_id == GLOBAL_SUBJECT:
        return True
    return subject_id in entity_ids


def _persisted_evidence_exists(evidence_id: str) -> bool:
    """Существует ли evidence в персистентном EvidenceRepository (M2).

    Кatalog подключается только если его каталог уже существует: конструктор
    репозитория создаёт каталог (mkdir), а валидация не должна порождать
    файлы в репозитории как побочный эффект. Сегодня store отсутствует —
    evidence берётся из проекции карточки; store подключится сам, как только
    M2 начнёт записывать записи.
    """
    try:
        from evidence.repository import OS_DATA_DIR, EvidenceRepository

        if not (Path(OS_DATA_DIR) / "evidence").is_dir():
            return False
        return EvidenceRepository().find(evidence_id) is not None
    except Exception as exc:
        log.warning("evidence_repository_unavailable id=%s error=%s", evidence_id, exc)
        return False


# ── Lookup-адаптеры (протоколы knowledge.id_validation) ───────────────────────


class CardClaimLookup:
    """Claim существует в контексте субъекта: карточка субъекта ∪ M17-линкер.

    M17-claims (book-level, подтверждённые temporal-связью) не привязаны к
    карточке — их принадлежность определяется через entity_ids temporal-узла.
    """

    def __init__(
        self,
        card_index: Callable[[str], tuple[frozenset[str], frozenset[str]]] | None = None,
        linker_claims: Callable[[], dict[str, list[str]]] | None = None,
    ):
        self._card_index = card_index or _card_index
        self._linker_claims = linker_claims or _linker_claim_nodes

    def exists(self, claim_id: str, subject_id: str | None = None) -> bool:
        claim = str(claim_id or "")
        subject = str(subject_id or "")
        card_claims, _ = self._card_index(subject)
        if claim in card_claims:
            return True
        nodes = self._linker_claims().get(claim)
        if not nodes:
            return False
        index, ok = _temporal_index()
        if not ok:
            return False
        return any(node_id in index and _entity_ids_allow(index[node_id], subject) for node_id in nodes)


class CardEvidenceLookup:
    """Evidence существует в контексте субъекта: проекция карточки ∪ M2-store."""

    def __init__(
        self,
        card_index: Callable[[str], tuple[frozenset[str], frozenset[str]]] | None = None,
        persisted_find: Callable[[str], bool] | None = None,
    ):
        self._card_index = card_index or _card_index
        self._persisted_find = persisted_find or _persisted_evidence_exists

    def exists(self, evidence_id: str, subject_id: str | None = None) -> bool:
        evidence = str(evidence_id or "")
        subject = str(subject_id or "")
        _, card_evidence = self._card_index(subject)
        if evidence in card_evidence:
            return True
        return bool(self._persisted_find(evidence))


class WorldTemporalLookup:
    """Canonical temporal-узел WorldModel + принадлежность контексту."""

    def __init__(self, index: Callable[[], tuple[dict[str, list[str]], bool]] | None = None):
        self._index = index or _temporal_index

    def exists(self, temporal_id: str, subject_id: str | None = None) -> bool:
        node_id = str(temporal_id or "")
        subject = str(subject_id or "")
        nodes, ok = self._index()
        if not ok or node_id not in nodes:
            return False
        return _entity_ids_allow(nodes[node_id], subject)


class RepositoryReasoningLookup:
    """ReasoningRepository: запись по ID (существование + контекст записи).

    Принадлежность контексту проверяет валидатор по ``subject_id`` /
    ``metadata.subjects`` — здесь только чтение существующего реестра.
    """

    def __init__(self, repo: Any | None = None):
        self._repo = repo

    def _repository(self) -> Any:
        if self._repo is None:
            # Переиспользуем существующую DI-фабрику M6 (та же, что у
            # POST/GET /knowledge/reasoning) — не создаём второй способ
            # получить репозиторий и не дублируем путь к каталогу.
            from core.routes.reasoning import get_reasoning_repository

            self._repo = get_reasoning_repository()
        return self._repo

    def get(self, reasoning_id: str) -> Any | None:
        try:
            return self._repository().get(str(reasoning_id or ""))
        except Exception as exc:
            log.warning("reasoning_lookup_unavailable id=%s error=%s", reasoning_id, exc)
            return None


# ── Существование субъекта (контекста знания) ────────────────────────────────


def subject_exists(subject_id: str) -> bool:
    """Существует ли контекст знания, к которому относится коррекция.

    Порядок: метаконтекст ``world_model`` → та же entity-resolution, что
    использует Knowledge Card (``_resolve_entity`` — публичного эквивалента
    нет, метод не меняется) → WorldKnowledgeResolver (M3). Каждый шаг —
    существующий механизм, своего поиска не изобретаем.
    """
    sid = str(subject_id or "").strip()
    if not sid:
        return False

    if sid == GLOBAL_SUBJECT:
        # Метаконтекст существует, пока загружается WORLD_MODEL.
        _nodes, ok = _temporal_index()
        return ok

    try:
        from knowledge_card import get_card_builder

        if get_card_builder()._resolve_entity(sid) is not None:
            return True
    except Exception as exc:
        log.warning("subject_card_resolve_failed subject=%s error=%s", sid, exc)

    try:
        from knowledge.world_resolver import WorldKnowledgeResolver
        from schemas.world_reference import WorldReferenceStatus

        reference = WorldKnowledgeResolver().resolve(sid)
        return reference.status == WorldReferenceStatus.RESOLVED
    except Exception as exc:
        log.warning("subject_world_resolve_failed subject=%s error=%s", sid, exc)
        return False


__all__ = [
    "GLOBAL_SUBJECT",
    "CardClaimLookup",
    "CardEvidenceLookup",
    "WorldTemporalLookup",
    "RepositoryReasoningLookup",
    "subject_exists",
    "clear_caches",
]
