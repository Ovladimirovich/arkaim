/**
 * contracts/world-development.ts — World Development API (Этап C: авторское управление).
 *
 * Live-факт: все endpoints enveloped {ok, data}.
 * Backend: runtime/core/routes/world_development.py (prefix /book/world-development).
 * RBAC: reader — просмотр; editor/admin — создание, решения.
 */

import { apiCall } from '../client';

/** Тип элемента расширенного мира. */
export type WDElementType =
  | 'PERSON'
  | 'PLACE'
  | 'EVENT'
  | 'ARTIFACT'
  | 'IMAGE'
  | 'CONCEPT';

/** Статус элемента. */
export type WDElementStatus = 'proposed' | 'accepted' | 'rejected' | 'modified';

/** Категория происхождения утверждения. */
export type WDProvenanceCategory = 'SOURCE' | 'AUTHOR_INTENT' | 'INFERRED' | 'HYPOTHESIS' | 'DEVELOPED';

/** Действие автора. */
export type WDDecisionAction = 'propose' | 'accept' | 'reject' | 'modify';

/** Честное состояние подтверждения утверждения. */
export type WDVerificationStatus =
  | 'SUPPORTED'
  | 'PARTIAL'
  | 'UNVERIFIED'
  | 'CONFLICT'
  | 'NOT_APPLICABLE';

/**
 * Природа утверждения — не смешивается с происхождением.
 *
 * ENTITY — утверждение называет самостоятельный объект мира.
 * ATTRIBUTE — утверждение фиксирует характеристику объекта
 * (слово в книге не доказывает, что это отдельная сущность).
 * RELATION — утверждение фиксирует связь между объектами.
 */
export type WDClaimKind = 'ENTITY' | 'ATTRIBUTE' | 'RELATION';

/** Утверждение элемента. */
export interface WDClaim {
  id: string;
  /** Составной адрес: идентификатор элемента-владельца. */
  element_id?: string;
  /** Составной адрес целиком: `${element_id}:${id}`. */
  claim_ref?: string;
  text: string;
  provenance: WDProvenanceCategory;
  /** Природа утверждения: сущность, характеристика или связь. */
  kind?: WDClaimKind;
  confidence: number;
  source_ref: string;
  notes?: string;
  /** Точный опорный фрагмент, на котором держится связь с источником. */
  evidence_span?: string;
  /** Что фрагмент подтверждает и чего он не подтверждает. */
  evidence_scope?: string;
  /** Явное основание вывода. Ссылка на сцену сама по себе основанием не является. */
  evidence_basis?: string;
  /** Состояние подтверждения. */
  verification_status?: WDVerificationStatus;
  /** Назначенный автором владелец — только для признаков. */
  owner_element_id?: string | null;
  /** Почему автор считает владельцем именно этот элемент. */
  owner_basis?: string | null;
  owner_decided_at?: string | null;
  owner_decided_by?: string | null;
}

/** Решение автора по владельцу признака. */
export interface WDOwnerDecision {
  owner_element_id?: string | null;
  basis: string;
  decided_at?: string | null;
  decided_by: string;
  decided: boolean;
}

/** Пункт пилота авторской разметки. */
export interface WDOwnerPilotItem {
  id: string;
  characteristic: string;
  anchor: string;
  paragraph_ref: string;
  paragraph_id: string;
  chapter_id: string;
  sentence: string;
  evidence_scope: string;
  /** Подсказки — элементы, найденные рядом. Не решения. */
  suggestions: string[];
  suggestion_note: string;
  decision: WDOwnerDecision;
  decision_state: string;
}

/** Авторское решение. */
export interface WDDecision {
  version: number;
  action: WDDecisionAction;
  by: string;
  at?: string;
  note?: string;
}

/** Исходная сцена элемента. */
export interface WDSourceScene {
  chapter?: string;
  paragraph?: string;
  text: string;
  source: string;
}

/** Краткая сводка элемента (для списка). */
export interface WDElementSummary {
  id: string;
  type: WDElementType;
  name: string;
  /** Природа элемента: сущность, характеристика или связь. */
  nature?: WDClaimKind;
  status: WDElementStatus;
  /** Состояние записи в контуре: proposed | accepted | rejected | superseded. */
  lifecycle_status?: 'proposed' | 'accepted' | 'rejected' | 'superseded';
  version: number;
  claims_count: number;
  links_count: number;
  author_constraints_count: number;
  decisions_count: number;
  created_at?: string;
  updated_at?: string;
  source_scene: WDSourceScene;
}

/** Структурированная запись авторского намерения (AUTHOR_INTENT.json). */
export interface WDAuthorIntent {
  id: string;
  text: string;
  scope: string;
  related_elements: string[];
  related_scenes: Array<{ chapter_id?: string; paragraph_id?: string; text?: string }>;
  author_constraints: string[];
  status: string;
  decisions: Array<{ version: number; action: string; by: string; at?: string; note?: string }>;
}

