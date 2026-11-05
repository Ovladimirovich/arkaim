import { describe, expect, it, vi, beforeEach } from 'vitest';
import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import { KnowledgeCardView } from '@/shared/ui/KnowledgeCardView';
import type { KnowledgeCard } from '@/shared/api/contracts/knowledge';
import type { KnowledgeCorrection } from '@/shared/api/contracts/knowledge';

const push = vi.fn();

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push, replace: vi.fn(), back: vi.fn() }),
  usePathname: () => '/knowledge',
  useSearchParams: () => new URLSearchParams(),
}));

function makeCard(overrides: Partial<KnowledgeCard> = {}): KnowledgeCard {
  return {
    metadata: {
      entity_id: 'region_arkaim',
      entity_name: 'Аркаим',
      coverage_note: 'Данные из книги, археологии и академических источников',
    },
    primary_entity: {
      id: 'region_arkaim',
      name: 'Аркаим',
      category: 'geography',
      description: 'Древнее городище на Южном Урале',
      source: 'MAP_DATA.json',
      confidence: 0.8,
      provenance_category: 'EXTERNAL_SOURCE',
      provenance_notes: 'Археологическая интерпретация',
      source_level: 'HISTORICAL',
      provenance: {
        status: 'available',
        source: 'MAP_DATA.json',
        source_level: 'HISTORICAL',
        notes: 'Археологическая интерпретация',
        confidence: 0.8,
      },
    },
    sources: [
      {
        source_name: 'book',
        provenance_category: 'AUTHOR_CANON',
        claim_count: 2,
        confidence: 1.0,
        claims: [
          {
            text: 'Аркаим — древнее городище',
            provenance: { source_level: 'CANON', category: 'AUTHOR_CANON', source_title: 'Наследие Аркаима', confidence: 1.0 },
            source_ref: 'book:chunk_p_0001',
          },
          {
            text: 'Городище датируется ~4000 до н.э.',
            provenance: { source_level: 'SYSTEM_INTERPRETATION', confidence: 0.6 },
            source_ref: 'book:chunk_p_0811',
          },
        ],
      },
      {
        source_name: 'archaeology',
        provenance_category: 'UNKNOWN',
        claim_count: 0,
        claims: [],
      },
    ],
    uncertainty: { has_unknowns: true, unknown_aspects: ['Нет данных о населении'] },
    related_entities: [{ entity_id: 'char_velik', relation: 'outgoing' }],
    contradictions: [],
    ...overrides,
  } as KnowledgeCard;
}

