'use client';

import React, { useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { BookOutlined } from '@ant-design/icons';
import { LCard, LButton, LSpin, LAlert, LTag } from '@/shared/ui/light';
import {
  getKnowledgeCorrections,
  getReasonings,
  type KnowledgeCorrection,
  type KnowledgeReasoning,
} from '@/shared/api/contracts/knowledge';

type CorrectionsReasoningsSectionProps = {
  subjectId: string;
  title?: string;
  /** Показывать кнопку перехода в Knowledge Card (признак: раздел вне /knowledge). */
  showCardLink?: boolean;
};

const CORRECTION_STATUS_LABELS: Record<string, string> = {
  PENDING: 'Ожидает рассмотрения',
  CONFIRMED: 'Подтверждено',
  REJECTED: 'Отклонено',
};

const CORRECTION_STATUS_COLORS: Record<string, string> = {
  PENDING: '#d97706',
  CONFIRMED: '#16a34a',
  REJECTED: '#dc2626',
};

const REASONING_STATUS_LABELS: Record<string, string> = {
  RESOLVED: 'Разрешено',
  REJECTED: 'Отклонено',
  HYPOTHESIS: 'Гипотеза',
};

const REASONING_STATUS_COLORS: Record<string, string> = {
  RESOLVED: '#16a34a',
  REJECTED: '#dc2626',
  HYPOTHESIS: '#d97706',
};

export function CorrectionsReasoningsSection({ subjectId, title = 'Исправления и рассуждения', showCardLink = true }: CorrectionsReasoningsSectionProps) {
  const correctionsQuery = useQuery({
    queryKey: ['corrections', subjectId],
    queryFn: () => getKnowledgeCorrections({ subject_id: subjectId }),
  });

  const reasoningsQuery = useQuery({
    queryKey: ['reasonings', subjectId],
    queryFn: () => getReasonings({ subject_id: subjectId }),
  });

  const corrections = useMemo(
    () => (correctionsQuery as { data?: KnowledgeCorrection[] }).data ?? [],
    [correctionsQuery],
  );
  const reasonings = useMemo(
    () => (reasoningsQuery as { data?: KnowledgeReasoning[] }).data ?? [],
    [reasoningsQuery],
  );

  const pendingCount = useMemo(
    () => corrections.filter((c) => c.status === 'PENDING').length,
    [corrections],
  );
  const confirmedCount = useMemo(
    () => corrections.filter((c) => c.status === 'CONFIRMED').length,
    [corrections],
  );
  const rejectedCount = useMemo(
    () => corrections.filter((c) => c.status === 'REJECTED').length,
    [corrections],
  );

  return (
    <LCard
      title={title}
      size="small"
      style={{ width: '100%' }}
      extra={
        showCardLink ? (
          <LButton
            size="small"
            icon={<BookOutlined />}
            onClick={() => {
              window.location.href = `/knowledge?entity_id=${encodeURIComponent(subjectId)}`;
            }}
          >
            Открыть в Knowledge Card
          </LButton>
        ) : undefined
      }
    >
      <div style={{ display: 'grid', gap: 12 }}>
        {correctionsQuery.isLoading || reasoningsQuery.isLoading ? (
          <div style={{ textAlign: 'center', padding: 12 }}><LSpin size="small" /></div>
        ) : (correctionsQuery.isError || reasoningsQuery.isError) ? (
          <LAlert
            type="error"
            showIcon
            message="Не удалось загрузить коррекции и рассуждения"
            description={
              (correctionsQuery.error instanceof Error ? correctionsQuery.error.message
                : reasoningsQuery.error instanceof Error ? reasoningsQuery.error.message
                : 'Проверьте подключение.')
            }
          />
        ) : (
          <div style={{ display: 'grid', gap: 10 }}>
            {/* Сводка по коррекциям */}
            {corrections.length > 0 && (
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                {pendingCount > 0 && (
                  <LTag style={{ margin: 0, background: CORRECTION_STATUS_COLORS.PENDING + '22', color: CORRECTION_STATUS_COLORS.PENDING, borderColor: CORRECTION_STATUS_COLORS.PENDING + '44' }}>
                    Ожидает: {pendingCount}
                  </LTag>
                )}
                {confirmedCount > 0 && (
                  <LTag style={{ margin: 0, background: CORRECTION_STATUS_COLORS.CONFIRMED + '22', color: CORRECTION_STATUS_COLORS.CONFIRMED, borderColor: CORRECTION_STATUS_COLORS.CONFIRMED + '44' }}>
                    Подтверждено: {confirmedCount}
                  </LTag>
                )}
                {rejectedCount > 0 && (
                  <LTag style={{ margin: 0, background: CORRECTION_STATUS_COLORS.REJECTED + '22', color: CORRECTION_STATUS_COLORS.REJECTED, borderColor: CORRECTION_STATUS_COLORS.REJECTED + '44' }}>
                    Отклонено: {rejectedCount}
                  </LTag>
                )}
              </div>
            )}

            {/* Список коррекций */}
            {corrections.length > 0 ? (
              <div style={{ display: 'grid', gap: 8 }}>
                <strong style={{ fontSize: 13 }}>Коррекции ({corrections.length})</strong>
                {corrections.map((correction) => (
                  <CorrectionItem key={correction.id} correction={correction} />
                ))}
              </div>
            ) : (
              <div style={{ fontSize: 12, color: '#999' }}>Коррекций нет</div>
            )}

            {/* Список рассуждений */}
            {reasonings.length > 0 ? (
              <div style={{ display: 'grid', gap: 8 }}>
                <strong style={{ fontSize: 13 }}>Рассуждения ({reasonings.length})</strong>
                {reasonings.map((reasoning) => (
                  <ReasoningItem key={reasoning.id} reasoning={reasoning} />
                ))}
              </div>
            ) : (
              <div style={{ fontSize: 12, color: '#999' }}>Рассуждений нет</div>
            )}
          </div>
        )}
      </div>
    </LCard>
  );
}

function CorrectionItem({ correction }: { correction: KnowledgeCorrection }) {
  const statusColor = CORRECTION_STATUS_COLORS[correction.status] || '#64748b';
  return (
    <div style={{ padding: 8, border: '1px solid var(--card-border)', borderRadius: 6, background: 'var(--surface-bg)' }}>
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
        <LTag style={{ margin: 0, background: statusColor + '22', color: statusColor, borderColor: statusColor + '44' }}>
          {CORRECTION_STATUS_LABELS[correction.status] || correction.status}
        </LTag>
        <span style={{ fontSize: 11, color: '#94a3b8', fontFamily: 'monospace' }}>{correction.id}</span>
      </div>
      {correction.reason && (
        <div style={{ marginTop: 4, fontSize: 12, color: '#555' }}>{correction.reason}</div>
      )}
      {(correction.superseded_claim_ids.length > 0 || correction.replacement_claim_id) && (
        <div style={{ marginTop: 4, display: 'grid', gap: 2 }}>
          {correction.superseded_claim_ids.length > 0 && (
            <div style={{ display: 'flex', gap: 4, flexWrap: 'wrap' }}>
              <span style={{ fontSize: 10, fontWeight: 600, color: '#dc2626' }}>до:</span>
              {correction.superseded_claim_ids.map((id) => (
                <span key={id} style={{ fontSize: 11, color: '#6b7280', textDecoration: 'line-through', fontFamily: 'monospace' }}>{id}</span>
              ))}
            </div>
          )}
          {correction.replacement_claim_id && (
            <div style={{ display: 'flex', gap: 4, flexWrap: 'wrap' }}>
              <span style={{ fontSize: 10, fontWeight: 600, color: '#059669' }}>после:</span>
              <span style={{ fontSize: 11, color: '#065f46', fontFamily: 'monospace' }}>{correction.replacement_claim_id}</span>
            </div>
          )}
        </div>
      )}
      <div style={{ fontSize: 10, color: '#94a3b8' }}>
        <span>Решение: </span>
        <span>{correction.decision_by}</span>
        {correction.decided_at && <span> · {correction.decided_at}</span>}
      </div>
    </div>
  );
}

function ReasoningItem({ reasoning }: { reasoning: KnowledgeReasoning }) {
  const statusColor = REASONING_STATUS_COLORS[reasoning.status] || '#64748b';
  return (
    <div style={{ padding: 8, border: '1px solid var(--card-border)', borderRadius: 6, background: 'var(--surface-bg)' }}>
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
        <LTag style={{ margin: 0, background: statusColor + '22', color: statusColor, borderColor: statusColor + '44' }}>
          {REASONING_STATUS_LABELS[reasoning.status] || reasoning.status}
        </LTag>
        <span style={{ fontSize: 11, color: '#94a3b8', fontFamily: 'monospace' }}>{reasoning.id}</span>
        {reasoning.confidence != null && (
          <span style={{ fontSize: 11, color: statusColor, fontWeight: 600 }}>
            {Math.round(reasoning.confidence * 100)}%
          </span>
        )}
      </div>
      {reasoning.output_text && (
        <div style={{ marginTop: 4, fontSize: 12, color: '#555' }}>{reasoning.output_text}</div>
      )}
      {reasoning.uncertainty_reasons.length > 0 && (
        <div style={{ fontSize: 10, color: '#94a3b8' }}>
          <span>Неопределённости: </span>
          <span>{reasoning.uncertainty_reasons.join('; ')}</span>
        </div>
      )}
      {reasoning.input_claims.length > 0 && (
        <div style={{ fontSize: 10, color: '#94a3b8' }}>
          <span>Источники: </span>
          <span>{reasoning.input_claims.map((c) => c.claim_id).join(', ')}</span>
        </div>
      )}
      {reasoning.method_id && (
        <div style={{ fontSize: 10, color: '#94a3b8' }}>
          <span>Метод: </span>
          <span>{reasoning.method_id}</span>
          <span> v{reasoning.method_version}</span>
        </div>
      )}
    </div>
  );
}

export default CorrectionsReasoningsSection;
