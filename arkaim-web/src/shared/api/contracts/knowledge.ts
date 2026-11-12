/**
 * contracts/knowledge.ts — Knowledge Graph API (reader+).
 *
 * Live-факт (2026-09-15):
 *   GET /book/graph/stats       → direct {nodes, edges, node_types, relationship_types}
 *   GET /book/knowledge/search  → enveloped {ok, data: [{topic, score, data:{graph_links,cross_references,...}}], total}
 *
 * Note: graph/search returns enveloped (standard), graph/stats is direct.
 */

import { apiCall } from '../client';

// ── GET /book/graph/stats ─────────────────────────────────

export interface GraphStatsNodeTypes {
  [type: string]: number;
}

export interface GraphStatsRelationshipTypes {
  [type: string]: number;
}

export interface GraphStats {
  nodes: number;
  edges: number;
  node_types: GraphStatsNodeTypes;
  relationship_types: GraphStatsRelationshipTypes;
}

export function getGraphStats(): Promise<GraphStats> {
  return apiCall('GET', '/book/graph/stats');
}

// ── GET /book/knowledge/search ────────────────────────────

export interface KnowledgeSearchResult {
  topic: string;
  score: number;
  data: {
    topic: string;
    content: string;
    cross_references: string[];
    graph_links: string[];
    metadata?: Record<string, unknown>;
    [k: string]: unknown;
  };
}

export interface KnowledgeSearchResponse {
  ok: boolean;
  data: KnowledgeSearchResult[];
  query: string;
  type_filter: string;
  total: number;
  offset: number;
  limit: number;
}

export interface KnowledgeSearchRequest {
  q: string;
  limit?: number;
  type?: string;
  sort?: string;
}

export function searchKnowledge(req: KnowledgeSearchRequest): Promise<KnowledgeSearchResponse> {
  const params = new URLSearchParams();
  params.set('q', req.q);
  if (req.limit) params.set('limit', String(req.limit));
  if (req.type) params.set('type', req.type);
  if (req.sort) params.set('sort', req.sort);
  return apiCall('GET', `/book/knowledge/search?${params}`);
}

/**
 * M8/M9 — read-only Knowledge Trace API.
 *
 * Backend route: GET /knowledge/cards/trace/{entity_id}
 * The response is intentionally not enveloped: it is a DTO projection of the
 * existing Knowledge Card, not a new write/query contract.
 *
 * Field set mirrors runtime/core/dto/knowledge.py::KnowledgeTraceResponse:
 * claims/evidence/world/temporal/conflicts/reasoning/corrections/lineage,
 * uncertainty/limitations and pagination (offset/limit/totals/next_offset).
 */
export type TraceabilityStatus = 'COMPLETE' | 'PARTIAL' | 'UNKNOWN';

/** Evidence row as projected by _evidence_projection (runtime/core/routes/knowledge_cards.py). */
export interface KnowledgeTraceEvidence {
  source_ref: string;
  chunk_id?: string | null;
  source_title?: string | null;
  status: string;
  evidence_id?: string | null;
  reason?: string | null;
  claim_id?: string | null;
  [k: string]: unknown;
}

export interface KnowledgeTraceEvidenceLink {
  record_id: string;
  source_ref: string;
}

export interface KnowledgeTraceCorrectionLink {
  correction_id: string;
  stale_reasoning_ids: string[];
}

/** Cross-record link as projected by _trace_lineage (built from M5 conflicts only). */
export interface KnowledgeTraceLineageLink {
  conflict_id: string;
  claim_ids: string[];
  evidence_ids: string[];
  claim_links: string[];
  evidence_links: KnowledgeTraceEvidenceLink[];
  reasoning_ids: string[];
  corrections: KnowledgeTraceCorrectionLink[];
  [k: string]: unknown;
}

export interface KnowledgeTraceTotals {
  claims: number;
  evidence: number;
  conflicts: number;
  conflict_notes?: number;
  reasoning: number;
  corrections: number;
  lineage: number;
}

/**
 * Typed World reference (M3 resolver) — mirrors
 * core/CORE/schemas/world_reference.py::WorldEntityReference.
 */
