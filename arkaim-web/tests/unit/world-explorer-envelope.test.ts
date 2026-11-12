/**
 * World Explorer — соответствие контракта реестру конвертов.
 *
 * Тот же класс ошибок, что и в World Development: бэкенд отдаёт
 * конверт {ok, data}, а маршрут не внесён в ENVELOPE_MAP — фронтенд
 * получает сырой конверт вместо данных, и это видно только по
 * неработающей функции, без ошибки в консоли.
 *
 * Проверенные по коду маршруты (core/CORE/narrative_engine/api_routes.py):
 *   GET /book/world-explorer/best-paths  → {ok, data}
 *   GET /book/world-explorer/cache/stats → {ok, data}
 */

import { describe, it, expect } from 'vitest';

import { envelopeOf } from '@/shared/api/envelope';

describe('ENVELOPE_MAP — World Explorer', () => {
  it('best-paths зарегистрирован как enveloped', () => {
    expect(envelopeOf('GET', '/book/world-explorer/best-paths')).toBe('enveloped');
  });

  it('cache/stats зарегистрирован как enveloped', () => {
    expect(envelopeOf('GET', '/book/world-explorer/cache/stats')).toBe('enveloped');
  });

  it('маршруты без data остаются direct', () => {
    // Эти три возвращают {ok, id} БЕЗ data — разворачивать нечего.
    expect(envelopeOf('POST', '/book/world-explorer/history')).toBe('direct');
    expect(envelopeOf('POST', '/book/world-explorer/feedback')).toBe('direct');
    expect(envelopeOf('DELETE', '/book/world-explorer/history/expl_1')).toBe('direct');
  });
});