/** Полная карточка элемента. */
export interface WDElementDetail extends WDElementSummary {
  claims: WDClaim[];
  links: Array<{ target_element_id: string; relation: string; notes?: string }>;
  decisions: WDDecision[];
  /** Ссылки на записи AUTHOR_INTENT (author_intent:<id>). */
  author_constraints: string[];
  /** Разрешённые записи AUTHOR_INTENT для отображения. */
  author_intents?: WDAuthorIntent[];
}

/** Список элементов. */
export interface WDElementList {
  elements: WDElementSummary[];
  total: number;
  status_filter?: string;
  /** Показаны ли выведенные из оборота записи. */
  include_inactive?: boolean;
  /** Сколько элементов в активном контуре. */
  active_total?: number;
  /** Сколько записей на диске, включая выведенные. */
  records_total?: number;
}

/** Запрос создания элемента вручную. */
export interface WDCreateElementRequest {
  type: WDElementType;
  name: string;
  source_scene_chapter?: string;
  source_scene_paragraph?: string;
  source_scene_text: string;
  source?: string;
  author_constraints?: string[];
}

/** Запрос извлечения из сцены. */
export interface WDExtractSceneRequest {
  scene_text: string;
  chapter?: string;
  paragraph?: string;
  source?: string;
}

/** Извлечённый элемент. */
export interface WDExtractedElement {
  id: string;
  record_id: string;
  type: WDElementType;
  name: string;
  kind: 'entity' | 'attribute' | 'image';
  status: WDElementStatus;
}

/** Результат извлечения. */
export interface WDExtractSceneResponse {
  scene_text: string;
  elements: WDExtractedElement[];
  total: number;
  unresolved: string[];
}

/** Добавление claim. */
export interface WDAddClaimRequest {
  text: string;
  provenance: WDProvenanceCategory;
  /** Природа утверждения: сущность, характеристика или связь. */
  kind?: WDClaimKind;
  confidence?: number;
  source_ref?: string;
  notes?: string;
  /** Явное основание вывода. Обязательно для INFERRED. */
  evidence_basis?: string;
}

/** Добавление связи. */
export interface WDAddLinkRequest {
  target_element_id: string;
  relation: string;
  notes?: string;
}

/** Решение автора. */
export interface WDDecisionRequest {
  action: WDDecisionAction;
  by?: string;
  note?: string;
}

/** Исследование контекста. */
export interface WDResearchRequest {
  element_id: string;
}

/** Проверка согласованности. */
export interface WDConsistencyRequest {
  element_id: string;
}

/** Результат проверки согласованности (один чекер). */
export interface WDConsistencyCheck {
  checker: string;
  passed: boolean;
  score: number;
  details: string;
  violations: string[];
  warnings: string[];
  recommendations: string[];
}

/** Полный отчёт согласованности. */
export interface WDConsistencyReport {
  element_id: string;
  element_name: string;
  element_type: WDElementType;
  is_consistent: boolean;
  overall_score: number;
  checks: WDConsistencyCheck[];
  recommendations: string[];
}

/** Исследование контекста. */
export interface WDResearchContext {
  element_id: string;
  element_name: string;
  element_type: WDElementType;
  element_kind: string;
  /** Найдены ли книжные фрагменты, действительно упоминающие элемент. */
  context_found?: boolean;
  /** Честное пояснение по найденному (или ненайденному) контексту. */
  context_note?: string;
  book_claims: Array<Record<string, unknown>>;
  genome_claims: Array<Record<string, unknown>>;
  world_claims: Array<Record<string, unknown>>;
  archaeology_claims: Array<Record<string, unknown>>;
  related_entities: Array<Record<string, unknown>>;
  unresolved: string[];
}

// ── API ──────────────────────────────────────────────────────────

export function listElements(
  status?: WDElementStatus,
  limit = 50,
  includeInactive = false,
): Promise<WDElementList> {
  const params = new URLSearchParams();
  if (status) params.set('status', status);
  if (includeInactive) params.set('include_inactive', 'true');
  params.set('limit', String(limit));
  const qs = params.toString();
  return apiCall<WDElementList>(
    'GET',
    `/book/world-development/elements${qs ? `?${qs}` : ''}`,
  );
}

export function getElement(elementId: string): Promise<WDElementDetail> {
  return apiCall<WDElementDetail>(
    'GET',
    `/book/world-development/elements/${encodeURIComponent(elementId)}`,
  );
}

export function createElement(req: WDCreateElementRequest): Promise<{ id: string; record_id: string; status: string; summary: WDElementSummary }> {
  return apiCall('POST', '/book/world-development/elements', { method: 'POST', body: req });
}

export function extractScene(req: WDExtractSceneRequest): Promise<WDExtractSceneResponse> {
  return apiCall('POST', '/book/world-development/extract', { method: 'POST', body: req });
}

