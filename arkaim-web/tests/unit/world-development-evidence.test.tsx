/**
 * World Development — блок доказательств (этап E) и разделение уровней.
 *
 * Проверяется, что карточка элемента показывает:
 * 1) полный буквальный абзац книги как исходный контекст SOURCE;
 * 2) точный опорный фрагмент (evidence_span), а не только абзац;
 * 3) какой именно элемент подтверждается;
 * 4) границу подтверждения (что фрагмент НЕ подтверждает);
 * 5) честное состояние проверки (SUPPORTED / PARTIAL / UNVERIFIED);
 * 6) разделение SOURCE и INFERRED — вывод системы не выглядит цитатой;
 * 7) разделение трёх уровней знания: текст книги, характеристика или связь,
 *    вывод и творческое развитие;
 * 8) составной адрес утверждения (element_id, claim_id).
 */

import { describe, it, expect, vi, beforeAll, afterEach } from 'vitest';
import React from 'react';
import { render, screen, cleanup, fireEvent, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

beforeAll(() => {
  class ResizeObserver {
    observe() {}
    unobserve() {}
    disconnect() {}
  }
  globalThis.ResizeObserver = ResizeObserver;

  Object.defineProperty(window, 'matchMedia', {
    writable: true,
    value: vi.fn().mockImplementation(() => ({
      matches: false,
      media: '',
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })),
  });
});

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}));

vi.mock('@/app/providers', () => ({
  useAuth: () => ({ user: { id: 'u1', role: 'admin' }, loading: false }),
}));

const ELEMENT = {
  id: 'wd_212fd1df1492',
  type: 'PLACE',
  name: 'Пещера',
  nature: 'ENTITY',
  status: 'modified',
  lifecycle_status: 'proposed',
  version: 2,
  claims_count: 3,
  links_count: 0,
  author_constraints_count: 1,
  decisions_count: 1,
  created_at: '2026-11-11T00:00:00+00:00',
  updated_at: '2026-11-11T00:00:00+00:00',
  source_scene: {
    chapter: 'ch_01',
    paragraph: 'p_0009',
    text: 'Одинокая, словно каменное изваяние, неподвижно сидящая фигура в глубине пещеры была безмятежна и величественна.',
    source: 'book',
  },
};

const CLAIM_SOURCE = {
  id: 'claim_1',
  element_id: 'wd_212fd1df1492',
  claim_ref: 'wd_212fd1df1492:claim_1',
  text: 'Одинокая, словно каменное изваяние, неподвижно сидящая фигура в глубине пещеры была безмятежна и величественна.',
  provenance: 'SOURCE',
  kind: 'ENTITY',
  confidence: 1.0,
  source_ref: 'book:chapter_ch_01:p_0009',
  notes: 'Подтверждает элемент «Пещера»: опорный фрагмент «пещеры» найден в этом абзаце книги.',
  evidence_span: 'пещеры',
  evidence_scope:
    'Подтверждает: в абзаце книги употреблено «пещеры» — прямое упоминание этого места. ' +
    'Не подтверждает: характеристики, назначение, историю и свойства места, не выраженные этим словом. ' +
    'Не переносит на элемент утверждения, выраженные другими словами того же абзаца.',
  verification_status: 'SUPPORTED',
};

const CLAIM_ATTRIBUTE = {
  id: 'claim_3',
  element_id: 'wd_212fd1df1492',
  claim_ref: 'wd_212fd1df1492:claim_3',
  text: 'Место уединения — характеристика пещеры, а не самостоятельный объект.',
  provenance: 'SOURCE',
  kind: 'ATTRIBUTE',
  confidence: 1.0,
  source_ref: 'book:chapter_ch_01:p_0010',
  notes: 'Опорный фрагмент «уединенном» найден в этом абзаце книги.',
  evidence_span: 'уединенном',
  evidence_scope:
    'Подтверждает: в абзаце книги употреблено «уединенном» — упоминание признака. ' +
    'Не подтверждает: что этот признак является свойством конкретного объекта. ' +
    'Признак — характеристика, а не самостоятельный объект мира.',
  verification_status: 'SUPPORTED',
};

const CLAIM_ATTRIBUTE_2 = {
  ...CLAIM_ATTRIBUTE,
  id: 'claim_4',
  claim_ref: 'wd_212fd1df1492:claim_4',
  text: 'Место уединения — характеристика пещеры, а не самостоятельный объект.',
  evidence_span: 'уединенном',
};

