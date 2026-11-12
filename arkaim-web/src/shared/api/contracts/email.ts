/**
 * contracts/email.ts — typed-контракты email API (F4, F4_SPEC §3.3).
 *
 * Фактические ответы backend'а, проверенные живьём 2026-11-12:
 *   GET  /book/email/drafts              → direct: массив черновиков
 *   POST /book/email/drafts/{id}/send     → direct {ok, draft_id}
 *   GET  /book/email/stats                → direct {subscribers, drafts, sender_config}
 *   POST /book/email/draft/auto           → direct {ok, draft_id, subject, status, pulse_used}
 *   POST /book/email/draft/topic/{topic}  → direct {ok, draft_id, subject}
 *
 * Прежние формы («enveloped {ok, data: …}») и метод GET на маршрутах
 * создания черновика не соответствовали backend'у: живые ответы — 405.
 *
 * RBAC: drafts — reader+; stats и создание черновика — editor+/admin+.
 */

import { apiCall } from '../client';

// ── Types ──────────────────────────────────────────────────

/** Черновик письма — форма, которую реально отдаёт backend. */
export interface EmailDraft {
  id: number | string;
  subject: string;
  /** Наблюдаемые значения: draft, pending_approval, sent, approved. */
  status: string;
  created_at: string;
  approved_at?: string;
  sent_at?: string;
}

/** Статистика подписок — форма, которую реально отдаёт backend. */
export interface EmailStats {
  subscribers: number;
  drafts: number;
  sender_config?: Record<string, unknown>;
}

/**
 * Ответ маршрутов **создания** черновика.
 *
 * Сам черновик не возвращается — только его идентификатор и тема.
 */
export interface EmailDraftCreated {
  ok: boolean;
  draft_id: string | number;
  subject: string;
  status?: string;
  pulse_used?: boolean;
}

// ── Functions ──────────────────────────────────────────────

/** GET /book/email/drafts */
export function listEmailDrafts(): Promise<EmailDraft[]> {
  return apiCall('GET', '/book/email/drafts');
}

/** POST /book/email/drafts/{id}/send — editor+ */
export function sendEmailDraft(id: string): Promise<{ ok: boolean; draft_id: string }> {
  return apiCall('POST', `/book/email/drafts/${id}/send`, {
    method: 'POST',
    body: {},
  });
}

/** GET /book/email/stats */
export function getEmailStats(): Promise<EmailStats> {
  return apiCall('GET', '/book/email/stats');
}

/**
 * POST /book/email/draft/auto — **создаёт** черновик из Pulse.
 *
 * Метод GET не работал: backend объявляет только POST (живой ответ 405).
 */
export function createAutoDraft(
  topic?: string,
  template: 'weekly' | 'deep_dive' = 'weekly',
): Promise<EmailDraftCreated> {
  return apiCall('POST', '/book/email/draft/auto', {
    method: 'POST',
    body: { topic: topic ?? null, template },
  });
}

/**
 * POST /book/email/draft/topic/{topic} — **создаёт** черновик по теме.
 *
 * Метод GET не работал: backend объявляет только POST (живой ответ 405).
 */
export function createTopicDraft(topic: string): Promise<EmailDraftCreated> {
  return apiCall('POST', `/book/email/draft/topic/${encodeURIComponent(topic)}`, {
    method: 'POST',
    body: {},
  });
}
