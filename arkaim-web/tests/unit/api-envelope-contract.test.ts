/**
 * Регрессионный тест: 15 маршрутов, найденных целевым аудитом 2026-11-12.
 *
 * Каждый маршрут проверяется дважды:
 *
 * 1. **Форма ответа** — запись в `ENVELOPE_MAP` должна совпадать с тем, что
 *    реально отдаёт backend. Несовпадение означает, что фронтенд получит
 *    сырой конверт вместо данных (или исключение вместо ответа) — и, как
 *    показал аудит, без единой ошибки в консоли.
 *
 * 2. **HTTP-метод** — контракт должен слать тот метод, который объявлен на
 *    стороне сервера. Прежние GET на маршрутах создания давали живой 405.
 *
 * Список — результат сверки OpenAPI, исходников роутеров и живых запросов.
 */

import { describe, it, expect, vi, beforeEach } from 'vitest';

import { envelopeOf } from '@/shared/api/envelope';

interface Call {
  method: string;
  path: string;
}

const calls: Call[] = [];

vi.mock('@/shared/api/client', () => ({
  apiCall: vi.fn((method: string, path: string) => {
    calls.push({ method: method.toUpperCase(), path });
    return Promise.resolve({});
  }),
}));

import * as email from '@/shared/api/contracts/email';
import * as presence from '@/shared/api/contracts/presence';

/**
 * Маршруты, форма ответа которых не совпадала с реестром.
 *
 * `direct` — backend отдаёт «просто данные» (без конверта);
 * `enveloped` — backend отдаёт конверт `{ok, data}`.
 */
const RESPONSE_SHAPE: Array<[string, string, 'direct' | 'enveloped']> = [
  // Реестр требовал конверт, а ответ прямой.
  ['GET', '/book/reader/history/stats', 'direct'],
  ['GET', '/book/presence/suggestions', 'direct'],
  ['GET', '/book/presence/suggestions/stats', 'direct'],
  ['GET', '/book/presence/trending', 'direct'],
  ['GET', '/book/email/drafts', 'direct'],
  ['GET', '/book/email/stats', 'direct'],
  // Маршруты не были внесены в реестр, хотя отдают конверт.
  ['GET', '/book/world-explorer/free-points', 'enveloped'],
  ['POST', '/book/world-explorer/explore-deep', 'enveloped'],
  ['POST', '/book/world-explorer/unified', 'enveloped'],
  ['POST', '/book/world-explorer/export', 'enveloped'],
  ['GET', '/book/memory/stats', 'enveloped'],
  ['GET', '/book/world-explorer/sources/search', 'enveloped'],
  // Фронтенд слал GET, backend объявляет POST; ответ — {ok: …} без data.
  ['POST', '/book/presence/suggestions/{suggestion_id}/view', 'direct'],
  ['POST', '/book/email/draft/auto', 'direct'],
  ['POST', '/book/email/draft/topic/{topic}', 'direct'],
];

describe('ENVELOPE_MAP — маршруты, найденные аудитом 2026-11-12', () => {
  it('список дефектов не пуст (иначе тест бессмысленен)', () => {
    expect(RESPONSE_SHAPE.length).toBe(15);
  });

  it.each(RESPONSE_SHAPE)('%s %s зарегистрирован как %s', (method, path, shape) => {
    expect(envelopeOf(method, path)).toBe(shape);
  });

  it('исправленные маршруты не остались в старом виде', () => {
    // Прежние (неверные) записи не должны вернуться.
    expect(envelopeOf('GET', '/book/email/draft/auto')).not.toBe('enveloped');
    expect(envelopeOf('GET', '/book/email/draft/topic/{topic}')).not.toBe('enveloped');
    expect(envelopeOf('GET', '/book/presence/suggestions/{suggestion_id}/view')).not.toBe(
      'enveloped',
    );
  });
});

describe('Контракты — HTTP-метод маршрутов создания', () => {
  beforeEach(() => {
    calls.length = 0;
  });

  it('черновик из Pulse создаётся методом POST', async () => {
    await email.createAutoDraft('тема');
    expect(calls).toHaveLength(1);
    expect(calls[0].method).toBe('POST');
    expect(calls[0].path).toBe('/book/email/draft/auto');
  });

  it('черновик по теме создаётся методом POST', async () => {
    await email.createTopicDraft('тема');
    expect(calls).toHaveLength(1);
    expect(calls[0].method).toBe('POST');
    expect(calls[0].path).toBe('/book/email/draft/topic/%D1%82%D0%B5%D0%BC%D0%B0');
  });

  it('просмотр предложения отмечается методом POST', async () => {
    await presence.viewPresenceSuggestion('suggest_1');
    expect(calls).toHaveLength(1);
    expect(calls[0].method).toBe('POST');
    expect(calls[0].path).toBe('/book/presence/suggestions/suggest_1/view');
  });

  it('чтение остаётся методом GET', async () => {
    await presence.listPresenceSuggestions();
    await presence.getPresenceStats();
    await presence.getPresenceTrending();
    await email.listEmailDrafts();
    await email.getEmailStats();
    expect(calls.map((c) => c.method)).toEqual(['GET', 'GET', 'GET', 'GET', 'GET']);
  });
});
