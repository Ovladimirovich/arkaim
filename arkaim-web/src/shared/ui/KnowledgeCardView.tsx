'use client';

import React from 'react';
import { useRouter } from 'next/navigation';
import { LCard, LTag, LSpace } from '@/shared/ui/light';
import { GlobalOutlined, ClockCircleOutlined, RightOutlined } from '@ant-design/icons';
import type {
  KnowledgeCard,
  KnowledgeCardSource,
  KnowledgeCardClaim,
  KnowledgeCorrection,
} from '@/shared/api/contracts/knowledge';
import { levelColor, confColor, isWarningLevel, evidenceStatusFromSourceLevel } from '@/shared/ui/provenance';

// ── Человеческие подписи классификаций backend ────────────────────────────
// Источники: ProvenanceCategory (narrative_engine/source_levels.py).
// Названия отражают семантику backend, фронтенд не присваивает статусы сам.

const CATEGORY_LABELS: Record<string, string> = {
  AUTHOR_CANON: 'Канон автора',
  DERIVED: 'Выведено из данных',
  EXTERNAL_SOURCE: 'Внешний источник',
  RECONSTRUCTION: 'Реконструкция',
  HYPOTHESIS: 'Гипотеза',
  ARTISTIC_MODEL: 'Художественная модель',
  FUTURE_EXTRAPOLATION: 'Экстраполяция будущего',
  UNKNOWN: 'Классификация неизвестна',
};

const SOURCE_LABELS: Record<string, string> = {
  book: 'Книга',
  book_os: 'OS-индекс книги',
  genome: 'Геном книги',
  screenplay: 'Сценарий',
  world_model: 'Модель мира',
  archaeology: 'Археология',
  cross_references: 'Кросс-ссылки',
  academic: 'Академические источники',
};

const SOURCE_LINKS: Record<string, { href: (entityId: string) => string; title: string }> = {
  world_model: { href: (id) => `/world-engine?entity_id=${encodeURIComponent(id)}`, title: 'Открыть в Мире' },
  screenplay: { href: () => '/studio', title: 'Открыть в Студии' },
};

function categoryLabel(category: string | undefined): string {
  if (!category) return 'Классификация не указана';
  return CATEGORY_LABELS[category] || category;
}

function sourceLabel(name: string): string {
  return SOURCE_LABELS[name] || name;
}

/** Нормализация items группы связей: строка или массив (в backend бывают оба). */
function relationGroupItems(relation: { type?: string; items?: unknown; source_ref?: string }): unknown[] {
  if (typeof relation.items === 'string') return [relation.items];
  if (Array.isArray(relation.items)) return relation.items;
  return [];
}

/** Читаемый текст элемента связи (entity_id / label / description …). */
function relationItemText(item: unknown): string {
  if (typeof item === 'string') return item;
  if (typeof item === 'number' || typeof item === 'boolean') return String(item);
  if (item !== null && typeof item === 'object') {
    const record = item as Record<string, unknown>;
    for (const key of ['name', 'label', 'entity_name', 'description', 'notes', 'entity_id', 'target_id', 'source_id', 'id', 'relation_type', 'relation', 'type']) {
      const value = record[key];
      if (typeof value === 'string' && value) return value;
    }
  }
  return 'Нет данных';
}

/** Идентификатор связанной сущности из элемента связи (объект или простой id).
 *  Направление учитывается: для исходящей связи (source → target) связанной
 *  сущностью является цель, для входящей — источник. Сама карточка
 *  (cardEntityId) не является целью перехода.
 */
