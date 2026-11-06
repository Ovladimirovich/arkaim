'use client';

import React, { useState } from 'react';
import { LModal, LButton, LInput, LTextArea } from '@/shared/ui/light';
import type { KnowledgeCorrection } from '@/shared/api/contracts/knowledge';

export type EditCorrectionModalProps = {
  open: boolean;
  correction: KnowledgeCorrection;
  onClose: () => void;
  onSubmit: (values: {
    reason: string;
    evidenceIds: string[];
    affectedReasoningIds: string[];
    supersededClaimIds: string[];
    temporalReferenceIds: string[];
  }) => Promise<void>;
};

/** Формат ID: латиница, цифры, _, -, ., / — максимум 200 символов. */
const ALLOWED_ID_RE = /^[A-Za-z0-9_.\-/]+$/;
const MAX_ID_LENGTH = 200;

/**
 * Проверить список ID (разделённых запятыми).
 * Возвращает массив строк-ошибок; пустой массив — валидно.
 */
function validateIdList(fieldLabel: string, raw: string): string[] {
  const ids = raw.split(',').map((v) => v.trim()).filter(Boolean);
  const errors: string[] = [];
  for (const id of ids) {
    if (id.length === 0) continue;
    if (id.length > MAX_ID_LENGTH) {
      errors.push(`${fieldLabel}: ID "${id.slice(0, 20)}…" слишком длинный (макс. ${MAX_ID_LENGTH})`);
    }
    if (!ALLOWED_ID_RE.test(id)) {
      errors.push(`${fieldLabel}: ID "${id}" содержит недопустимые символы (допустимы: латиница, цифры, _, -, ., /)`);
    }
    if (id !== id.trim()) {
      errors.push(`${fieldLabel}: ID "${id}" содержит лишние пробелы`);
    }
  }
  return errors;
}

export function EditCorrectionModal({ open, correction, onClose, onSubmit }: EditCorrectionModalProps) {
  const [reason, setReason] = useState(correction.reason ?? '');
  const [evidence, setEvidence] = useState(correction.evidence_ids.join(', '));
  const [reasoning, setReasoning] = useState(correction.affected_reasoning_ids.join(', '));
  const [superseded, setSuperseded] = useState(correction.superseded_claim_ids.join(', '));
  const [temporal, setTemporal] = useState(correction.temporal_reference_ids.join(', '));
  const [submitting, setSubmitting] = useState(false);

  const parseList = (value: string): string[] =>
    value.split(',').map((v) => v.trim()).filter(Boolean);

  const fieldErrors = [
    ...validateIdList('Временные ссылки', temporal),
    ...validateIdList('Связанные свидетельства', evidence),
    ...validateIdList('Затронутые рассуждения', reasoning),
    ...validateIdList('Заменённые утверждения', superseded),
  ];
  const hasErrors = fieldErrors.length > 0;

  const handleSubmit = async () => {
    if (hasErrors) return;
    setSubmitting(true);
    try {
      await onSubmit({
        reason,
        evidenceIds: parseList(evidence),
        affectedReasoningIds: parseList(reasoning),
        supersededClaimIds: parseList(superseded),
        temporalReferenceIds: parseList(temporal),
      });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <LModal open={open} title="Редактировать исправление" onCancel={onClose}>
      <div style={{ display: 'grid', gap: 12, marginTop: 16 }}>
        <div>
          <label style={{ fontSize: 12, fontWeight: 600, display: 'block', marginBottom: 4 }}>
            Причина / комментарий
          </label>
          <LTextArea
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            rows={3}
          />
        </div>
        <div>
          <label style={{ fontSize: 12, fontWeight: 600, display: 'block', marginBottom: 4 }}>
            Временные ссылки (temporal_reference_ids, через запятую)
          </label>
          <LInput
            value={temporal}
            onChange={(e) => setTemporal(e.target.value)}
            placeholder="temporal_ref_1"
          />
          {validateIdList('Временные ссылки', temporal).map((e, i) => (
            <div key={`temp-${i}`} style={{ fontSize: 11, color: '#dc2626', marginTop: 2 }}>{e}</div>
          ))}
        </div>
        <div>
          <label style={{ fontSize: 12, fontWeight: 600, display: 'block', marginBottom: 4 }}>
            Связанные свидетельства (evidence_ids, через запятую)
          </label>
          <LInput
            value={evidence}
            onChange={(e) => setEvidence(e.target.value)}
            placeholder="ev_1, ev_2"
          />
          {validateIdList('Связанные свидетельства', evidence).map((e, i) => (
            <div key={`ev-${i}`} style={{ fontSize: 11, color: '#dc2626', marginTop: 2 }}>{e}</div>
          ))}
        </div>
        <div>
          <label style={{ fontSize: 12, fontWeight: 600, display: 'block', marginBottom: 4 }}>
            Затронутые рассуждения (affected_reasoning_ids, через запятую)
          </label>
          <LInput
            value={reasoning}
            onChange={(e) => setReasoning(e.target.value)}
            placeholder="reasoning_1, reasoning_2"
          />
          {validateIdList('Затронутые рассуждения', reasoning).map((e, i) => (
            <div key={`r-${i}`} style={{ fontSize: 11, color: '#dc2626', marginTop: 2 }}>{e}</div>
          ))}
        </div>
        <div>
          <label style={{ fontSize: 12, fontWeight: 600, display: 'block', marginBottom: 4 }}>
            Заменённые утверждения (superseded_claim_ids, через запятую)
          </label>
          <LInput
            value={superseded}
            onChange={(e) => setSuperseded(e.target.value)}
            placeholder="claim_old_1, claim_old_2"
          />
          {validateIdList('Заменённые утверждения', superseded).map((e, i) => (
            <div key={`s-${i}`} style={{ fontSize: 11, color: '#dc2626', marginTop: 2 }}>{e}</div>
          ))}
        </div>
        <div style={{ fontSize: 11, color: '#94a3b8' }}>
          Статус исправления ({correction.status}) и метаданные решения (decision_by, decided_at) не изменяются через эту форму.
        </div>
      </div>
      <div style={{ marginTop: 16, display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
        <LButton onClick={onClose}>Отмена</LButton>
        <LButton
          type="primary"
          loading={submitting}
          disabled={hasErrors}
          onClick={() => void handleSubmit()}
        >
          Сохранить
        </LButton>
      </div>
    </LModal>
  );
}

export default EditCorrectionModal;
