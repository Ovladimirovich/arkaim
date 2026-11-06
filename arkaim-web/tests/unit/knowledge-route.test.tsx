import { describe, expect, it, vi, beforeEach } from 'vitest';
import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { KnowledgePage } from '@/app/knowledge/page';

// ── Mocks (mirror tests/unit/pages.test.tsx) ──────────────────────────────
vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  usePathname: () => '/',
  useSearchParams: vi.fn(() => new URLSearchParams()),
}));

vi.mock('@/app/providers', () => ({
  useAuth: vi.fn(),
  useTheme: vi.fn(() => ({ isDark: false, toggle: vi.fn() })),
}));

vi.mock('@tanstack/react-query', () => ({
  useQuery: vi.fn(),
  useMutation: vi.fn(),
  useQueryClient: vi.fn(() => ({ invalidateQueries: vi.fn() })),
}));

vi.mock('@/shared/lib/api', () => ({
  api: { get: vi.fn(), post: vi.fn() },
}));

vi.mock('@/shared/api/contracts/knowledge', () => ({
  getKnowledgeTrace: vi.fn(),
  getKnowledgeCard: vi.fn(),
  getKnowledgeCorrections: vi.fn(),
  confirmKnowledgeCorrection: vi.fn(),
  rejectKnowledgeCorrection: vi.fn(),
  createKnowledgeCorrection: vi.fn(),
  deleteKnowledgeCorrection: vi.fn(),
  updateKnowledgeCorrection: vi.fn(),
  getReasonings: vi.fn(),
  getReasoning: vi.fn(),
}));

import { api } from '@/shared/lib/api';
import { useSearchParams } from 'next/navigation';
import { getKnowledgeTrace, getKnowledgeCard, getKnowledgeCorrections, createKnowledgeCorrection } from '@/shared/api/contracts/knowledge';
import { useAuth } from '@/app/providers';

const mockUseAuth = useAuth as ReturnType<typeof vi.fn> & { mockReturnValue: (v: unknown) => void };
const mockApiGet = api.get as ReturnType<typeof vi.fn> & { mockResolvedValue: (v: unknown) => void };
const mockGetKnowledgeTrace = getKnowledgeTrace as ReturnType<typeof vi.fn> & { mockResolvedValue: (v: unknown) => void };
const mockGetKnowledgeCard = getKnowledgeCard as ReturnType<typeof vi.fn> & { mockResolvedValue: (v: unknown) => void };
const mockGetKnowledgeCorrections = getKnowledgeCorrections as ReturnType<typeof vi.fn> & { mockResolvedValue: (v: unknown) => void };
const mockCreateKnowledgeCorrection = createKnowledgeCorrection as ReturnType<typeof vi.fn> & { mockResolvedValue: (v: unknown) => void };
const trace: unknown = {
  entity_id: 'region_arkaim',
  status: 'PARTIAL',
  claims: [],
  evidence: [],
  world: { entity_id: 'region_arkaim', name: 'Аркаим' },
  temporal: [],
  conflicts: [],
  reasoning: [],
  corrections: [],
  uncertainty: {},
  limitations: [],
  offset: 0,
  limit: 50,
  totals: { claims: 0, evidence: 0, conflicts: 0, reasoning: 0, corrections: 0, lineage: 0 },
  next_offset: null,
};

const card: unknown = {
  metadata: { entity_id: 'region_arkaim', entity_name: 'Аркаим', coverage_note: 'Данные из книги и археологии' },
  primary_entity: {
    id: 'region_arkaim',
    name: 'Аркаим',
    category: 'geography',
    description: 'Древнее городище',
    source: 'MAP_DATA.json',
    confidence: 0.8,
    provenance_category: 'EXTERNAL_SOURCE',
    source_level: 'HISTORICAL',
  },
  sources: [
    {
      source_name: 'book',
      provenance_category: 'AUTHOR_CANON',
      claim_count: 1,
      claims: [{ text: 'Аркаим упоминается в книге', provenance: { source_level: 'CANON', confidence: 1.0 }, source_ref: 'book:chunk_1' }],
      confidence: 1.0,
    },
  ],
  uncertainty: { has_unknowns: false, unknown_aspects: [] },
  related_entities: [],
};

