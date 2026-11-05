'use client';

/**
 * EntityCard — интерактивная плашка связанной сущности под ответом книги.
 *
 * Отображает имя, категорию и краткое описание сущности, а также кнопку
 * перехода в World. Клик навигирует на существующий маршрут /world-engine
 * с query-параметром entity_id (глубокая ссылка обрабатывается страницей
 * World Engine через её же контракт GET /book/world/entity/{id}/context).
 * Дополнительно передаётся session_id для сквозной истории навигации.
 */

import { useRouter } from 'next/navigation';
import { ClockCircleOutlined, GlobalOutlined, ExclamationCircleOutlined } from '@ant-design/icons';
import { LButton, LTag } from '@/shared/ui/light';
import type { RelatedEntity } from '@/shared/api/contracts/book';

/** Цветовая карта уровней достоверности World Engine. */
function levelColor(level: string | null | undefined): string {
  switch (level) {
    case 'CANON': return '#4ade80';
    case 'AUTHOR_INTERPRETATION': return '#60a5fa';
    case 'HISTORICAL': return '#60a5fa';
    case 'MYTHOLOGICAL': return '#facc15';
    case 'SCIENTIFIC': return '#facc15';
    case 'SYSTEM_INTERPRETATION': return '#fb923c';
    case 'USER_HYPOTHESIS': return '#f87171';
    default: return '#94a3b8';
  }
}

/** Бейдж уровня: предупреждение для интерпретаций и гипотез. */
function LevelBadge({ source_level }: { source_level: string | null | undefined }) {
  if (!source_level) return null;
  const isWarning = source_level !== 'CANON' && source_level !== 'AUTHOR_INTERPRETATION' && source_level !== 'HISTORICAL';
  return (
    <LTag
      style={{
        margin: 0,
        background: levelColor(source_level) + '22',
        color: levelColor(source_level),
        borderColor: levelColor(source_level) + '44',
        fontSize: 10,
        fontWeight: isWarning ? 600 : 400,
      }}
    >
      {isWarning && <ExclamationCircleOutlined style={{ fontSize: 9, marginRight: 3 }} />}
      {source_level}
    </LTag>
  );
}

export function EntityCard({ entity, sessionId }: { entity: RelatedEntity; sessionId?: string }) {
  const router = useRouter();

  const openEntity = () => {
    const query = new URLSearchParams({ entity_id: entity.entity_id });
    if (sessionId) query.set('session', sessionId);
    router.push(`/world-engine?${query.toString()}`);
  };

  const openTemporalContext = () => {
    const query = new URLSearchParams({ entity: entity.entity_id });
    if (sessionId) query.set('session', sessionId);
    router.push(`/temporal?${query.toString()}`);
  };

  const conf = entity.confidence;
  const confColor = conf == null ? '#94a3b8' : conf >= 0.7 ? '#4ade80' : conf >= 0.5 ? '#facc15' : '#f87171';
  const isLowConfidence = conf != null && conf < 0.5;

  return (
    <div
      style={{
        padding: '10px 12px',
        border: isLowConfidence ? '1px solid #fb923c44' : '1px solid #334155',
        borderRadius: 10,
        background: isLowConfidence ? '#fb923c08' : '#18212f',
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
        <strong style={{ fontSize: 14, color: '#e2e8f0' }}>{entity.name}</strong>
        {entity.entity_type && (
          <LTag style={{ margin: 0, background: '#334155', color: '#93c5fd', borderColor: '#475569', fontSize: 11 }}>
            {entity.entity_type}
          </LTag>
        )}
        {/* Индикатор достоверности из World Engine: процент + бейдж уровня */}
        {conf != null && (
          <span style={{ fontSize: 12, color: confColor, fontWeight: 600 }}>
            {Math.round(conf * 100)}%
          </span>
        )}
        <LevelBadge source_level={entity.source_level} />
        {/* Источник данных World Engine (COSMOLOGY.json, MAP_DATA.json…) */}
        {entity.source && (
          <span style={{ fontSize: 10, color: '#64748b' }} title={entity.provenance_notes || entity.source}>
            {entity.source}
          </span>
        )}
      </div>
      {entity.description && (
        <div style={{ marginTop: 4, fontSize: 12, color: '#94a3b8', lineHeight: 1.5 }}>
          {entity.description.length > 180 ? `${entity.description.slice(0, 180)}…` : entity.description}
        </div>
      )}
      {/* Предупреждение для низкой достоверности */}
      {isLowConfidence && (
        <div style={{ marginTop: 4, fontSize: 11, color: '#fb923c' }}>
          <ExclamationCircleOutlined style={{ fontSize: 10, marginRight: 4 }} />
          Неподтверждённый источник — интерпретация
        </div>
      )}
      <div style={{ display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap', marginTop: 6 }}>
        <LButton
          type="link"
          size="small"
          icon={<GlobalOutlined />}
          onClick={openEntity}
          style={{ padding: 0, height: 'auto', fontSize: 13 }}
        >
          Открыть в World →
        </LButton>
        <LButton
          type="link"
          size="small"
          icon={<ClockCircleOutlined />}
          onClick={openTemporalContext}
          style={{ padding: 0, height: 'auto', fontSize: 13, color: '#fdba74' }}
        >
          Временной контекст →
        </LButton>
      </div>
    </div>
  );
}