export type WorldReferenceStatus = 'RESOLVED' | 'UNRESOLVED' | 'AMBIGUOUS' | 'CROSSWALK_UNAPPROVED';

export interface WorldEntityReference {
  query: string;
  canonical_id?: string | null;
  name?: string | null;
  status: WorldReferenceStatus;
  reason?: string;
  resolution_method?: string;
  world_provenance?: Record<string, unknown> | null;
}

/**
 * Typed Temporal reference (M4 resolver) — mirrors
 * core/CORE/schemas/temporal_reference.py::TemporalReference.
 */
export type TemporalReferenceStatus = 'RESOLVED' | 'UNRESOLVED' | 'UNKNOWN';
export type TemporalTimeBasis = 'WORLD_TIME' | 'SOURCE_PUBLICATION' | 'INGESTION' | 'ASSERTION';

export interface TemporalReference {
  claim_id: string;
  time_basis: TemporalTimeBasis;
  status: TemporalReferenceStatus;
  temporal_node_id?: string | null;
  event_id?: string | null;
  era_id?: string | null;
  precision?: string;
  bounds?: Record<string, unknown> | null;
  temporal_provenance?: Array<Record<string, unknown>> | null;
  reason?: string;
  resolution_method?: string;
}

export interface KnowledgeTrace {
  entity_id: string;
  status: TraceabilityStatus;
  claims: Array<Record<string, unknown>>;
  evidence: KnowledgeTraceEvidence[];
  world: Record<string, unknown>;
  world_reference?: WorldEntityReference | null;
  temporal: Array<Record<string, unknown>>;
  temporal_reference?: TemporalReference | null;
  conflicts: Array<Record<string, unknown>>;
  conflict_notes?: Array<Record<string, unknown>>;
  reasoning: Array<Record<string, unknown>>;
  corrections: Array<Record<string, unknown>>;
  lineage?: KnowledgeTraceLineageLink[];
  uncertainty: Record<string, unknown>;
  limitations: string[];
  offset: number;
  limit: number;
  totals: KnowledgeTraceTotals;
  next_offset: number | null;
}

export interface KnowledgeTraceQuery {
  offset?: number;
  limit?: number;
}

export function getKnowledgeTrace(entityId: string, query?: KnowledgeTraceQuery): Promise<KnowledgeTrace> {
  const params = new URLSearchParams();
  if (query?.offset !== undefined) params.set('offset', String(query.offset));
  if (query?.limit !== undefined) params.set('limit', String(query.limit));
  const qs = params.toString();
  return apiCall('GET', `/knowledge/cards/trace/${encodeURIComponent(entityId)}${qs ? `?${qs}` : ''}`);
}

// ── GET /knowledge/cards/{entity_id} ────────────────────────
//
// Live-факт (2026-11-05): прямой ответ (direct, ENVELOPE_MAP), DTO
// core/CORE/knowledge_card/models.py::KnowledgeCard::to_dict().
// Агрегат знаний сущности: книга + археология + производные источники,
// каждый claim сохраняет собственный provenance. Противоречия НЕ
// разрешаются — показываются как данные.

/** ProvenanceCategory — enum backend (narrative_engine/source_levels.py). */
export type ProvenanceCategoryValue =
  | 'AUTHOR_CANON'
  | 'DERIVED'
  | 'EXTERNAL_SOURCE'
  | 'RECONSTRUCTION'
  | 'HYPOTHESIS'
  | 'ARTISTIC_MODEL'
  | 'FUTURE_EXTRAPOLATION'
  | 'UNKNOWN';

/** SourceLevel — enum backend (narrative_engine/source_levels.py). */
export type SourceLevelValue =
  | 'CANON'
  | 'AUTHOR_INTERPRETATION'
  | 'HISTORICAL'
  | 'MYTHOLOGICAL'
  | 'SCIENTIFIC'
  | 'SYSTEM_INTERPRETATION'
  | 'USER_HYPOTHESIS';

/** Provenance утверждения (claim) из карточки. */
export interface KnowledgeCardProvenance {
  source_level?: SourceLevelValue | string;
  category?: ProvenanceCategoryValue | string;
  source_url?: string | null;
  source_title?: string | null;
  confidence?: number;
  added_at?: string;
  added_by?: string;
  notes?: string;
}

