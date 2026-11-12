/**
 * World Development — ролевое поведение раздела.
 *
 * Проверяется правило, зафиксированное владельцем:
 *
 * - **читатель видит раздел** (чтение разрешено на уровне API), но
 *   **не может изменять решения** — кнопок решения нет;
 * - **редактор и администратор могут** изменять решения.
 *
 * Права по-прежнему обеспечивает backend (`require_role`): интерфейс лишь
 * не показывает недоступные действия. Тест фиксирует именно интерфейсную
 * часть — раньше она оставалась непокрытой.
 */

import { describe, it, expect, vi, beforeAll, beforeEach, afterEach } from 'vitest';
import React from 'react';
import { render, screen, cleanup, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

const { currentRole } = vi.hoisted(() => ({ currentRole: { value: 'reader' } }));

beforeAll(() => {
  class ResizeObserver {
    observe() {}
    unobserve() {}
    disconnect() {}
  }
  globalThis.ResizeObserver = ResizeObserver;
  Object.defineProperty(window, 'matchMedia', {
    writable: true,
    value: vi.fn().mockImplementation((query: string) => ({
      matches: false,
      media: query,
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
  useAuth: () => ({ user: { id: 'u1', role: currentRole.value }, loading: false }),
}));

vi.mock('@/shared/api/contracts/world-development', () => ({
  listElements: vi.fn(() =>
    Promise.resolve({
      elements: [],
      total: 0,
      active_total: 0,
      records_total: 0,
      include_inactive: false,
    }),
  ),
  getElement: vi.fn(() => Promise.resolve({})),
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
          sentence: 'Одинокая, словно каменное изваяние.',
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
      owner_options: [{ id: 'wd_e03f7263d779', name: 'Фигура', type: 'PERSON' }],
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
  researchElement: vi.fn(() => Promise.resolve({ entity_id: 'x', book_claims: [] })),
  checkConsistency: vi.fn(() => Promise.resolve({ is_consistent: true, checks: [], recommendations: [] })),
  getElementHistory: vi.fn(() => Promise.resolve({})),
}));

import WorldDevelopmentPage from '@/app/world-development/page';
import { Sidebar } from '@/widgets/app-shell/Sidebar';

beforeEach(() => {
  currentRole.value = 'reader';
});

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

describe('World Development — роли', () => {
  it('читатель видит раздел в меню', async () => {
    render(
      <Sidebar collapsed={false} onCollapse={() => {}} selectedKey="/world-development" />,
    );
    await waitFor(() => {
      expect(screen.getByText('World Development')).toBeTruthy();
    });
  });

  it('читатель видит панель разметки, но не может изменять решения', async () => {
    currentRole.value = 'reader';
    renderPage();

    await waitFor(() => {
      expect(screen.getByText('Пилот авторской разметки владельцев')).toBeTruthy();
    });

    // Раздел читается.
    expect(screen.getByText('Точный фрагмент книги')).toBeTruthy();
    expect(screen.getByText('Граница доказательства')).toBeTruthy();

    // Изменять решения нельзя.
    expect(screen.queryByRole('button', { name: /Сохранить решение/i })).toBeNull();
    expect(
      screen.getAllByText(/Изменять решения может редактор или администратор/i).length,
    ).toBeGreaterThan(0);
  });

  it('редактор может сохранять решения', async () => {
    currentRole.value = 'editor';
    renderPage();

    await waitFor(() => {
      expect(screen.getByText('Пилот авторской разметки владельцев')).toBeTruthy();
    });

    expect(screen.getByRole('button', { name: /Сохранить решение/i })).toBeTruthy();
    expect(
      screen.queryByText(/Изменять решения может редактор или администратор/i),
    ).toBeNull();
  });

  it('администратор может сохранять решения', async () => {
    currentRole.value = 'admin';
    renderPage();

    await waitFor(() => {
      expect(screen.getByText('Пилот авторской разметки владельцев')).toBeTruthy();
    });

    expect(screen.getByRole('button', { name: /Сохранить решение/i })).toBeTruthy();
  });

  it('у неавторизованного пользователя кнопок решения тоже нет', async () => {
    currentRole.value = '';
    renderPage();

    await waitFor(() => {
      expect(screen.getByText('Пилот авторской разметки владельцев')).toBeTruthy();
    });

    expect(screen.queryByRole('button', { name: /Сохранить решение/i })).toBeNull();
  });
});
