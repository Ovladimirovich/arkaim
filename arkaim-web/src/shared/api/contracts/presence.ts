/**
 * contracts/presence.ts — typed-контракты presence API (F4, F4_SPEC §3.2).
 *
 * Фактические ответы backend'а, проверенные живьём 2026-11-12:
 *   GET  /book/presence/suggestions          → direct {suggestions: PresenceSuggestion[]}
 *   GET  /book/presence/suggestions/stats    → direct {total, by_status}
 *   POST /book/presence/suggestions/{id}/view → direct {ok, suggestion}
 *   POST /book/presence/suggestions/{id}/approve → direct {ok, suggestion_id}
 *   POST /book/presence/suggestions/{id}/reject  → direct {ok, suggestion_id}
 *   GET  /book/presence/trending             → direct {trending: TrendingItem[], total}
 *
 * Прежние формы («enveloped {ok, data: …}») не соответствовали backend'у,
 * а просмотр предложения вызывался методом GET при единственном POST
 * на стороне сервера (живой ответ 405).
 *
 * RBAC: reader+ для чтения; editor+ для approve/reject.
 */

import { apiCall } from '../client';

// ── Types ──────────────────────────────────────────────────

/** Предложение читателя — форма, которую реально отдаёт backend. */
export interface PresenceSuggestion {
  id: string;
  topic: string;
  /** Почему предложение выдвинуто. */
  reason: string;
  source: string;
  status: 'pending' | 'approved' | 'rejected';
  created_at: string;
  /** Следы: сколько вопросов и откуда. */
  evidence?: Record<string, unknown>;
  /** Что автор предлагает сделать. */
  suggested_action?: string;
  author_comment?: string;
  viewed_at?: string | null;
}

/** Статистика предложений — форма, которую реально отдаёт backend. */
export interface PresenceStats {
  total: number;
  /** Счётчики по статусам: pending, approved, rejected. */
  by_status: Record<string, number>;
}

/** Ответ списка предложений. */
export interface PresenceSuggestionsResponse {
  suggestions: PresenceSuggestion[];
}

/** Ответ списка трендов. */
export interface PresenceTrendingResponse {
  trending: TrendingItem[];
  total: number;
}

export interface TrendingItem {
  topic: string;
  count: number;
  score: number;
}

// ── Functions ──────────────────────────────────────────────

/** GET /book/presence/suggestions */
export function listPresenceSuggestions(): Promise<PresenceSuggestionsResponse> {
  return apiCall('GET', '/book/presence/suggestions');
}

/** GET /book/presence/suggestions/stats */
export function getPresenceStats(): Promise<PresenceStats> {
  return apiCall('GET', '/book/presence/suggestions/stats');
}

/**
 * POST /book/presence/suggestions/{id}/view — отметка «автор посмотрел».
 *
 * Метод GET не работал: backend объявляет только POST (живой ответ 405).
 */
export function viewPresenceSuggestion(
  id: string,
): Promise<{ ok: boolean; suggestion: PresenceSuggestion }> {
  return apiCall('POST', `/book/presence/suggestions/${id}/view`, {
    method: 'POST',
    body: {},
  });
}

/** POST /book/presence/suggestions/{id}/approve — editor+ */
export function approvePresence(id: string): Promise<{ ok: boolean; suggestion_id: string }> {
  return apiCall('POST', `/book/presence/suggestions/${id}/approve`, {
    method: 'POST',
    body: {},
  });
}

/** POST /book/presence/suggestions/{id}/reject — editor+ */
export function rejectPresence(id: string): Promise<{ ok: boolean; suggestion_id: string }> {
  return apiCall('POST', `/book/presence/suggestions/${id}/reject`, {
    method: 'POST',
    body: {},
  });
}

/** GET /book/presence/trending */
export function getPresenceTrending(): Promise<PresenceTrendingResponse> {
  return apiCall('GET', '/book/presence/trending');
}