export function addClaim(
  elementId: string,
  req: WDAddClaimRequest,
): Promise<{ element_id: string; claims_count: number; last_claim: WDAddClaimRequest }> {
  return apiCall(
    'POST',
    `/book/world-development/elements/${encodeURIComponent(elementId)}/claims`,
    { method: 'POST', body: req },
  );
}

export function addLink(
  elementId: string,
  req: WDAddLinkRequest,
): Promise<{ element_id: string; target_element_id: string; relation: string; links_count: number }> {
  return apiCall(
    'POST',
    `/book/world-development/elements/${encodeURIComponent(elementId)}/links`,
    { method: 'POST', body: req },
  );
}

export function elementDecision(
  elementId: string,
  action: WDDecisionAction,
  req: WDDecisionRequest,
): Promise<{ element_id: string; action: WDDecisionAction; status: WDElementStatus; version: number; decision?: WDDecision }> {
  return apiCall(
    'POST',
    `/book/world-development/elements/${encodeURIComponent(elementId)}/decisions/${encodeURIComponent(action)}`,
    { method: 'POST', body: req },
  );
}

/** Назначение владельца: элемент-владелец либо «без владельца». */
export interface WDOwnerAssignRequest {
  owner_element_id?: string | null;
  basis?: string;
  by?: string;
}

/** Пилот авторской разметки. */
export interface WDOwnerPilot {
  items: WDOwnerPilotItem[];
  total: number;
  decided: number;
  with_owner: number;
  owner_options: Array<{ id: string; name: string; type: string }>;
}

/** Назначить владельца признака. */
export function assignClaimOwner(
  elementId: string,
  claimId: string,
  req: WDOwnerAssignRequest,
): Promise<WDClaim> {
  return apiCall<WDClaim>(
    'POST',
    `/book/world-development/elements/${encodeURIComponent(elementId)}/claims/${encodeURIComponent(claimId)}/owner`,
    { method: 'POST', body: req },
  );
}

/** Отменить назначение владельца. */
export function clearClaimOwner(
  elementId: string,
  claimId: string,
): Promise<WDClaim> {
  return apiCall<WDClaim>(
    'DELETE',
    `/book/world-development/elements/${encodeURIComponent(elementId)}/claims/${encodeURIComponent(claimId)}/owner`,
  );
}

/** Пункты пилота авторской разметки. */
export function listPilotOwners(): Promise<WDOwnerPilot> {
  return apiCall<WDOwnerPilot>('GET', '/book/world-development/pilot/owners');
}

/** Сохранить решение автора по пункту пилота. */
export function savePilotOwner(
  itemId: string,
  req: WDOwnerAssignRequest,
): Promise<WDOwnerPilotItem> {
  return apiCall<WDOwnerPilotItem>(
    'POST',
    `/book/world-development/pilot/owners/${encodeURIComponent(itemId)}`,
    { method: 'POST', body: req },
  );
}

/** Отменить решение по пункту пилота. */
export function cancelPilotOwner(itemId: string): Promise<WDOwnerPilotItem> {
  return apiCall<WDOwnerPilotItem>(
    'DELETE',
    `/book/world-development/pilot/owners/${encodeURIComponent(itemId)}`,
  );
}

export function getElementHistory(elementId: string): Promise<{
  element_id: string;
  name: string;
  current_version: number;
  current_status: WDElementStatus;
  decisions: WDDecision[];
  claims: WDClaim[];
}> {
  return apiCall(
    'GET',
    `/book/world-development/elements/${encodeURIComponent(elementId)}/history`,
  );
}

export function researchElement(
  req: WDResearchRequest,
): Promise<WDResearchContext> {
  return apiCall('POST', '/book/world-development/research', { method: 'POST', body: req });
}

export function checkConsistency(
  req: WDConsistencyRequest,
): Promise<WDConsistencyReport> {
  return apiCall('POST', '/book/world-development/consistency', { method: 'POST', body: req });
}

/** Запрос привязки авторского намерения к элементу. */
export interface AuthorConstraintRequest {
  intent_id: string;
}

/** Список авторских намерений. */
export interface AuthorIntentList {
  author_intents: WDAuthorIntent[];
}

export function listAuthorIntents(): Promise<AuthorIntentList> {
  return apiCall('GET', '/book/world-development/author-intents');
}

/** Ответ добавления авторского смыслового ограничения. */
export interface AuthorConstraintResponse {
  element_id: string;
  author_constraints: string[];
  author_constraints_count: number;
}

export function addAuthorConstraint(
  elementId: string,
  req: AuthorConstraintRequest,
): Promise<AuthorConstraintResponse> {
  return apiCall(
    'POST',
    `/book/world-development/elements/${encodeURIComponent(elementId)}/author-constraints`,
    { method: 'POST', body: req },
  );
}