const CLAIM_INFERRED = {
  id: 'claim_2',
  element_id: 'wd_212fd1df1492',
  claim_ref: 'wd_212fd1df1492:claim_2',
  text: "Реальный объект 'Пещера' упомянут в сцене",
  provenance: 'INFERRED',
  kind: 'ENTITY',
  confidence: 0.7,
  source_ref: 'scene:ch_01:p_0009',
  notes: 'Вывод системы об элементе.',
  evidence_span: 'пещеры',
  evidence_scope: 'Подтверждает: само наличие упоминания «пещеры» в сцене ch_01/p_0009. Это вывод системы, а не цитата книги.',
  evidence_basis:
    'Основание вывода: опорный фрагмент «пещеры» дословно встречается в абзаце книги p_0009.',
  verification_status: 'PARTIAL',
};

vi.mock('@/shared/api/contracts/world-development', () => ({
  listElements: vi.fn(() =>
    Promise.resolve({
      elements: [ELEMENT],
      total: 1,
      active_total: 1,
      records_total: 3,
      include_inactive: false,
    }),
  ),
  getElement: vi.fn(() =>
    Promise.resolve({
      ...ELEMENT,
      author_constraints: ['author_intent:ai_peshera_uedinenie_001'],
      author_intents: [],
      claims: [CLAIM_SOURCE, CLAIM_ATTRIBUTE, CLAIM_ATTRIBUTE_2, CLAIM_INFERRED],
      links: [],
      decisions: [],
    }),
  ),
  listAuthorIntents: vi.fn(() => Promise.resolve({ author_intents: [] })),
  listPilotOwners: vi.fn(() =>
    Promise.resolve({
      items: [
        {
          id: 'pilot_01',
          characteristic: 'Одиночество',
          anchor: 'Одинокая',
          paragraph_ref: 'book:chapter_ch_01:p_0009',
          paragraph_id: 'p_0009',
          chapter_id: 'ch_01',
          sentence: 'Одинокая, словно каменное изваниие.',
          evidence_scope: 'Подтверждает: упоминание признака. Не подтверждает: владельца.',
          suggestions: ['wd_e03f7263d779'],
          suggestion_note: 'Подсказка, а не решение.',
          decision: {
            owner_element_id: null,
            basis: '',
            decided_at: null,
            decided_by: 'owner',
            decided: false,
          },
          decision_state: 'решение не принято',
        },
      ],
      total: 1,
      decided: 0,
      with_owner: 0,
      owner_options: [
        { id: 'wd_e03f7263d779', name: 'Фигура', type: 'PERSON' },
      ],
    }),
  ),
  savePilotOwner: vi.fn(),
  cancelPilotOwner: vi.fn(),
  assignClaimOwner: vi.fn(),
  clearClaimOwner: vi.fn(),
  extractScene: vi.fn(),
  addClaim: vi.fn(),
  addLink: vi.fn(),
  addAuthorConstraint: vi.fn(),
  elementDecision: vi.fn(),
  researchElement: vi.fn(() => Promise.resolve({ element_id: 'wd_212fd1df1492', book_claims: [], context_found: false })),
  checkConsistency: vi.fn(() => Promise.resolve({ is_consistent: true, checks: [], recommendations: [] })),
  getElementHistory: vi.fn(() =>
    Promise.resolve({
      element_id: 'wd_212fd1df1492',
      current_version: 1,
      current_status: 'proposed',
      decisions: [],
      claims: [CLAIM_SOURCE, CLAIM_ATTRIBUTE],
    }),
  ),
}));

import WorldDevelopmentPage from '@/app/world-development/page';
import { listElements } from '@/shared/api/contracts/world-development';

afterEach(() => {
  cleanup();
});

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  return render(
    <QueryClientProvider client={client}>
      <WorldDevelopmentPage />
    </QueryClientProvider>,
  );
}

async function openElementCard() {
  renderPage();
  const openBtn = await screen.findByRole('button', { name: /Открыть/i });
  fireEvent.click(openBtn);
  await waitFor(() => {
    expect(screen.getByText('Утверждения и доказательства')).toBeTruthy();
  });
}

