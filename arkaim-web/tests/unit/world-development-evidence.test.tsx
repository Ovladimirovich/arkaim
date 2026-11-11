/**
 * World Development — блок доказательств (этап E).
 *
 * Проверяется, что карточка элемента показывает:
 * 1) полный буквальный абзац книги как исходный контекст SOURCE;
 * 2) точный опорный фрагмент (evidence_span), а не только абзац;
 * 3) какой именно элемент подтверждается;
 * 4) границу подтверждения (что фрагмент НЕ подтверждает);
 * 5) честное состояние проверки (SUPPORTED / PARTIAL / UNVERIFIED);
 * 6) разделение SOURCE и INFERRED — вывод системы не выглядит цитатой.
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
  status: 'proposed',
  version: 1,
  claims_count: 2,
  links_count: 0,
  author_constraints_count: 1,
  decisions_count: 0,
  created_at: '2026-11-11T00:00:00+00:00',
  updated_at: '2026-11-11T00:00:00+00:00',
  source_scene: {
    chapter: 'ch_01',
    paragraph: 'p_0009',
    text: 'Одинокая, словно каменное извяние, неподвижно сидящая фигура в глубине пещеры была безмятежна и величественна.',
    source: 'book',
  },
};

const CLAIM_SOURCE = {
  id: 'claim_1',
  text: 'Одинокая, словно каменное извяние, неподвижно сидящая фигура в глубине пещеры была безмятежна и величественна.',
  provenance: 'SOURCE',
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

const CLAIM_INFERRED = {
  id: 'claim_2',
  text: "Реальный объект 'Пещера' упомянут в сцене",
  provenance: 'INFERRED',
  confidence: 0.7,
  source_ref: 'scene:ch_01:p_0009',
  notes: 'Вывод системы об элементе.',
  evidence_span: 'пещеры',
  evidence_scope: 'Подтверждает: само наличие упоминания «пещеры» в сцене ch_01/p_0009. Это вывод системы, а не цитата книги.',
  verification_status: 'PARTIAL',
};

vi.mock('@/shared/api/contracts/world-development', () => ({
  listElements: vi.fn(() =>
    Promise.resolve({ elements: [ELEMENT], total: 1 }),
  ),
  getElement: vi.fn(() =>
    Promise.resolve({
      ...ELEMENT,
      author_constraints: ['author_intent:ai_peshera_uedinenie_001'],
      author_intents: [],
      claims: [CLAIM_SOURCE, CLAIM_INFERRED],
      links: [],
      decisions: [],
    }),
  ),
  listAuthorIntents: vi.fn(() => Promise.resolve({ author_intents: [] })),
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
      claims: [CLAIM_SOURCE],
    }),
  ),
}));

import WorldDevelopmentPage from '@/app/world-development/page';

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

describe('World Development — доказательства элемента', () => {
  it('показывает исходный контекст, опорный фрагмент и границу подтверждения', async () => {
    renderPage();

    const openBtn = await screen.findByRole('button', { name: /Открыть/i });
    fireEvent.click(openBtn);

    await waitFor(() => {
      expect(screen.getByText('Утверждения и доказательства')).toBeTruthy();
    });

    // 1) Полный буквальный абзац книги показан как исходный контекст
    expect(screen.getByText('Исходный контекст — буквальный абзац книги')).toBeTruthy();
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
    expect(screen.getByText('ПОДТВЕРЖДЕНО')).toBeTruthy();
    expect(screen.getByText('ПОДТВЕРЖДЕНО ЧАСТИЧНО')).toBeTruthy();

    // 6) Вывод системы отделён от цитаты книги
    expect(screen.getByText('Вывод системы — не цитата книги')).toBeTruthy();
    expect(screen.getByText('ИСТОЧНИК (книга)')).toBeTruthy();
    expect(screen.getByText('ВЫВОД')).toBeTruthy();
  });

  it('не показывает кнопку перехода на несуществующий маршрут истории', async () => {
    renderPage();

    const openBtn = await screen.findByRole('button', { name: /Открыть/i });
    fireEvent.click(openBtn);

    await waitFor(() => {
      expect(screen.getByText('История решений')).toBeTruthy();
    });

    expect(screen.queryByText(/Открыть историю в новой вкладке/i)).toBeNull();
    expect(screen.getByRole('button', { name: /Открыть историю/i })).toBeTruthy();
  });
});