describe('KnowledgeCardView corrections', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('показывает исправления (corrections) при наличии', () => {
    const corrections: KnowledgeCorrection[] = [
      {
        id: 'corr_1',
        finding_id: 'finding_1',
        status: 'PENDING',
        subject_id: 'region_arkaim',
        superseded_claim_ids: ['claim_1'],
        replacement_claim_id: 'claim_2',
        evidence_ids: ['evidence_1'],
        temporal_reference_ids: [],
        affected_reasoning_ids: [],
        reason: 'Требуется замена даты',
        decision_by: null,
        created_at: '2026-11-05T12:00:00Z',
        decided_at: null,
      },
    ];
    render(<KnowledgeCardView card={makeCard()} corrections={corrections} canDecide={true} onDecideCorrection={async () => {}} />);

    expect(screen.getByText('Исправления (1)')).toBeInTheDocument();
    expect(screen.getByText('corr_1')).toBeInTheDocument();
    expect(screen.getByText('region_arkaim')).toBeInTheDocument();
    expect(screen.getByText('PENDING')).toBeInTheDocument();
    expect(screen.getByText('Требуется замена даты')).toBeInTheDocument();
    expect(screen.getByText(/Заменяющий claim: claim_2/)).toBeInTheDocument();
    expect(screen.getByText(/Superseded claims: claim_1/)).toBeInTheDocument();
    expect(screen.getByText(/Подтвердить исправление/)).toBeInTheDocument();
    expect(screen.getByText(/Отклонить исправление/)).toBeInTheDocument();
  });

  it('не показывает кнопки решения, если нет прав (canDecide=false)', () => {
    const corrections: KnowledgeCorrection[] = [
      {
        id: 'corr_1',
        finding_id: 'finding_1',
        status: 'PENDING',
        subject_id: 'region_arkaim',
        superseded_claim_ids: ['claim_1'],
        replacement_claim_id: null,
        evidence_ids: ['evidence_1'],
        temporal_reference_ids: [],
        affected_reasoning_ids: [],
        reason: 'Требуется замена даты',
        decision_by: null,
        created_at: '2026-11-05T12:00:00Z',
        decided_at: null,
      },
    ];
    render(<KnowledgeCardView card={makeCard()} corrections={corrections} canDecide={false} />);

    expect(screen.getByText('Исправления (1)')).toBeInTheDocument();
    expect(screen.getByText('corr_1')).toBeInTheDocument();
    expect(screen.queryByText('Подтвердить исправление')).toBeNull();
    expect(screen.queryByText('Отклонить исправление')).toBeNull();
  });

  it('не показывает кнопки решения, если нет onDecideCorrection', () => {
    const corrections: KnowledgeCorrection[] = [
      {
        id: 'corr_1',
        finding_id: 'finding_1',
        status: 'PENDING',
        subject_id: 'region_arkaim',
        superseded_claim_ids: ['claim_1'],
        replacement_claim_id: 'claim_2',
        evidence_ids: ['evidence_1'],
        temporal_reference_ids: [],
        affected_reasoning_ids: [],
        reason: 'Требуется замена даты',
        decision_by: null,
        created_at: '2026-11-05T12:00:00Z',
        decided_at: null,
      },
    ];
    render(<KnowledgeCardView card={makeCard()} corrections={corrections} canDecide={true} />);

    expect(screen.getByText('Исправления (1)')).toBeInTheDocument();
    expect(screen.getByText('corr_1')).toBeInTheDocument();
    expect(screen.queryByText('Подтвердить исправление')).toBeNull();
    expect(screen.queryByText('Отклонить исправление')).toBeNull();
  });

  it('показывает визуальный diff (до/после) для исправлений с replacement', () => {
    const corrections: KnowledgeCorrection[] = [
      {
        id: 'corr_diff',
        finding_id: 'finding_1',
        status: 'CONFIRMED',
        subject_id: 'region_arkaim',
        superseded_claim_ids: ['claim_old_1', 'claim_old_2'],
        replacement_claim_id: 'claim_new',
        evidence_ids: ['evidence_1'],
        temporal_reference_ids: [],
        affected_reasoning_ids: [],
        reason: 'Замена даты по новым данным',
        decision_by: 'editor_1',
        created_at: '2026-11-05T12:00:00Z',
        decided_at: '2026-11-05T13:00:00Z',
      },
    ];
    render(<KnowledgeCardView card={makeCard()} corrections={corrections} canDecide={false} />);

    // Блок визуального diff
    expect(screen.getByText('до')).toBeInTheDocument();
    expect(screen.getByText('после')).toBeInTheDocument();
    // Перечеркнутые старые claims
    expect(screen.getByText('claim_old_1')).toBeInTheDocument();
    expect(screen.getByText('claim_old_2')).toBeInTheDocument();
    // Новый replacement claim
    expect(screen.getByText('claim_new')).toBeInTheDocument();
  });

  it('не показывает визуальный diff, если нет superseded и replacement', () => {
    const corrections: KnowledgeCorrection[] = [
      {
        id: 'corr_nodiff',
        finding_id: 'finding_1',
        status: 'PENDING',
        subject_id: 'region_arkaim',
        superseded_claim_ids: [],
        replacement_claim_id: null,
        evidence_ids: [],
        temporal_reference_ids: [],
        affected_reasoning_ids: [],
        reason: 'Предварительное исправление',
        decision_by: null,
        created_at: '2026-11-05T12:00:00Z',
        decided_at: null,
      },
    ];
    render(<KnowledgeCardView card={makeCard()} corrections={corrections} canDecide={false} />);

    expect(screen.getByText('Исправления (1)')).toBeInTheDocument();
    expect(screen.queryByText('до')).toBeNull();
    expect(screen.queryByText('после')).toBeNull();
  });

  it('показывает визуальный diff только для superseded (без replacement)', () => {
    const corrections: KnowledgeCorrection[] = [
      {
        id: 'corr_only_superseded',
        finding_id: 'finding_1',
        status: 'CONFIRMED',
        subject_id: 'region_arkaim',
        superseded_claim_ids: ['claim_old'],
        replacement_claim_id: null,
        evidence_ids: [],
        temporal_reference_ids: [],
        affected_reasoning_ids: [],
        reason: 'Удаление устаревшего утверждения',
        decision_by: 'editor_1',
        created_at: '2026-11-05T12:00:00Z',
        decided_at: '2026-11-05T13:00:00Z',
      },
    ];
    render(<KnowledgeCardView card={makeCard()} corrections={corrections} canDecide={false} />);

    expect(screen.getByText('до')).toBeInTheDocument();
    expect(screen.getByText('claim_old')).toBeInTheDocument();
    expect(screen.queryByText('после')).toBeNull();
  });

  it('показывает кнопку удаления для PENDING-исправлений с canDecide', () => {
    const onDeleteCorrection = vi.fn().mockResolvedValue(undefined);
    const corrections: KnowledgeCorrection[] = [
      {
        id: 'corr_del',
        finding_id: 'finding_1',
        status: 'PENDING',
        subject_id: 'region_arkaim',
        superseded_claim_ids: ['claim_1'],
        replacement_claim_id: null,
        evidence_ids: ['ev_1'],
        temporal_reference_ids: [],
        affected_reasoning_ids: [],
        reason: 'Удаление неактуального предложения',
        decision_by: null,
        created_at: '2026-11-05T12:00:00Z',
        decided_at: null,
      },
    ];
    render(
      <KnowledgeCardView
        card={makeCard()}
        corrections={corrections}
        canDecide={true}
        onDecideCorrection={async () => {}}
        onDeleteCorrection={onDeleteCorrection}
      />,
    );

    expect(screen.getByText('corr_del')).toBeInTheDocument();
    fireEvent.click(screen.getByText('Удалить'));
    expect(onDeleteCorrection).toHaveBeenCalledWith(corrections[0]);
  });

  it('не показывает кнопку удаления, если нет canDecide', () => {
    const corrections: KnowledgeCorrection[] = [
      {
        id: 'corr_del2',
        finding_id: 'finding_1',
        status: 'PENDING',
        subject_id: 'region_arkaim',
        superseded_claim_ids: [],
        replacement_claim_id: null,
        evidence_ids: [],
        temporal_reference_ids: [],
        affected_reasoning_ids: [],
        reason: 'Тестовое предложение',
        decision_by: null,
        created_at: '2026-11-05T12:00:00Z',
        decided_at: null,
      },
    ];
    render(<KnowledgeCardView card={makeCard()} corrections={corrections} canDecide={false} />);

    expect(screen.getByText('corr_del2')).toBeInTheDocument();
    expect(screen.queryByText('Удалить')).toBeNull();
  });

  it('показывает кнопку «Редактировать» для PENDING-исправлений с canDecide и onEditCorrection', () => {
    const onEditCorrection = vi.fn();
    const corrections: KnowledgeCorrection[] = [
      {
        id: 'corr_edit',
        finding_id: 'finding_1',
        status: 'PENDING',
        subject_id: 'region_arkaim',
        superseded_claim_ids: ['claim_old_1'],
        replacement_claim_id: null,
        evidence_ids: ['ev_1'],
        temporal_reference_ids: [],
        affected_reasoning_ids: ['reasoning_1'],
        reason: 'Требуется уточнение',
        decision_by: null,
        created_at: '2026-11-05T12:00:00Z',
        decided_at: null,
      },
    ];
    render(
      <KnowledgeCardView
        card={makeCard()}
        corrections={corrections}
        canDecide={true}
        onDecideCorrection={async () => {}}
        onEditCorrection={onEditCorrection}
      />,
    );

    expect(screen.getByText('corr_edit')).toBeInTheDocument();
    fireEvent.click(screen.getByText('Редактировать'));
    expect(onEditCorrection).toHaveBeenCalledWith(corrections[0]);
  });

  it('не показывает кнопку «Редактировать» без canDecide', () => {
    const corrections: KnowledgeCorrection[] = [
      {
        id: 'corr_edit2',
        finding_id: 'finding_1',
        status: 'PENDING',
        subject_id: 'region_arkaim',
        superseded_claim_ids: [],
        replacement_claim_id: null,
        evidence_ids: [],
        temporal_reference_ids: [],
        affected_reasoning_ids: [],
        reason: 'Предложение',
        decision_by: null,
        created_at: '2026-11-05T12:00:00Z',
        decided_at: null,
      },
    ];
    render(<KnowledgeCardView card={makeCard()} corrections={corrections} canDecide={false} />);

    expect(screen.getByText('corr_edit2')).toBeInTheDocument();
    expect(screen.queryByText('Редактировать')).toBeNull();
  });

  it('не показывает кнопки решения/удаления/редактирования для CONFIRMED и REJECTED', () => {
    const corrections: KnowledgeCorrection[] = [
      {
        id: 'corr_conf',
        finding_id: 'finding_1',
        status: 'CONFIRMED',
        subject_id: 'region_arkaim',
        superseded_claim_ids: ['claim_old'],
        replacement_claim_id: 'claim_new',
        evidence_ids: ['ev_1'],
        temporal_reference_ids: [],
        affected_reasoning_ids: [],
        reason: 'Подтверждено',
        decision_by: 'editor_1',
        created_at: '2026-11-05T12:00:00Z',
        decided_at: '2026-11-05T13:00:00Z',
      },
      {
        id: 'corr_rej',
        finding_id: 'finding_1',
        status: 'REJECTED',
        subject_id: 'region_arkaim',
        superseded_claim_ids: [],
        replacement_claim_id: null,
        evidence_ids: [],
        temporal_reference_ids: [],
        affected_reasoning_ids: [],
        reason: 'Отклонено',
        decision_by: 'editor_1',
        created_at: '2026-11-05T12:00:00Z',
        decided_at: '2026-11-05T13:00:00Z',
      },
    ];
    render(
      <KnowledgeCardView
        card={makeCard()}
        corrections={corrections}
        canDecide={true}
        onDecideCorrection={async () => {}}
        onEditCorrection={vi.fn()}
        onDeleteCorrection={async () => {}}
      />,
    );

    expect(screen.getByText('corr_conf')).toBeInTheDocument();
    expect(screen.getByText('corr_rej')).toBeInTheDocument();
    expect(screen.queryByText('Подтвердить исправление')).toBeNull();
    expect(screen.queryByText('Отклонить исправление')).toBeNull();
    expect(screen.queryByText('Удалить')).toBeNull();
    expect(screen.queryByText('Редактировать')).toBeNull();
  });

});