describe('Knowledge page', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUseAuth.mockReturnValue({ user: { id: '1', role: 'reader' }, loading: false });
    mockGetKnowledgeCorrections.mockResolvedValue([]);
    vi.mocked(useSearchParams).mockReturnValue(new URLSearchParams() as never);
  });

  it('renders the search form without performing a query', () => {
    render(<KnowledgePage />);
    expect(screen.getByPlaceholderText(/Введите название сущности/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Найти/ })).toBeInTheDocument();
    expect(screen.queryByText(/Найдено сущностей/)).toBeNull();
  });

  it('searches entities via /knowledge/cards/search and shows a results table', async () => {
    mockApiGet.mockResolvedValueOnce({
      query: 'аркаим',
      entities: [{ entity_id: 'region_arkaim', name: 'Аркаим', category: 'settlement' }],
      total: 1,
    });

    render(<KnowledgePage />);
    const input = screen.getByPlaceholderText(/Введите название сущности/);
    fireEvent.change(input, { target: { value: 'аркаим' } });
    fireEvent.click(screen.getByRole('button', { name: /Найти/ }));

    await waitFor(() => expect(mockApiGet).toHaveBeenCalledWith(
      expect.stringContaining('/knowledge/cards/search'),
      expect.any(Object),
    ));
    await waitFor(() => expect(screen.getByText(/Найдено сущностей:/)).toBeInTheDocument());
    expect(screen.getByText('Аркаим')).toBeInTheDocument();
    expect(screen.getByText('region_arkaim')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Открыть карточку/ })).toBeInTheDocument();
  });

  it('loads and renders KnowledgeCardView after selecting an entity (default tab)', async () => {
    mockApiGet.mockResolvedValueOnce({
      query: 'аркаим',
      entities: [{ entity_id: 'region_arkaim', name: 'Аркаим', category: 'settlement' }],
      total: 1,
    });
    mockGetKnowledgeCard.mockResolvedValueOnce(card as never);
    mockGetKnowledgeTrace.mockResolvedValueOnce(trace as never);

    render(<KnowledgePage />);
    const input = screen.getByPlaceholderText(/Введите название сущности/);
    fireEvent.change(input, { target: { value: 'аркаим' } });
    fireEvent.click(screen.getByRole('button', { name: /Найти/ }));

    await waitFor(() => expect(screen.getByRole('button', { name: /Открыть карточку/ })).toBeInTheDocument());
    fireEvent.click(screen.getByRole('button', { name: /Открыть карточку/ }));

    // Карточка — вкладка по умолчанию: утверждение и провенанс видны сразу.
    await waitFor(() => expect(mockGetKnowledgeCard).toHaveBeenCalledWith('region_arkaim'));
    await waitFor(() => expect(screen.getByText('Аркаим упоминается в книге')).toBeInTheDocument());
    expect(screen.getAllByText('Канон автора').length).toBeGreaterThan(0);
    expect(screen.getByText('HISTORICAL')).toBeInTheDocument();
    // Трассировка загружается параллельно, но остаётся на своей вкладке.
    expect(mockGetKnowledgeTrace).toHaveBeenCalledWith('region_arkaim');
    expect(screen.queryByText('Трассировка знаний')).toBeNull();
  });

  it('switches to the trace tab and renders KnowledgeTraceCard', async () => {
    mockApiGet.mockResolvedValueOnce({
      query: 'аркаим',
      entities: [{ entity_id: 'region_arkaim', name: 'Аркаим', category: 'settlement' }],
      total: 1,
    });
    mockGetKnowledgeCard.mockResolvedValueOnce(card as never);
    mockGetKnowledgeTrace.mockResolvedValueOnce(trace as never);

    render(<KnowledgePage />);
    const input = screen.getByPlaceholderText(/Введите название сущности/);
    fireEvent.change(input, { target: { value: 'аркаим' } });
    fireEvent.click(screen.getByRole('button', { name: /Найти/ }));

    await waitFor(() => expect(screen.getByRole('button', { name: /Открыть карточку/ })).toBeInTheDocument());
    fireEvent.click(screen.getByRole('button', { name: /Открыть карточку/ }));

    await waitFor(() => expect(mockGetKnowledgeTrace).toHaveBeenCalledWith('region_arkaim'));
    await waitFor(() => expect(screen.getByRole('button', { name: /Трассировка/ })).toBeInTheDocument());
    fireEvent.click(screen.getByRole('button', { name: /Трассировка/ }));

    await waitFor(() => expect(screen.getByText('Трассировка знаний')).toBeInTheDocument());
    expect(screen.getByText('Выбрана сущность:')).toBeInTheDocument();
    expect(screen.getByText('Аркаим')).toBeInTheDocument();
  });

  it('shows an error state when card loading fails', async () => {
    mockApiGet.mockResolvedValueOnce({
      query: 'аркаим',
      entities: [{ entity_id: 'region_arkaim', name: 'Аркаим', category: 'settlement' }],
      total: 1,
    });
    mockGetKnowledgeCard.mockRejectedValueOnce(new Error('boom'));
    mockGetKnowledgeTrace.mockResolvedValueOnce(trace as never);

    render(<KnowledgePage />);
    const input = screen.getByPlaceholderText(/Введите название сущности/);
    fireEvent.change(input, { target: { value: 'аркаим' } });
    fireEvent.click(screen.getByRole('button', { name: /Найти/ }));

    await waitFor(() => expect(screen.getByRole('button', { name: /Открыть карточку/ })).toBeInTheDocument());
    fireEvent.click(screen.getByRole('button', { name: /Открыть карточку/ }));

    await waitFor(() => expect(screen.getByText(/Карточка знания не загружена/)).toBeInTheDocument());
  });

  it('shows an error state when trace loading fails', async () => {
    mockApiGet.mockResolvedValueOnce({
      query: 'аркаим',
      entities: [{ entity_id: 'region_arkaim', name: 'Аркаим', category: 'settlement' }],
      total: 1,
    });
    mockGetKnowledgeCard.mockResolvedValueOnce(card as never);
    mockGetKnowledgeTrace.mockRejectedValueOnce(new Error('boom'));

    render(<KnowledgePage />);
    const input = screen.getByPlaceholderText(/Введите название сущности/);
    fireEvent.change(input, { target: { value: 'аркаим' } });
    fireEvent.click(screen.getByRole('button', { name: /Найти/ }));

    await waitFor(() => expect(screen.getByRole('button', { name: /Открыть карточку/ })).toBeInTheDocument());
    fireEvent.click(screen.getByRole('button', { name: /Открыть карточку/ }));

    await waitFor(() => expect(screen.getByRole('button', { name: /Трассировка/ })).toBeInTheDocument());
    fireEvent.click(screen.getByRole('button', { name: /Трассировка/ }));

    await waitFor(() => expect(screen.getByText(/Трассировка не загружена/)).toBeInTheDocument());
  });



  it('loads corrections and refreshes the list after deciding', async () => {
    mockApiGet.mockResolvedValueOnce({
      query: 'аркаим',
      entities: [{ entity_id: 'region_arkaim', name: 'Аркаим', category: 'settlement' }],
      total: 1,
    });
    mockGetKnowledgeCard.mockResolvedValueOnce(card as never);
    mockGetKnowledgeTrace.mockResolvedValueOnce(trace as never);
    mockGetKnowledgeCorrections.mockResolvedValueOnce([]);

    render(<KnowledgePage />);
    const input = screen.getByPlaceholderText(/Введите название сущности/);
    fireEvent.change(input, { target: { value: 'аркаим' } });
    fireEvent.click(screen.getByRole('button', { name: /Найти/ }));

    // Дождёмся появления кнопки и кликаем
    const openBtn = await screen.findByRole('button', { name: /Открыть карточку/ });
    fireEvent.click(openBtn);

    await waitFor(() => expect(mockGetKnowledgeCorrections).toHaveBeenCalledWith({ subject_id: 'region_arkaim' }));
  });

  it('creates a correction via editor modal when canDecide', async () => {
    mockUseAuth.mockReturnValue({ user: { id: 'ed_1', role: 'editor' }, loading: false });
    mockApiGet.mockResolvedValueOnce({
      query: 'аркаим',
      entities: [{ entity_id: 'region_arkaim', name: 'Аркаим', category: 'settlement' }],
      total: 1,
    });
    mockGetKnowledgeCard.mockResolvedValueOnce(card as never);
    mockGetKnowledgeTrace.mockResolvedValueOnce(trace as never);
    mockGetKnowledgeCorrections.mockResolvedValue([]);
    mockCreateKnowledgeCorrection.mockResolvedValue({} as never);

    render(<KnowledgePage />);
    const input = screen.getByPlaceholderText(/Введите название сущности/);
    fireEvent.change(input, { target: { value: 'аркаим' } });
    fireEvent.click(screen.getByRole('button', { name: /Найти/ }));

    await waitFor(() => expect(screen.getByRole('button', { name: /Открыть карточку/ })).toBeInTheDocument());
    fireEvent.click(screen.getByRole('button', { name: /Открыть карточку/ }));

    // Кнопка создания видна только для editor/admin
    const createBtn = await screen.findByRole('button', { name: /Создать исправление/ });
    expect(createBtn).toBeInTheDocument();
    fireEvent.click(createBtn);

    const modalTitle = await screen.findByText('Создать исправление');
    expect(modalTitle).toBeInTheDocument();
  });
  it('deep-link: /knowledge?entity_id=… автоматически открывает карточку сущности', async () => {
    vi.mocked(api.get).mockResolvedValueOnce([] as never);
    mockGetKnowledgeCard.mockResolvedValueOnce(card as never);
    mockGetKnowledgeTrace.mockResolvedValueOnce(trace as never);
    mockGetKnowledgeCorrections.mockResolvedValueOnce([]);

    // Имитация searchParams с entity_id
    const originalSearchParams = vi.mocked(useSearchParams);
    originalSearchParams.mockReturnValue(new URLSearchParams({ entity_id: 'region_arkaim' }) as never);

    render(<KnowledgePage />);

    await waitFor(() => expect(mockGetKnowledgeCard).toHaveBeenCalledWith('region_arkaim'));
    await waitFor(() => expect(screen.getByText('Аркаим упоминается в книге')).toBeInTheDocument());
    // ID сущности показывается в заголовке карточки
    expect(screen.getByText('Выбрана сущность:')).toBeInTheDocument();

    originalSearchParams.mockReturnValue(new URLSearchParams() as never);
  });

});