function relationItemEntityId(
  item: unknown,
  relationType?: string | null,
  cardEntityId?: string | null,
): string | null {
  const withoutSelf = (candidate: string | null | undefined): string | null => {
    if (candidate && candidate !== cardEntityId) return candidate;
    return null;
  };
  if (typeof item === 'string') return withoutSelf(item);
  if (item === null || typeof item !== 'object') return null;
  const record = item as Record<string, unknown>;
  const sourceId = typeof record.source_id === 'string' ? record.source_id : null;
  const targetId = typeof record.target_id === 'string' ? record.target_id : null;
  const entityId = typeof record.entity_id === 'string' ? record.entity_id : null;
  if (relationType === 'incoming') {
    // Связь X → card: связанная сущность — это X (source).
    return withoutSelf(sourceId) ?? withoutSelf(entityId);
  }
  if (relationType === 'outgoing') {
    // Связь card → X: связанная сущность — это X (target).
    return withoutSelf(targetId) ?? withoutSelf(entityId);
  }
  const related = withoutSelf(entityId) ?? withoutSelf(targetId) ?? withoutSelf(sourceId);
  return related;
}

/** Бейдж уровня источника: цвет + ⚠ по общим правилам provenance.ts. */
function LevelBadge({ level, confidence }: { level?: string | null; confidence?: number | null }) {
  if (!level && confidence == null) return null;
  const color = levelColor(level);
  return (
    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
      {level && (
        <LTag
          title={`Уровень источника: ${level}`}
          style={{
            margin: 0,
            fontSize: 10,
            background: color + '22',
            color,
            borderColor: color + '44',
          }}
        >
          {isWarningLevel(level) ? '⚠ ' : ''}{level}
        </LTag>
      )}
      {confidence != null && (
        <span style={{ fontSize: 11, color: confColor(confidence), fontWeight: 600 }}>
          {Math.round(confidence * 100)}%
        </span>
      )}
    </span>
  );
}

// ── Утверждение ────────────────────────────────────────────────────────────

function ClaimRow({ claim }: { claim: KnowledgeCardClaim }) {
  const prov = claim.provenance;
  const evidenceStatus = evidenceStatusFromSourceLevel(prov?.source_level);
  return (
    <div style={{ padding: '8px 0', borderBottom: '1px dashed #eef2f7' }}>
      <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 12 }}>
        <span style={{ fontSize: 13, lineHeight: 1.6, flex: 1 }}>{claim.text}</span>
        <span style={{ display: 'flex', alignItems: 'center', gap: 6, flexShrink: 0 }}>
          <LevelBadge level={prov?.source_level} confidence={prov?.confidence} />
          {evidenceStatus && (
            <LTag
              title={`Статус доказательства: ${evidenceStatus.label}`}
              style={{
                margin: 0, fontSize: 10,
                background: evidenceStatus.warning ? 'rgba(251,146,60,0.13)' : 'rgba(74,222,128,0.13)',
                color: evidenceStatus.warning ? '#fb923c' : '#4ade80',
                borderColor: evidenceStatus.warning ? 'rgba(251,146,60,0.27)' : 'rgba(74,222,128,0.27)',
              }}
            >
              {evidenceStatus.warning ? '⚠ ' : ''}{evidenceStatus.label}
            </LTag>
          )}
        </span>
      </div>
      <div style={{ fontSize: 11, color: '#94a3b8', marginTop: 4, display: 'flex', gap: 10, flexWrap: 'wrap' }}>
        {prov?.source_title && <span>Источник: {prov.source_title}</span>}
        {claim.source_ref && (
          <span style={{ fontFamily: 'monospace' }} title={claim.source_ref}>
            {claim.source_ref}
          </span>
        )}
        {claim.chunk_id && <span style={{ fontFamily: 'monospace' }}>Фрагмент: {claim.chunk_id}</span>}
        {claim.chapter_title && <span>Глава: {claim.chapter_title}</span>}
        {prov?.notes && <span>Ограничения: {prov.notes}</span>}
        {claim.notes && <span>Ограничения: {claim.notes}</span>}
        {!prov?.source_level && prov?.confidence == null && !prov?.source_title && (
          <span>Происхождение не указано</span>
        )}
      </div>
    </div>
  );
}

// ── Источник (агрегация) ──────────────────────────────────────────────────