/** Утверждение внутри источника карточки. */
/**
 * Проекция утверждения на шесть осей единой модели (этап 2).
 *
 * Это представление, а не отдельные данные: прежние `provenance` и
 * `source_ref` остаются источником истины. Пустые значения честные —
 * отсутствие якоря означает «якоря нет».
 */
export interface KnowledgeCardAxes {
  /** Происхождение: SOURCE / AUTHOR_INTENT / INFERRED / HYPOTHESIS / DEVELOPED. */
  origin?: string | null;
  /** Природа утверждения: ENTITY / ATTRIBUTE / RELATION. */
  nature?: string | null;
  /** Состояние проверки: SUPPORTED / PARTIAL / UNVERIFIED / CONFLICT / NOT_APPLICABLE. */
  verification?: string;
  /** Допустимость: ADMISSIBLE / CONDITIONAL / NOT_ADMISSIBLE. */
  admissibility?: string;
  /** Оценка уверенности. Не заменяет доказательство. */
  confidence?: number;
  /** Точный опорный фрагмент. */
  evidence_span?: string | null;
  /** Граница подтверждения. */
  evidence_scope?: string | null;
  /** Основание вывода. */
  evidence_basis?: string | null;
  /** Значение прежней категории происхождения — как есть. */
  legacy_category?: string | null;
  /** Значение прежнего уровня источника — как есть. */
  legacy_level?: string | null;
  /** Пояснение проекции: почему ось осталась неопределённой. */
  notes?: string;
}

export interface KnowledgeCardClaim {
  text: string;
  provenance?: KnowledgeCardProvenance;
  source_ref?: string;
  chunk_id?: string;
  chapter_title?: string | null;
  notes?: string;
  /** Проекция на шесть осей единой модели. */
  axes?: KnowledgeCardAxes | null;
}

/** Агрегация по одному источнику знаний (book, archaeology, genome, …). */
export interface KnowledgeCardSource {
  source_name: string;
  provenance_category: ProvenanceCategoryValue | string;
  claim_count: number;
  claims: KnowledgeCardClaim[];
  summary?: string;
  confidence?: number;
  raw_refs?: string[];
  /** Проекция источника на шесть осей — по правилу слабейшего звена. */
  axes?: KnowledgeCardAxes | null;
}

/** Primary entity (WorldEngine/MAP_DATA) со своим provenance. */
export interface KnowledgeCardEntity {
  id: string;
  name: string;
  name_ru?: string;
  category?: string;
  description?: string;
  source?: string;
  confidence?: number;
  provenance_category?: ProvenanceCategoryValue | string;
  provenance_notes?: string | null;
  source_level?: SourceLevelValue | string;
  provenance?: {
    status?: string;
    source?: string;
    source_category?: string;
    source_level?: string;
    notes?: string;
    confidence?: number;
    source_file?: string | null;
  };
  properties?: Record<string, unknown>;
}

export interface KnowledgeCardContradiction {
  [k: string]: unknown;
}

export interface KnowledgeCardRelatedEntity {
  entity_id: string;
  relation?: string;
  [k: string]: unknown;
}

export interface KnowledgeCard {
  metadata: {
    entity_id: string;
    entity_name: string;
    source?: string;
    version?: string;
    created_at?: string;
    coverage_note?: string;
  };
  primary_entity: KnowledgeCardEntity | null;
  sources: KnowledgeCardSource[];
  relations?: Array<{ type?: string; items?: unknown; source_ref?: string; [k: string]: unknown }>;
  contradictions?: KnowledgeCardContradiction[];
  uncertainty?: { has_unknowns?: boolean; unknown_aspects?: string[] } | null;
  search_suggestions?: string[];
  related_entities?: KnowledgeCardRelatedEntity[];
  screenplay_links?: unknown[];
}

export function getKnowledgeCard(entityId: string): Promise<KnowledgeCard> {
  return apiCall('GET', `/knowledge/cards/${encodeURIComponent(entityId)}`);
}