describe('World Development — доказательства элемента', () => {
  it('показывает исходный контекст, опорный фрагмент и границу подтверждения', async () => {
    await openElementCard();

    // 1) Полный буквальный абзац книги показан как исходный контекст
    expect(screen.getAllByText('Исходный контекст — буквальный абзац книги').length).toBeGreaterThan(0);
    expect(
      screen.getByText(/неподвижно сидящая фигура в глубине пещеры была безмятежна/i),
    ).toBeTruthy();

    // 2) Точный опорный фрагмент виден
    expect(screen.getAllByText('Опорный фрагмент').length).toBeGreaterThan(0);
    expect(screen.getAllByText('пещеры').length).toBeGreaterThan(0);

    // 3) Какой элемент подтверждается
    expect(screen.getAllByText('Подтверждаемый элемент').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Пещера (PLACE)').length).toBeGreaterThan(0);

    // 4) Граница подтверждения
    expect(screen.getAllByText('Граница подтверждения').length).toBeGreaterThan(0);
    expect(
      screen.getAllByText(/Не переносит на элемент утверждения, выраженные другими словами/i).length,
    ).toBeGreaterThan(0);

    // 5) Честные состояния подтверждения
    expect(screen.getAllByText('ПОДТВЕРЖДЕНО').length).toBeGreaterThan(0);
    expect(screen.getByText('ПОДТВЕРЖДЕНО ЧАСТИЧНО')).toBeTruthy();

    // 6) Вывод системы отделён от цитаты книги
    expect(screen.getByText('Вывод системы — не цитата книги')).toBeTruthy();
    expect(screen.getAllByText('ИСТОЧНИК (книга)').length).toBeGreaterThan(0);
    expect(screen.getByText('ВЫВОД')).toBeTruthy();
  });

  it('разделяет три уровня знания и показывает природу утверждения', async () => {
    await openElementCard();

    // Текст книги — отдельный уровень
    expect(screen.getByText(/^ИСТОЧНИК — ТЕКСТ КНИГИ \(\d+\)$/)).toBeTruthy();
    // Характеристика или связь — отдельный уровень
    expect(screen.getByText(/^ХАРАКТЕРИСТИКА ИЛИ СВЯЗЬ \(\d+\)$/)).toBeTruthy();
    // Вывод — отдельный уровень
    expect(screen.getByText(/^ВЫВОД \(\d+\)$/)).toBeTruthy();

    // Природа утверждения видна явно: объект против характеристики
    expect(screen.getAllByText('ОБЪЕКТ').length).toBeGreaterThan(0);
    expect(screen.getAllByText('ХАРАКТЕРИСТИКА').length).toBeGreaterThan(0);

    // Происхождение внутри группы не потеряно: цитата книги помечена
    expect(screen.getAllByText('ИСТОЧНИК (книга)').length).toBeGreaterThan(0);
  });

  it('показывает основание вывода для INFERRED', async () => {
    await openElementCard();

    expect(screen.getByText('Основание вывода')).toBeTruthy();
    expect(
      screen.getByText(/Основание вывода: опорный фрагмент «пещеры» дословно встречается/i),
    ).toBeTruthy();
  });

  it('показывает составной адрес утверждения', async () => {
    await openElementCard();

    expect(screen.getAllByText(/адрес: wd_212fd1df1492:claim_/).length).toBeGreaterThan(0);
  });

  it('не повторяет один и тот же абзац книги дважды', async () => {
    await openElementCard();

    expect(
      screen.getAllByText('Исходный контекст — тот же абзац книги, что показан выше').length,
    ).toBe(1);
  });

  it('не показывает кнопку перехода на несуществующий маршрут истории', async () => {
    await openElementCard();

    expect(screen.queryByText(/Открыть историю в новой вкладке/i)).toBeNull();
    expect(screen.getByRole('button', { name: /Открыть историю/i })).toBeTruthy();
  });

  it('показывает природу элемента и состояние записи', async () => {
    renderPage();

    await screen.findByRole('button', { name: /Открыть/i });

    // Природа: объект мира, а не характеристика.
    expect(screen.getAllByText('ОБЪЕКТ').length).toBeGreaterThan(0);
    // Состояние записи: черновик, а не принято.
    expect(screen.getAllByText('ЧЕРНОВИК').length).toBeGreaterThan(0);
  });

  it('показывает, сколько элементов в обороте и сколько в архиве', async () => {
    renderPage();

    await screen.findByRole('button', { name: /Открыть/i });

    expect(screen.getByText(/В обороте: 1/)).toBeTruthy();
    expect(screen.getByText(/в архиве: 2/)).toBeTruthy();
  });

  it('показывает панель пилота разметки владельцев', async () => {
    renderPage();

    await waitFor(() => {
      expect(screen.getByText('Пилот авторской разметки владельцев')).toBeTruthy();
    });

    // Показываются фрагмент, граница и подсказки — но не решение.
    expect(screen.getByText('Точный фрагмент книги')).toBeTruthy();
    expect(screen.getByText('Граница доказательства')).toBeTruthy();
    expect(screen.getByText(/Подсказки \(не решение\)/)).toBeTruthy();
    expect(screen.getByText('НЕ РЕШЕНО')).toBeTruthy();
    expect(screen.getByRole('button', { name: /Сохранить решение/i })).toBeTruthy();
  });

  it('позволяет показать выведенные из оборота записи', async () => {
    renderPage();

    await screen.findByRole('button', { name: /Открыть/i });

    const toggle = screen.getByText('Показать выведенные из оборота');
    expect(toggle).toBeTruthy();
    fireEvent.click(toggle);
    await waitFor(() => {
      expect(listElements).toHaveBeenCalledWith(undefined, 200, true);
    });
  });
});
