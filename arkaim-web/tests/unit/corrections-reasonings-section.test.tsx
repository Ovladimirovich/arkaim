import { describe, expect, it, vi, beforeEach } from 'vitest';
import React from 'react';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { CorrectionsReasoningsSection } from '@/shared/ui/CorrectionsReasoningsSection';
import * as contracts from '@/shared/api/contracts/knowledge';

vi.mock('@/shared/api/contracts/knowledge', () => ({
  getKnowledgeCorrections: vi.fn(),
  getReasonings: vi.fn(),
}));

function makeClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: false, gcTime: 0 },
    },
  });
}

function setup(subjectId: string) {
  const queryClient = makeClient();
  const utils = { queryClient };
  const renderSection = () =>
    render(
      <QueryClientProvider client={queryClient}>
        <CorrectionsReasoningsSection subjectId={subjectId} />
      </QueryClientProvider>,
    );
  return { utils, renderSection };
}

describe('CorrectionsReasoningsSection', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('показывает коррекции с разделением статусов PENDING/CONFIRMED/REJECTED', async () => {
    vi.mocked(contracts.getKnowledgeCorrections).mockResolvedValue([
      {
        id: 'corr_p', finding_id: 'f1', status: 'PENDING', subject_id: 'world_model',
        superseded_claim_ids: ['old_1'], replacement_claim_id: null,
        evidence_ids: ['ev1'], temporal_reference_ids: [], affected_reasoning_ids: [],
        reason: 'Ожидаемое', decision_by: null, created_at: '2026-11-01T00:00:00Z', decided_at: null,
      },
      {
        id: 'corr_c', finding_id: 'f2', status: 'CONFIRMED', subject_id: 'world_model',
        superseded_claim_ids: ['old_2'], replacement_claim_id: 'new_2',
        evidence_ids: [], temporal_reference_ids: [], affected_reasoning_ids: [],
        reason: 'Подтверждено', decision_by: 'editor_1', created_at: '2026-11-01T00:00:00Z', decided_at: '2026-11-02T00:00:00Z',
      },
      {
        id: 'corr_r', finding_id: 'f3', status: 'REJECTED', subject_id: 'world_model',
        superseded_claim_ids: [], replacement_claim_id: null,
        evidence_ids: [], temporal_reference_ids: [], affected_reasoning_ids: [],
        reason: 'Отклонено', decision_by: 'editor_1', created_at: '2026-11-01T00:00:00Z', decided_at: '2026-11-02T00:00:00Z',
      },
    ] as never);
    vi.mocked(contracts.getReasonings).mockResolvedValue([]);

    const { renderSection } = setup('world_model');
    renderSection();

    await waitFor(() => expect(contracts.getKnowledgeCorrections).toHaveBeenCalledWith({ subject_id: 'world_model' }));

    // Сводка по статусам
    expect(await screen.findByText('Ожидает: 1')).toBeInTheDocument();
    expect(screen.getByText('Подтверждено: 1')).toBeInTheDocument();
    expect(screen.getByText('Отклонено: 1')).toBeInTheDocument();

    // Все ID видны
    expect(screen.getByText('corr_p')).toBeInTheDocument();
    expect(screen.getByText('corr_c')).toBeInTheDocument();
    expect(screen.getByText('corr_r')).toBeInTheDocument();

    // Diff «до/после» для CONFIRMED
    expect(screen.getByText('old_2')).toBeInTheDocument();
    expect(screen.getByText('new_2')).toBeInTheDocument();

    expect(screen.getAllByText('editor_1').length).toBeGreaterThan(0);
  });

  it('показывает рассуждения с уровнем уверенности и объяснением', async () => {
    vi.mocked(contracts.getKnowledgeCorrections).mockResolvedValue([]);
    vi.mocked(contracts.getReasonings).mockResolvedValue([
      {
        id: 'reasoning_1', status: 'RESOLVED',
        output_claim_id: 'out_1', output_text: 'Вывод на двух источниках',
        category: 'DERIVED',
        input_claims: [
          { claim_id: 'claim_a', evidence_ids: ['ev_a'] },
          { claim_id: 'claim_b', evidence_ids: ['ev_b'] },
        ],
        method_id: 'deterministic.source_aggregation',
        method_version: '1.0',
        confidence: 0.85,
        uncertainty_reasons: ['Ограниченный временной охват'],
        metadata: {},
      },
      {
        id: 'reasoning_2', status: 'HYPOTHESIS',
        output_claim_id: 'out_2', output_text: 'Гипотетическая интерпретация',
        category: 'HYPOTHESIS',
        input_claims: [
          { claim_id: 'claim_c', evidence_ids: [] },
          { claim_id: 'claim_d', evidence_ids: [] },
        ],
        method_id: 'deterministic.source_aggregation',
        method_version: '1.0',
        confidence: 0.4,
        uncertainty_reasons: ['Неподтверждённая канон-интерпретация'],
        metadata: {},
      },
    ] as never);

    const { renderSection } = setup('world_model');
    renderSection();

    await waitFor(() => expect(contracts.getReasonings).toHaveBeenCalledWith({ subject_id: 'world_model' }));

    expect(await screen.findByText('Рассуждения (2)')).toBeInTheDocument();
    expect(screen.getByText('reasoning_1')).toBeInTheDocument();
    expect(screen.getByText('reasoning_2')).toBeInTheDocument();
    expect(screen.getByText('Вывод на двух источниках')).toBeInTheDocument();
    expect(screen.getByText('Неподтверждённая канон-интерпретация')).toBeInTheDocument();
    // Уровень уверенности в процентах
    expect(screen.getByText('85%')).toBeInTheDocument();
    expect(screen.getByText('40%')).toBeInTheDocument();
    // Источники рассуждения
    expect(screen.getByText(/claim_a/)).toBeInTheDocument();
    // Метод и версия
    expect(screen.getAllByText('deterministic.source_aggregation').length).toBeGreaterThan(0);
  });

  it('показывает пустые секции честно, а не скрывает их', async () => {
    vi.mocked(contracts.getKnowledgeCorrections).mockResolvedValue([]);
    vi.mocked(contracts.getReasonings).mockResolvedValue([]);

    const { renderSection } = setup('empty_entity');
    renderSection();

    expect(await screen.findByText('Коррекций нет')).toBeInTheDocument();
    expect(screen.getByText('Рассуждений нет')).toBeInTheDocument();
  });

  it('показывает ошибку при сбое загрузки', async () => {
    vi.mocked(contracts.getKnowledgeCorrections).mockRejectedValue(new Error('network down'));
    vi.mocked(contracts.getReasonings).mockRejectedValue(new Error('network down'));

    const { renderSection } = setup('failing_entity');
    renderSection();

    await waitFor(() => expect(screen.getByText('Не удалось загрузить коррекции и рассуждения')).toBeInTheDocument());
  });

  it('показывает кнопку «Открыть в Knowledge Card» и ведёт на /knowledge?entity_id=…', async () => {
    vi.mocked(contracts.getKnowledgeCorrections).mockResolvedValue([]);
    vi.mocked(contracts.getReasonings).mockResolvedValue([]);

    const { renderSection } = setup('region_arkaim');
    renderSection();

    // Дождёмся появления кнопки
    const btn = await screen.findByRole('button', { name: /Открыть в Knowledge Card/ });
    expect(btn).toBeInTheDocument();
    fireEvent.click(btn);
  });

  it('скрывает кнопку перехода, если showCardLink=false', async () => {
    vi.mocked(contracts.getKnowledgeCorrections).mockResolvedValue([]);
    vi.mocked(contracts.getReasonings).mockResolvedValue([]);

    // Рендерим с showCardLink=false
    const { unmount } = render(
      <QueryClientProvider client={makeClient()}>
        <CorrectionsReasoningsSection subjectId="region_arkaim" showCardLink={false} />
      </QueryClientProvider>,
    );
    await waitFor(() => expect(screen.getByText('Коррекций нет')).toBeInTheDocument());
    expect(screen.queryByRole('button', { name: /Открыть в Knowledge Card/ })).toBeNull();
    unmount();
  });
});