// ── GET /knowledge/corrections ───────────────────────────────────────
//
// M7 — публичный API CorrectionRepository (runtime/core/routes/corrections.py).
// Предложения исправлений приходят из находок M10; статус PENDING — решение
// принимает человек (мутация WorldModel — только менеджер M10).

/** Статусы предложения исправления (core/CORE/schemas/correction.py::CorrectionStatus). */
export type KnowledgeCorrectionStatus = 'PENDING' | 'CONFIRMED' | 'REJECTED';

/** CorrectionRecord — одна линия исправления (M7). */
export interface KnowledgeCorrection {
  id: string;
  finding_id: string;
  status: KnowledgeCorrectionStatus;
  subject_id: string;
  superseded_claim_ids: string[];
  replacement_claim_id: string | null;
  evidence_ids: string[];
  temporal_reference_ids: string[];
  affected_reasoning_ids: string[];
  reason: string;
  decision_by: string | null;
  created_at: string;
  decided_at: string | null;
}

export interface KnowledgeCorrectionQuery {
  status?: string;
  subject_id?: string;
}

export function getKnowledgeCorrections(query?: KnowledgeCorrectionQuery): Promise<KnowledgeCorrection[]> {
  const params = new URLSearchParams();
  if (query?.status) params.set('status', query.status);
  if (query?.subject_id) params.set('subject_id', query.subject_id);
  const qs = params.toString();
  return apiCall('GET', `/knowledge/corrections${qs ? `?${qs}` : ''}`);
}

export function getKnowledgeCorrection(correctionId: string): Promise<KnowledgeCorrection> {
  return apiCall('GET', `/knowledge/corrections/${encodeURIComponent(correctionId)}`);
}

/** Решение по PENDING-исправлению: подтверждение (требует заменяющий claim) или отклонение (требует причины). */
export interface KnowledgeCorrectionDecisionInput {
  correctionId: string;
  replacementClaimId?: string;
  reason?: string;
  decisionBy: string;
  decidedAt: string;
  affectedReasoningIds?: string[];
}

export function confirmKnowledgeCorrection(input: KnowledgeCorrectionDecisionInput): Promise<KnowledgeCorrection> {
  return apiCall('POST', `/knowledge/corrections/${encodeURIComponent(input.correctionId)}/confirm`, {
    body: {
      replacement_claim_id: input.replacementClaimId ?? '',
      decision_by: input.decisionBy,
      decided_at: input.decidedAt,
      affected_reasoning_ids: input.affectedReasoningIds,
    },
  });
}

export function rejectKnowledgeCorrection(input: KnowledgeCorrectionDecisionInput & { reason: string }): Promise<KnowledgeCorrection> {
  return apiCall('POST', `/knowledge/corrections/${encodeURIComponent(input.correctionId)}/reject`, {
    body: {
      reason: input.reason,
      decision_by: input.decisionBy,
      decided_at: input.decidedAt,
      affected_reasoning_ids: input.affectedReasoningIds,
    },
  });
}

/** Создание нового исправления (PENDING-предложение, без замены claim — только M10 может подтвердить). */
export interface CreateKnowledgeCorrectionInput {
  findingId: string;
  subjectId: string;
  reason: string;
  supersededClaimIds?: string[];
  evidenceIds?: string[];
  temporalReferenceIds?: string[];
  affectedReasoningIds?: string[];
}

export function createKnowledgeCorrection(input: CreateKnowledgeCorrectionInput): Promise<KnowledgeCorrection> {
  return apiCall('POST', '/knowledge/corrections', {
    body: {
      finding_id: input.findingId,
      subject_id: input.subjectId,
      reason: input.reason,
      superseded_claim_ids: input.supersededClaimIds ?? [],
      evidence_ids: input.evidenceIds ?? [],
      temporal_reference_ids: input.temporalReferenceIds ?? [],
      affected_reasoning_ids: input.affectedReasoningIds ?? [],
    },
  });
}

/** Обновление PENDING-предложения без смены статуса (PATCH). */
export interface UpdateKnowledgeCorrectionInput {
  correctionId: string;
  reason?: string;
  supersededClaimIds?: string[];
  evidenceIds?: string[];
  temporalReferenceIds?: string[];
  affectedReasoningIds?: string[];
}

