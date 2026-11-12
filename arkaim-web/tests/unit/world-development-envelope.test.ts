/**
 * World Development — соответствие контракта реестру конвертов.
 *
 * Бэкенд раздела отдаёт все маршруты конвертом `{ok, data}` (это же
 * зафиксировано в шапке контракта). Если маршрут не внесён в ENVELOPE_MAP,
 * фронтенд получает сырой конверт вместо данных.
 *
 * Симптом тихий: панель разметки владельцев просто не отрисовалась, а в
 * консоли не было ни одной ошибки. Тест закрывает весь класс ошибок:
 * любой вызов контракта раздела World Development обязан быть
 * зарегистрирован как 'enveloped'.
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

import * as wd from '@/shared/api/contracts/world-development';

/** Все вызовы контракта: метод + реальный путь (шаблон раскрыт). */
async function collectCalls(): Promise<Call[]> {
  calls.length = 0;
  await wd.listElements('proposed', 50, false);
  await wd.getElement('wd_sample');
  await wd.createElement({ name: 'x', type: 'CONCEPT' } as never);
  await wd.extractScene({ text: 'x', chapter: 'ch_01', paragraph: 'p_0001' } as never);
  await wd.addClaim('wd_sample', { text: 'x' } as never);
  await wd.addLink('wd_sample', { target_element_id: 'wd_other', relation: 'x' } as never);
  await wd.elementDecision('wd_sample', 'accept', { note: 'x' } as never);
  await wd.getElementHistory('wd_sample');
  await wd.researchElement({ element_id: 'wd_sample' } as never);
  await wd.checkConsistency({} as never);
  await wd.listAuthorIntents();
  await wd.addAuthorConstraint('wd_sample', { text: 'x' } as never);
  await wd.assignClaimOwner('wd_sample', 'claim_x', { owner_element_id: 'wd_other' });
  await wd.clearClaimOwner('wd_sample', 'claim_x');
  await wd.listPilotOwners();
  await wd.savePilotOwner('pilot_01', { owner_element_id: 'wd_other' });
  await wd.cancelPilotOwner('pilot_01');
  return [...calls];
}

/** Параметр пути заменяется образцом; query-string отбрасывается. */
function concretize(path: string): string {
  return path.replace(/[?].*$/, '');
}

describe('ENVELOPE_MAP — раздел World Development', () => {
  beforeEach(() => {
    calls.length = 0;
  });

  it('контракт содержит вызовы (иначе проверка бессмысленна)', async () => {
    const collected = await collectCalls();
    expect(collected.length).toBeGreaterThan(0);
  });

  it('каждый вызов контракта зарегистрирован как enveloped', async () => {
    const collected = await collectCalls();
    const missing = collected
      .map((c) => ({ ...c, concrete: concretize(c.path) }))
      .filter((c) => envelopeOf(c.method, c.concrete) !== 'enveloped')
      .map((c) => `${c.method} ${c.concrete}`);

    expect(
      missing,
      `Маршруты вне реестра конвертов (бэкенд отдаёт {ok, data}, фронтенд получит сырой конверт):\n${missing.join('\n')}`,
    ).toEqual([]);
  });

  it('пилот разметки владельцев доступен в реестре', () => {
    expect(envelopeOf('GET', '/book/world-development/pilot/owners')).toBe('enveloped');
    expect(envelopeOf('POST', '/book/world-development/pilot/owners/pilot_01')).toBe('enveloped');
    expect(envelopeOf('DELETE', '/book/world-development/pilot/owners/pilot_01')).toBe('enveloped');
  });

  it('назначение владельца признака доступно в реестре', () => {
    expect(
      envelopeOf('POST', '/book/world-development/elements/wd_x/claims/claim_y/owner'),
    ).toBe('enveloped');
    expect(
      envelopeOf('DELETE', '/book/world-development/elements/wd_x/claims/claim_y/owner'),
    ).toBe('enveloped');
  });

  it('авторские намерения доступны в реестре', () => {
    expect(envelopeOf('GET', '/book/world-development/author-intents')).toBe('enveloped');
  });
});
