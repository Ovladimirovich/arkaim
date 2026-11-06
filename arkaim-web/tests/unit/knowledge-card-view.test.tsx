import { describe, expect, it, vi, beforeEach } from 'vitest';
import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import { KnowledgeCardView } from '@/shared/ui/KnowledgeCardView';
import type { KnowledgeCard } from '@/shared/api/contracts/knowledge';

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

describe('KnowledgeCardView', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('показывает утверждения с классификацией, уверенностью и источником', () => {
    render(<KnowledgeCardView card={makeCard()} />);

    // Утверждение видно
    expect(screen.getByText('Аркаим — древнее городище')).toBeInTheDocument();
    // Классификация источника — человекочитаемая подпись backend-категории
    // (дублируется в секции источников и блоке обоснованности — проверяем наличие)
    expect(screen.getAllByText('Канон автора').length).toBeGreaterThan(0);
    // Уровни источников из backend отображаются как есть
    expect(screen.getByText('CANON')).toBeInTheDocument();
    expect(screen.getByText('HISTORICAL')).toBeInTheDocument();
    // Источник утверждения
    expect(screen.getByText(/Источник: Наследие Аркаима/)).toBeInTheDocument();
  });

  it('показывает ⚠ только для не-канонических уровней (по правилам provenance.ts)', () => {
    render(<KnowledgeCardView card={makeCard()} />);

    // HISTORICAL и CANON — без предупреждения
    expect(screen.getByText('HISTORICAL')).toBeInTheDocument();
    expect(screen.getByText('CANON')).toBeInTheDocument();
    // SYSTEM_INTERPRETATION — с предупреждением
    expect(screen.getByText('⚠ SYSTEM_INTERPRETATION')).toBeInTheDocument();
  });

  it('показывает «Нет данных» для пустых секций, а не скрывает их', () => {
    render(<KnowledgeCardView card={makeCard()} />);

    // Источник без утверждений + секция противоречий — обе видимы и честно пусты
    expect(screen.getAllByText('Нет данных').length).toBeGreaterThanOrEqual(2);
    // Противоречия — пустой массив, секция с нулевым счётчиком
    expect(screen.getByText(/Противоречия \(0\)/)).toBeInTheDocument();
  });

  it('показывает неопределённость с перечнем непокрытых аспектов', () => {
    render(<KnowledgeCardView card={makeCard()} />);

    expect(screen.getByText(/⚠ Есть непокрытые аспекты: Нет данных о населении/)).toBeInTheDocument();
  });

  it('переходит во временной контекст сущности', () => {
    render(<KnowledgeCardView card={makeCard()} />);

    fireEvent.click(screen.getByText('Временной контекст'));
    expect(push).toHaveBeenCalledWith('/temporal?entity=region_arkaim');
  });

  it('переходит в Мир по кнопке и по связанной сущности', () => {
    render(<KnowledgeCardView card={makeCard()} />);

    fireEvent.click(screen.getByText('Открыть в Мире'));
    expect(push).toHaveBeenCalledWith('/world-engine?entity_id=region_arkaim');

    fireEvent.click(screen.getByText('char_velik'));
    expect(push).toHaveBeenCalledWith('/world-engine?entity_id=char_velik');
  });

  it('передаёт переход связанной сущности в onOpenEntity, если он задан', () => {
    const onOpenEntity = vi.fn();
    render(<KnowledgeCardView card={makeCard()} onOpenEntity={onOpenEntity} />);

    fireEvent.click(screen.getByText('char_velik'));
    expect(onOpenEntity).toHaveBeenCalledWith('char_velik');
    expect(push).not.toHaveBeenCalled();
  });

  it('отображает primary_entity как null — «Данные о сущности отсутствуют»', () => {
    render(<KnowledgeCardView card={makeCard({ primary_entity: null })} />);

    expect(screen.getByText('Данные о сущности отсутствуют в карточке')).toBeInTheDocument();
  });

  it('не придумывает provenance: без полей — подпись «Происхождение не указано»', () => {
    const card = makeCard();
    card.sources = [{
      source_name: 'genome',
      provenance_category: 'DERIVED',
      claim_count: 1,
      claims: [{ text: 'Утверждение без provenance' }],
    }];
    render(<KnowledgeCardView card={card} />);

    expect(screen.getByText('Утверждение без provenance')).toBeInTheDocument();
    expect(screen.getByText('Происхождение не указано')).toBeInTheDocument();
  });

  it('показывает статус доказательства утверждения: CANON → «Подтверждено», HYPOTHESIS → «Гипотеза»', () => {
    const card = makeCard();
    card.sources = [
      { source_name: 'book', provenance_category: 'AUTHOR_CANON', claim_count: 1, claims: [{ text: 'Утверждение канон', provenance: { source_level: 'CANON', confidence: 1.0 } }] },
      { source_name: 'archaeology', provenance_category: 'HYPOTHESIS', claim_count: 1, claims: [{ text: 'Гипотеза о дате', provenance: { source_level: 'HYPOTHESIS', confidence: 0.4 } }] },
    ];
    render(<KnowledgeCardView card={card} />);

    expect(screen.getByText('Подтверждено')).toBeInTheDocument();
    expect(screen.getByText('⚠ Гипотеза')).toBeInTheDocument();
  });

  it('блок «Обоснованность» показывает подтверждённые и гипотетические утверждения по источникам', () => {
    const card = makeCard();
    card.sources = [
      { source_name: 'book', provenance_category: 'AUTHOR_CANON', claim_count: 2, claims: [
        { text: 'Аркаим — древнее городище', provenance: { source_level: 'CANON', confidence: 1.0 } },
        { text: 'Городище датируется ~4000 до н.э.', provenance: { source_level: 'SYSTEM_INTERPRETATION', confidence: 0.6 } },
      ] },
      { source_name: 'archaeology', provenance_category: 'HYPOTHESIS', claim_count: 1, claims: [{ text: 'Гипотеза о дате', provenance: { source_level: 'HYPOTHESIS', confidence: 0.4 } }] },
    ];
    render(<KnowledgeCardView card={card} />);

    expect(screen.getByText('Обоснованность')).toBeInTheDocument();
    expect(screen.getByText(/Подтверждено: 1/)).toBeInTheDocument();
    expect(screen.getByText(/Гипотеза: 1/)).toBeInTheDocument();
  });

  it('блок «Обоснованность» помечает оспаривание при наличии противоречий', () => {
    render(<KnowledgeCardView card={makeCard({ contradictions: [{ conflict_id: 'rel_1', description: 'Археологи и писатели дают разные даты' }] })} />);

    expect(screen.getByText(/Оспаривается/)).toBeInTheDocument();
  });

  it('отображает связи между источниками из backend (relations)', () => {
    render(
      <KnowledgeCardView
        card={makeCard({
          relations: [{ type: 'geography', items: ['region_arkaim', 'region_gardarika'], source_ref: 'world_model:region_arkaim:relations' }],
        })}
      />,
    );

    expect(screen.getByText(/Связи между источниками/)).toBeInTheDocument();
    expect(screen.getAllByText('geography').length).toBeGreaterThan(0);
    expect(screen.getByText('region_arkaim')).toBeInTheDocument();
  });

  it('показывает ограничения утверждения из backend (notes), не скрывая их', () => {
    const card = makeCard();
    card.sources = [{
      source_name: 'book',
      provenance_category: 'AUTHOR_CANON',
      claim_count: 1,
      claims: [{ text: 'Утверждение с ограничеством', notes: 'Источник не даёт данных о дате' }],
    }];
    render(<KnowledgeCardView card={card} />);

    expect(screen.getByText(/Ограничения: Источник не даёт данных о дате/)).toBeInTheDocument();
  });

  it('evidence: показывает источник и ссылку подтверждения утверждения', () => {
    render(<KnowledgeCardView card={makeCard()} />);

    expect(screen.getByText(/Источник: Наследие Аркаима/)).toBeInTheDocument();
    expect(screen.getByText('book:chunk_p_0001')).toBeInTheDocument();
  });

  it('evidence depth: показывает полный source_ref и конкретный фрагмент (chunk_id)', () => {
    const card = makeCard();
    card.sources = [
      {
        source_name: 'book',
        provenance_category: 'AUTHOR_CANON',
        claim_count: 1,
        claims: [
          { text: 'Аркаим — древнее городище', source_ref: 'book:chunk_p_1234567890_abcdefgh', chunk_id: 'chunk_p_1234567890_abcdefgh' },
        ],
      },
    ];
    render(<KnowledgeCardView card={card} />);

    // Полный source_ref — без обрезки
    expect(screen.getByText('book:chunk_p_1234567890_abcdefgh')).toBeInTheDocument();
    // Конкретный фрагмент подтверждения
    expect(screen.getByText(/Фрагмент: chunk_p_1234567890_abcdefgh/)).toBeInTheDocument();
  });

  it('конфликты: содержимое противоречения видно, секция не скрывается', () => {
    render(
      <KnowledgeCardView
        card={makeCard({
          contradictions: [{ conflict_id: 'rel_1', description: 'Археологи и писатели дают разные даты' }],
        })}
      />,
    );

    expect(screen.getByText(/Археологи и писатели дают разные даты/)).toBeInTheDocument();
    expect(screen.getByText(/Противоречия \(1\)/)).toBeInTheDocument();
  });

  // ── UC3 / D3: UI-навигация по связям Knowledge Graph ─────────────────────

  it('связи: исходящая связь (source → target) открывает связанную сущность', () => {
    render(
      <KnowledgeCardView
        card={makeCard({
          related_entities: [],
          relations: [
            {
              type: 'outgoing',
              items: [
                {
                  id: 'rel_1',
                  source_id: 'region_arkaim',
                  target_id: 'region_hyperborea',
                  relation_type: 'geographic',
                  description: 'Регионы одного типа: region',
                  bidirectional: true,
                },
              ],
              source_ref: 'world_model:region_arkaim:relations',
            },
          ],
        })}
      />,
    );

    expect(screen.getByText('Регионы одного типа: region')).toBeInTheDocument();
    fireEvent.click(screen.getByText('Регионы одного типа: region'));
    expect(push).toHaveBeenCalledWith('/world-engine?entity_id=region_hyperborea');
  });

  it('связи: входящая связь (source → card) открывает источник, ссылающийся на сущность', () => {
    render(
      <KnowledgeCardView
        card={makeCard({
          related_entities: [],
          relations: [
            {
              type: 'incoming',
              items: [
                {
                  id: 'rel_2',
                  source_id: 'char_velik',
                  target_id: 'region_arkaim',
                  relation_type: 'located_in',
                  description: 'Велик находится в Аркаиме',
                  bidirectional: true,
                },
              ],
              source_ref: 'world_model:region_arkaim:relations',
            },
          ],
        })}
      />,
    );

    expect(screen.getByText('Велик находится в Аркаиме')).toBeInTheDocument();
    fireEvent.click(screen.getByText('Велик находится в Аркаиме'));
    expect(push).toHaveBeenCalledWith('/world-engine?entity_id=char_velik');
  });

  it('связи: группа items в виде массива строк — клик ведёт на id связанной сущности', () => {
    render(
      <KnowledgeCardView
        card={makeCard({
          related_entities: [],
          relations: [{ type: 'geographic', items: ['region_gardarika'], source_ref: 'world_model:region_arkaim:relations' }],
        })}
      />,
    );

    fireEvent.click(screen.getByText('region_gardarika'));
    expect(push).toHaveBeenCalledWith('/world-engine?entity_id=region_gardarika');
  });

  it('связи: сама карточка (self-reference) не становится целью перехода', () => {
    render(
      <KnowledgeCardView
        card={makeCard({
          related_entities: [],
          relations: [
            {
              type: 'outgoing',
              items: [
                { id: 'rel_3', source_id: 'region_arkaim', target_id: 'region_arkaim', relation_type: 'located_in', description: 'Самопринадлежность' },
              ],
              source_ref: 'world_model:region_arkaim:relations',
            },
          ],
        })}
      />,
    );

    expect(screen.queryByRole('button', { name: /Самопринадлежность/ })).toBeNull();
  });

  it('связи: без связей секция честно показывает «Нет данных»', () => {
    render(<KnowledgeCardView card={makeCard({ related_entities: [], relations: [] })} />);

    expect(screen.getByText(/Связанные сущности \(0\)/)).toBeInTheDocument();
    expect(screen.getByText(/Связи между источниками \(0\)/)).toBeInTheDocument();
  });

  it('связи: переход через onOpenEntity получает целевой entity_id исходящей связи', () => {
    const onOpenEntity = vi.fn();
    render(
      <KnowledgeCardView
        card={makeCard({
          related_entities: [],
          relations: [
            {
              type: 'outgoing',
              items: [
                { id: 'rel_1', source_id: 'region_arkaim', target_id: 'region_hyperborea', relation_type: 'geographic', description: 'Регионы одного типа: region' },
              ],
              source_ref: 'world_model:region_arkaim:relations',
            },
          ],
        })}
        onOpenEntity={onOpenEntity}
      />,
    );

    fireEvent.click(screen.getByText('Регионы одного типа: region'));
    expect(onOpenEntity).toHaveBeenCalledWith('region_hyperborea');
    expect(push).not.toHaveBeenCalled();
  });
});