export function updateKnowledgeCorrection(input: UpdateKnowledgeCorrectionInput): Promise<KnowledgeCorrection> {
  return apiCall('PATCH', `/knowledge/corrections/${encodeURIComponent(input.correctionId)}`, {
    body: {
      reason: input.reason,
      superseded_claim_ids: input.supersededClaimIds,
      evidence_ids: input.evidenceIds,
      temporal_reference_ids: input.temporalReferenceIds,
      affected_reasoning_ids: input.affectedReasoningIds,
    },
  });
}

/** Удаление PENDING-предложения (DELETE). CONFIRMED/REJECTED-линейи не удаляются. */
export function deleteKnowledgeCorrection(correctionId: string): Promise<{ id: string; deleted: boolean }> {
  return apiCall('DELETE', `/knowledge/corrections/${encodeURIComponent(correctionId)}`);
}

// ── GET /knowledge/reasoning ────────────────────────────────────────
//
// M6 — детерминированный cross-source reasoning (DeterministicReasoner).
// Сопоставление ≥2 различных source claims; результат не может стать CANON.

/** Статусы производного вывода рассуждения (core/CORE/schemas/reasoning.py::ReasoningStatus). */
export type ReasoningStatusValue = 'RESOLVED' | 'REJECTED' | 'HYPOTHESIS';

/** Вход рассуждения: claim + привязанные evidence. */
export interface KnowledgeReasoningInput {
  claim_id: string;
  evidence_ids: string[];
}

/** ReasoningResult — производный вывод, полученный из нескольких источников. */
export interface KnowledgeReasoning {
  id: string;
  status: ReasoningStatusValue;
  output_claim_id: string;
  output_text: string;
  category: string;
  input_claims: KnowledgeReasoningInput[];
  method_id: string;
  method_version: string;
  confidence: number;
  uncertainty_reasons: string[];
  metadata?: Record<string, unknown>;
}

export interface KnowledgeReasoningQuery {
  subject_id?: string;
  status?: string;
}

export function getReasonings(query?: KnowledgeReasoningQuery): Promise<KnowledgeReasoning[]> {
  const params = new URLSearchParams();
  if (query?.subject_id) params.set('subject_id', query.subject_id);
  if (query?.status) params.set('status', query.status);
  const qs = params.toString();
  return apiCall('GET', `/knowledge/reasoning${qs ? `?${qs}` : ''}`);
}

export function getReasoning(reasoningId: string): Promise<KnowledgeReasoning> {
  return apiCall('GET', `/knowledge/reasoning/${encodeURIComponent(reasoningId)}`);
}

// ── GET /book/knowledge/autocomplete ─────────────────────────

// Backend returns data as array of tuples: [text, type, score]
export type AutocompleteRawItem = [text: string, type: 'expansion' | 'theme' | 'character' | 'symbol', score: number];

export interface AutocompleteSuggestion {
  text: string;
  type: 'expansion' | 'theme' | 'character' | 'symbol';
  score: number;
}

export interface AutocompleteResponse {
  ok: boolean;
  data: AutocompleteRawItem[];
  query: string;
}

export interface NormalizedAutocompleteResponse {
  ok: boolean;
  data: AutocompleteSuggestion[];
  query: string;
}

/**
 * Получает автодополнение и нормализует массив-кортежи в объекты.
 * apiCall/unwrap возвращает raw data (envelope stripped),
 * поэтому здесь обрабатываем уже unwrapped данные.
 */
export async function searchAutocomplete(q: string, limit: number = 8): Promise<NormalizedAutocompleteResponse> {
  const params = new URLSearchParams();
  params.set('q', q);
  params.set('limit', String(limit));
  const raw = await apiCall<AutocompleteRawItem[]>('GET', `/book/knowledge/autocomplete?${params}`);
  // raw is the unwrapped data array; wrap into NormalizedAutocompleteResponse
  return {
    ok: true,
    query: q,
    data: raw.map(([text, type, score]) => ({ text, type, score })),
  };
}