function SourceSection({ source, entityId }: { source: KnowledgeCardSource; entityId: string }) {
  const claims = Array.isArray(source.claims) ? source.claims : [];
  const link = SOURCE_LINKS[source.source_name];
  const router = useRouter();

  return (
    <div style={{ border: '1px solid #eef2f7', borderRadius: 10, padding: 12, background: '#fbfdff' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
        <strong style={{ fontSize: 14 }}>{sourceLabel(source.source_name)}</strong>
        <LTag style={{ margin: 0, fontSize: 10 }}>{categoryLabel(source.provenance_category)}</LTag>
        <LevelBadge confidence={source.confidence} />
        <span style={{ fontSize: 11, color: '#94a3b8' }}>утверждений: {source.claim_count}</span>
        {link && (
          <button
            type="button"
            onClick={() => router.push(link.href(entityId))}
            style={{
              marginLeft: 'auto', border: 'none', background: 'none', cursor: 'pointer',
              fontSize: 11, color: '#1890ff', display: 'inline-flex', alignItems: 'center', gap: 4,
            }}
          >
            {link.title} <RightOutlined style={{ fontSize: 9 }} />
          </button>
        )}
      </div>
      {source.summary && (
        <div style={{ fontSize: 12, color: '#555', marginTop: 6 }}>{source.summary}</div>
      )}
      {claims.length > 0 ? (
        <div style={{ marginTop: 6 }}>
          {claims.map((claim, i) => <ClaimRow key={`${source.source_name}-${i}`} claim={claim} />)}
        </div>
      ) : (
        <div style={{ fontSize: 12, color: '#999', marginTop: 6 }}>Нет данных</div>
      )}
    </div>
  );
}

// ── Обоснованность ─────────────────────────────────────────────────────────

function ConfidenceSection({ card }: { card: KnowledgeCard }) {
  const sources = Array.isArray(card.sources) ? card.sources : [];
  const contradictions = Array.isArray(card.contradictions) ? card.contradictions : [];

  const assessedSources = sources
    .map((source) => ({ source, claims: Array.isArray(source.claims) ? source.claims : [] }))
    .filter((entry) => entry.claims.length > 0);

  const contested = contradictions.length > 0;

  return (
    <div style={{ display: 'grid', gap: 12 }}>
      <div>
        <p style={{ margin: '0 0 6px' }}><strong>Обоснованность</strong></p>
        {contested ? (
          <div style={{ fontSize: 12, color: '#b45309' }}>
            ⚠ Оспаривается: есть неразрешённые противоречия ({contradictions.length}).
            Отдельные утверждения могут оставаться подтверждёнными.
          </div>
        ) : (
          <div style={{ fontSize: 12, color: '#16a34a' }}>Конфликтов не зафиксировано.</div>
        )}
      </div>

      {assessedSources.length > 0 ? (
        assessedSources.map(({ source, claims }) => {
          const confirmed = claims.filter(
            (c) => c.provenance != null && evidenceStatusFromSourceLevel(c.provenance.source_level)?.status === 'CONFIRMED',
          ).length;
          const hypotheses = claims.filter(
            (c) => c.provenance != null && evidenceStatusFromSourceLevel(c.provenance.source_level)?.status === 'HYPOTHESIS',
          ).length;
          const insufficient = claims.filter((c) => {
            const status = c.provenance != null ? evidenceStatusFromSourceLevel(c.provenance.source_level) : null;
            return status == null;
          }).length;
          return (
            <div key={source.source_name} style={{ border: '1px solid #eef2f7', borderRadius: 10, padding: 12, background: '#fbfdff' }}>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
                <strong style={{ fontSize: 14 }}>{sourceLabel(source.source_name)}</strong>
                <LTag style={{ margin: 0, fontSize: 10 }}>{categoryLabel(source.provenance_category)}</LTag>
                <span style={{ fontSize: 11, color: '#94a3b8' }}>утверждений: {source.claim_count}</span>
                {confirmed > 0 && (
                  <LTag style={{ margin: 0, fontSize: 10, background: 'rgba(74,222,128,0.13)', color: '#4ade80', borderColor: 'rgba(74,222,128,0.27)' }}>
                    Подтверждено: {confirmed}
                  </LTag>
                )}
                {hypotheses > 0 && (
                  <LTag style={{ margin: 0, fontSize: 10, background: 'rgba(248,113,113,0.13)', color: '#f87171', borderColor: 'rgba(248,113,113,0.27)' }}>
                    Гипотеза: {hypotheses}
                  </LTag>
                )}
                {insufficient > 0 && (
                  <LTag style={{ margin: 0, fontSize: 10, background: 'rgba(148,163,184,0.13)', color: '#94a3b8', borderColor: 'rgba(148,163,184,0.27)' }}>
                    Недостаточно данных: {insufficient}
                  </LTag>
                )}
              </div>
            </div>
          );
        })
      ) : (
        <div style={{ fontSize: 12, color: '#999' }}>Нет данных</div>
      )}
    </div>
  );
}

// ── Связи знания ──────────────────────────────────────────────────────────

function RelationsSection({ card, onOpenEntity }: {
  card: KnowledgeCard;
  onOpenEntity?: (entityId: string) => void;
}) {
  const router = useRouter();
  const related = Array.isArray(card.related_entities) ? card.related_entities : [];
  const relations = Array.isArray(card.relations) ? card.relations : [];
  const uncertainty = card.uncertainty;
  const contradictions = Array.isArray(card.contradictions) ? card.contradictions : [];
  const hasUnknowns = Boolean(uncertainty?.has_unknowns);
  const unknownAspects = Array.isArray(uncertainty?.unknown_aspects) ? uncertainty!.unknown_aspects : [];

  /** Переход к связанной сущности: существующий контекст (knowledge) либо deep-link в /world-engine. */
  const openRelatedEntity = (entityId: string) => {
    if (onOpenEntity) {
      onOpenEntity(entityId);
      return;
    }
    router.push(`/world-engine?entity_id=${encodeURIComponent(entityId)}`);
  };

  return (
    <div style={{ display: 'grid', gap: 12 }}>
      <div>
        <p style={{ margin: '0 0 6px' }}>
          <strong>Связанные сущности ({related.length})</strong>
        </p>
        {related.length > 0 ? (
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            {related.slice(0, 24).map((rel, i) => (
              <button
                key={`${rel.entity_id}-${i}`}
                type="button"
                onClick={() => {
                  if (onOpenEntity) onOpenEntity(rel.entity_id);
                  else router.push(`/world-engine?entity_id=${encodeURIComponent(rel.entity_id)}`);
                }}
                title={rel.relation ? `Связь: ${rel.relation}` : rel.entity_id}
                style={{
                  border: '1px solid #e2e8f0', borderRadius: 8, background: '#fff', cursor: 'pointer',
                  padding: '4px 10px', fontSize: 12, display: 'inline-flex', alignItems: 'center', gap: 6,
                }}
              >
                <span style={{ fontFamily: 'monospace', color: '#475569' }}>
                  {rel.entity_id.length > 28 ? rel.entity_id.slice(0, 28) + '…' : rel.entity_id}
                </span>
                <RightOutlined style={{ fontSize: 9, color: '#1890ff' }} />
              </button>
            ))}
            {related.length > 24 && (
              <span style={{ fontSize: 12, color: '#94a3b8', alignSelf: 'center' }}>
                и ещё {related.length - 24}
              </span>
            )}
          </div>
        ) : (
          <div style={{ fontSize: 12, color: '#999' }}>Нет данных</div>
        )}
      </div>

      <div>
        <p style={{ margin: '0 0 6px' }}>
          <strong>Связи между источниками ({relations.length})</strong>{' '}
          <span style={{ fontSize: 11, color: '#94a3b8' }}>World Engine relations / Knowledge Core</span>
        </p>
        {relations.length > 0 ? (
          relations.map((relation, i) => {
            const relatedItems = relationGroupItems(relation);
            return (
            <div
              key={`${relation.source_ref ?? 'rel'}-${i}`}
              style={{ border: '1px solid #eef2f7', borderRadius: 10, padding: 12, background: '#fbfdff', marginBottom: 8 }}
            >
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
                <strong style={{ fontSize: 13 }}>{relation.type || 'Связь'}</strong>
                {relation.source_ref && (
                  <span style={{ fontSize: 11, color: '#94a3b8', fontFamily: 'monospace' }}>{relation.source_ref}</span>
                )}
              </div>
              {relatedItems.length > 0 ? (
                <div style={{ marginTop: 8, display: 'grid', gap: 4 }}>
                  {relatedItems.map((item, j) => {
                    const entityId = relationItemEntityId(item, relation.type, card.metadata.entity_id);
                    const text = relationItemText(item);
                    const key = `${i}-${j}`;
                    const content = <div style={{ fontSize: 12, color: '#555' }}>{text}</div>;
                    if (!entityId) {
                      return (
                        <div key={key} style={{ fontSize: 12, color: '#555' }}>
                          {text}
                        </div>
                      );
                    }
                    return (
                      <button
                        key={key}
                        type="button"
                        onClick={() => openRelatedEntity(entityId)}
                        title={`Перейти к связанной сущности: ${entityId}`}
                        style={{
                          display: 'flex', alignItems: 'center', gap: 6, textAlign: 'left',
                          padding: '6px 8px', borderRadius: 6, cursor: 'pointer',
                          background: '#fbfdff', border: '1px solid #eef2f7', fontSize: 12, color: '#555',
                        }}
                      >
                        {content}
                        <span style={{ marginLeft: 'auto', color: '#1890ff', fontSize: 11 }}>→</span>
                      </button>
                    );
                  })}
                </div>
              ) : (
                <div style={{ fontSize: 12, color: '#999', marginTop: 8 }}>Нет данных</div>
              )}
            </div>
            );
          })
        ) : (
          <div style={{ fontSize: 12, color: '#999' }}>Нет данных</div>
        )}
      </div>

      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
        <button
          type="button"
          onClick={() => router.push(`/world-engine?entity_id=${encodeURIComponent(card.metadata.entity_id)}`)}
          style={{
            border: '1px solid #e2e8f0', borderRadius: 8, background: '#fff', cursor: 'pointer',
            padding: '5px 12px', fontSize: 12, display: 'inline-flex', alignItems: 'center', gap: 6,
          }}
        >
          <GlobalOutlined style={{ color: '#1890ff' }} /> Открыть в Мире
        </button>
        <button
          type="button"
          onClick={() => router.push(`/temporal?entity=${encodeURIComponent(card.metadata.entity_id)}`)}
          style={{
            border: '1px solid #e2e8f0', borderRadius: 8, background: '#fff', cursor: 'pointer',
            padding: '5px 12px', fontSize: 12, display: 'inline-flex', alignItems: 'center', gap: 6,
          }}
        >
          <ClockCircleOutlined style={{ color: '#1890ff' }} /> Временной контекст
        </button>
      </div>

      <div>
        <p style={{ margin: '0 0 6px' }}>
          <strong>Противоречия ({contradictions.length})</strong>{' '}
          <span style={{ fontSize: 11, color: '#94a3b8' }}>показываются как есть, не разрешаются</span>
        </p>
        {contradictions.length > 0 ? (
          <ul style={{ margin: 0, paddingLeft: 20 }}>
            {contradictions.map((c, i) => (
              <li key={i} style={{ fontSize: 12, color: '#555' }}>
                {typeof c === 'string' ? c : JSON.stringify(c)}
              </li>
            ))}
          </ul>
        ) : (
          <div style={{ fontSize: 12, color: '#999' }}>Нет данных</div>
        )}
      </div>

      <div>
        <p style={{ margin: '0 0 6px' }}><strong>Неопределённость</strong></p>
        {hasUnknowns ? (
          <div style={{ fontSize: 12, color: '#b45309' }}>
            ⚠ Есть непокрытые аспекты{unknownAspects.length > 0 ? `: ${unknownAspects.join('; ')}` : ''}
          </div>
        ) : uncertainty ? (
          <div style={{ fontSize: 12, color: '#16a34a' }}>Неизвестных аспектов не зафиксировано</div>
        ) : (
          <div style={{ fontSize: 12, color: '#999' }}>Нет данных</div>
        )}
      </div>
    </div>
  );
}

// ── Карточка знания ───────────────────────────────────────────────────────

export type KnowledgeCardViewProps = {
  card: KnowledgeCard;
  /** Переход к связанной сущности (страница /knowledge может открыть её карточку). */
  onOpenEntity?: (entityId: string) => void;
  /** Исправления (correction proposals) для текущей субъектной области. */
  corrections?: KnowledgeCorrection[];
  /** Решение по исправлению (confirm/reject) — контролируемое действие редактора. */
  onDecideCorrection?: (correction: KnowledgeCorrection, decision: 'confirm' | 'reject') => Promise<void>;
  /** Удаление PENDING-предложения (без решения) — только editor/admin. */
  onDeleteCorrection?: (correction: KnowledgeCorrection) => Promise<void>;
  /** Редактирование PENDING-предложения (PATCH) — только editor/admin. */
  onEditCorrection?: (correction: KnowledgeCorrection) => void;
  /** Создание нового предложения об исправлении — только editor/admin. */
  onCreateCorrection?: () => void;
  /** Решение доступно только editor/admin (backend require_role на confirm/reject/create/delete). */
  canDecide?: boolean;
};

// ── Исправления ────────────────────────────────────────────────────────────

function CorrectionsSection({
  corrections,
  onDecideCorrection,
  onDeleteCorrection,
  onEditCorrection,
  onCreateCorrection,
  canDecide,
}: {
  corrections?: KnowledgeCorrection[];
  onDecideCorrection?: (correction: KnowledgeCorrection, decision: 'confirm' | 'reject') => Promise<void>;
  onDeleteCorrection?: (correction: KnowledgeCorrection) => Promise<void>;
  onEditCorrection?: (correction: KnowledgeCorrection) => void;
  onCreateCorrection?: () => void;
  canDecide?: boolean;
}) {
  if (corrections === undefined) {
    return null;
  }
  return (
    <div style={{ display: 'grid', gap: 12 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <p style={{ margin: '0 0 6px' }}><strong>Исправления ({corrections.length})</strong></p>
        {canDecide && onCreateCorrection && (
          <button
            type="button"
            onClick={onCreateCorrection}
            style={{
              border: '1px solid #e2e8f0', borderRadius: 8, background: '#fff', cursor: 'pointer',
              padding: '5px 12px', fontSize: 12, display: 'inline-flex', alignItems: 'center', gap: 6,
            }}
          >
            + Создать исправление
          </button>
        )}
      </div>
      {corrections.length > 0 ? (
        corrections.map((correction) => (
          <div key={correction.id} style={{ border: '1px solid #eef2f7', borderRadius: 10, padding: 12, background: '#fbfdff' }}>
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
              <strong style={{ fontSize: 13 }}>{correction.id}</strong>
              <span style={{ fontSize: 11, color: '#94a3b8' }}>{correction.subject_id}</span>
              <span
                style={{
                  fontSize: 10, padding: '0px 7px', lineHeight: '20px', borderRadius: 4, border: '1px solid var(--foreground)',
                  color: 'var(--foreground)', background: 'var(--card-border)', whiteSpace: 'nowrap', margin: 0,
                }}
              >
                {correction.status}
              </span>
            </div>
            {correction.reason && <div style={{ fontSize: 12, color: '#555', marginTop: 6 }}>{correction.reason}</div>}
            <div style={{ fontSize: 11, color: '#94a3b8', marginTop: 4 }}>
              Заменяющий claim: {correction.replacement_claim_id || '—'}
              {' · '}Superseded claims: {correction.superseded_claim_ids.length > 0 ? correction.superseded_claim_ids.join(', ') : '—'}
            </div>

            {/* Визуальный diff: до (superseded) / после (replacement) */}
            {(correction.superseded_claim_ids.length > 0 || correction.replacement_claim_id) && (
              <div style={{ marginTop: 8, display: 'grid', gap: 4 }}>
                {correction.superseded_claim_ids.length > 0 && (
                  <div style={{ display: 'flex', gap: 6, alignItems: 'flex-start', flexWrap: 'wrap' }}>
                    <span style={{ fontSize: 10, fontWeight: 600, color: '#dc2626', background: '#fef2f2', border: '1px solid #fecaca', borderRadius: 4, padding: '1px 5px', lineHeight: '18px' }}>
                      до
                    </span>
                    {correction.superseded_claim_ids.map((claimId) => (
                      <span key={claimId} style={{ fontSize: 11, color: '#6b7280', textDecoration: 'line-through', flex: 1, minWidth: 120 }}>
                        {claimId}
                      </span>
                    ))}
                  </div>
                )}
                {correction.replacement_claim_id && (
                  <div style={{ display: 'flex', gap: 6, alignItems: 'flex-start', flexWrap: 'wrap' }}>
                    <span style={{ fontSize: 10, fontWeight: 600, color: '#059669', background: '#ecfdf5', border: '1px solid #a7f3d0', borderRadius: 4, padding: '1px 5px', lineHeight: '18px' }}>
                      после
                    </span>
                    <span style={{ fontSize: 11, color: '#065f46', fontWeight: 500, flex: 1, minWidth: 120 }}>
                      {correction.replacement_claim_id}
                    </span>
                  </div>
                )}
              </div>
            )}
            {correction.status === 'PENDING' && canDecide && onDecideCorrection && (
              <div style={{ display: 'flex', gap: 8, marginTop: 8, flexWrap: 'wrap' }}>
                {correction.replacement_claim_id ? (
                  <button
                    type="button"
                    onClick={() => void onDecideCorrection(correction, 'confirm')}
                    style={{
                      border: '1px solid #e2e8f0', borderRadius: 8, background: '#fff', cursor: 'pointer',
                      padding: '5px 12px', fontSize: 12, display: 'inline-flex', alignItems: 'center', gap: 6,
                    }}
                  >
                    Подтвердить исправление
                  </button>
                ) : (
                  <span style={{ fontSize: 12, color: '#999' }}>Замена утверждения не указана — подтверждение недоступно.</span>
                )}
                <button
                  type="button"
                  onClick={() => void onDecideCorrection(correction, 'reject')}
                  style={{
                    border: '1px solid #e2e8f0', borderRadius: 8, background: '#fff', cursor: 'pointer',
                    padding: '5px 12px', fontSize: 12, display: 'inline-flex', alignItems: 'center', gap: 6,
                  }}
                >
                  Отклонить исправление
                </button>
              </div>
            )}
            {correction.status === 'PENDING' && canDecide && (onDeleteCorrection || onEditCorrection) && (
              <div style={{ display: 'flex', gap: 8, marginTop: 8, flexWrap: 'wrap' }}>
                {onDeleteCorrection && (
                  <button
                    type="button"
                    onClick={() => void onDeleteCorrection(correction)}
                    style={{
                      border: '1px solid #fecaca', borderRadius: 8, background: '#fff', color: '#dc2626', cursor: 'pointer',
                      padding: '5px 12px', fontSize: 12, display: 'inline-flex', alignItems: 'center', gap: 6,
                    }}
                  >
                    Удалить
                  </button>
                )}
                {onEditCorrection && (
                  <button
                    type="button"
                    onClick={() => onEditCorrection(correction)}
                    style={{
                      border: '1px solid #e2e8f0', borderRadius: 8, background: '#fff', cursor: 'pointer',
                      padding: '5px 12px', fontSize: 12, display: 'inline-flex', alignItems: 'center', gap: 6,
                    }}
                  >
                    Редактировать
                  </button>
                )}
              </div>
            )}
          </div>
        ))
      ) : (
        <div style={{ fontSize: 12, color: '#999' }}>Нет данных</div>
      )}
    </div>
  );
}

/**
 * Knowledge Card — reader-facing представление знаний сущности.
 *
 * Показывает утверждения, их классификацию, уверенность, источник и
 * происхождение (provenance приходит из backend; фронтенд не присваивает
 * статусы и не разрешает противоречия). Пустые секции — «Нет данных».
 */
export function KnowledgeCardView({ card, onOpenEntity, corrections, onDecideCorrection, onDeleteCorrection, onEditCorrection, onCreateCorrection, canDecide }: KnowledgeCardViewProps) {
  const sources = Array.isArray(card.sources) ? card.sources : [];
  const primary = card.primary_entity;
  const suggestions = Array.isArray(card.search_suggestions) ? card.search_suggestions : [];

  return (
    <div style={{ display: 'grid', gap: 16 }}>
      <LCard
        title={
          <span>
            <GlobalOutlined style={{ marginRight: 8 }} />
            {card.metadata?.entity_name || card.metadata?.entity_id || 'Карточка знания'}
          </span>
        }
        bordered={false}
        style={{ background: 'var(--surface-bg)' }}
      >
        <div style={{ display: 'grid', gap: 10 }}>
          {card.metadata?.coverage_note && (
            <div style={{ fontSize: 12, color: '#64748b' }}>{card.metadata.coverage_note}</div>
          )}

          {/* Primary entity: описание + провенанс уровня World Model/MAP_DATA */}
          {primary ? (
            <div style={{ border: '1px solid #eef2f7', borderRadius: 10, padding: 12, background: '#fff' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                <strong style={{ fontSize: 14 }}>{primary.name_ru || primary.name}</strong>
                {primary.category && <LTag style={{ margin: 0, fontSize: 10 }}>{primary.category}</LTag>}
                <LevelBadge level={primary.source_level} confidence={primary.confidence} />
              </div>
              {primary.description && (
                <div style={{ fontSize: 13, color: '#475569', marginTop: 6, lineHeight: 1.6 }}>
                  {primary.description}
                </div>
              )}
              <div style={{ fontSize: 11, color: '#94a3b8', marginTop: 6 }}>
                Классификация: {categoryLabel(primary.provenance_category)}
                {primary.source && <> · Источник: {primary.source}</>}
                {primary.provenance?.notes && <> · {primary.provenance.notes}</>}
              </div>
            </div>
          ) : (
            <div style={{ fontSize: 12, color: '#999' }}>
              Данные о сущности отсутствуют в карточке
            </div>
          )}

          {/* Источники с утверждениями */}
          <div style={{ display: 'grid', gap: 12 }}>
            <p style={{ margin: 0 }}>
              <strong>Источники знаний ({sources.length})</strong>
            </p>
            {sources.length > 0 ? (
              sources.map((source) => <SourceSection key={source.source_name} source={source} entityId={card.metadata?.entity_id || ''} />)
            ) : (
              <div style={{ fontSize: 12, color: '#999' }}>Нет данных</div>
            )}
          </div>

          {/* Обоснованность: статусы утверждений и учёт конфликтов */}
          <ConfidenceSection card={card} />

          {/* Исправления (correction proposals) — только если backend вернул их для субъекта */}
          <CorrectionsSection
            corrections={corrections}
            onDecideCorrection={onDecideCorrection}
            onDeleteCorrection={onDeleteCorrection}
            onEditCorrection={onEditCorrection}
            onCreateCorrection={onCreateCorrection}
            canDecide={canDecide}
          />

          {/* Связи, переходы, неопределённость */}
          <RelationsSection card={card} onOpenEntity={onOpenEntity} />

          {suggestions.length > 0 && (
            <div>
              <p style={{ margin: '0 0 6px' }}><strong>Что можно спросить дальше</strong></p>
              <LSpace size={6} wrap>
                {suggestions.map((s, i) => (
                  <LTag key={i} style={{ margin: 0 }}>{s}</LTag>
                ))}
              </LSpace>
            </div>
          )}
        </div>
      </LCard>
    </div>
  );
}

export default KnowledgeCardView;
