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

export function EditCorrectionModal({ open, correction, onClose, onSubmit }: EditCorrectionModalProps) {
  const [reason, setReason] = useState(correction.reason ?? '');
  const [evidence, setEvidence] = useState(correction.evidence_ids.join(', '));
  const [reasoning, setReasoning] = useState(correction.affected_reasoning_ids.join(', '));
  const [superseded, setSuperseded] = useState(correction.superseded_claim_ids.join(', '));
  const [temporal, setTemporal] = useState(correction.temporal_reference_ids.join(', '));
  const [submitting, setSubmitting] = useState(false);

  const parseList = (value: string): string[] =>
    value.split(',').map((v) => v.trim()).filter(Boolean);

  const handleSubmit = async () => {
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
            Связанные свидетельства (evidence_ids, через запятую)
          </label>
          <LInput
            value={evidence}
            onChange={(e) => setEvidence(e.target.value)}
            placeholder="ev_1, ev_2"
          />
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
        </div>
        <div style={{ fontSize: 11, color: '#94a3b8' }}>
          Статус исправления ({correction.status}) и метаданные решения (decision_by, decided_at) не изменяются через эту форму.
        </div>
      </div>
      <div style={{ marginTop: 16, display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
        <LButton onClick={onClose}>Отмена</LButton>
        <LButton type="primary" loading={submitting} onClick={() => void handleSubmit()}>
          Сохранить
        </LButton>
      </div>
    </LModal>
  );
}

export default EditCorrectionModal;
