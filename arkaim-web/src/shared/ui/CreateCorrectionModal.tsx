'use client';

import React, { useState } from 'react';
import { LModal, LButton, LInput, LTextArea } from '@/shared/ui/light';

export interface CreateCorrectionFormValues {
  findingId: string;
  subjectId: string;
  reason: string;
}

export type CreateCorrectionModalProps = {
  open: boolean;
  subjectId: string;
  findingId?: string;
  onClose: () => void;
  onSubmit: (values: CreateCorrectionFormValues) => Promise<void>;
};

export function CreateCorrectionModal({ open, subjectId, findingId, onClose, onSubmit }: CreateCorrectionModalProps) {
  const [finding, setFinding] = useState(findingId ?? '');
  const [reason, setReason] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async () => {
    if (!finding.trim() || !subjectId.trim() || !reason.trim()) return;
    setSubmitting(true);
    try {
      await onSubmit({ findingId: finding.trim(), subjectId: subjectId.trim(), reason: reason.trim() });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <LModal open={open} title="Создать исправление" onCancel={onClose}>
      <div style={{ display: 'grid', gap: 12, marginTop: 16 }}>
        <div>
          <label style={{ fontSize: 12, fontWeight: 600, display: 'block', marginBottom: 4 }}>
            Finding ID
          </label>
          <LInput
            value={finding}
            onChange={(e) => setFinding(e.target.value)}
            placeholder="ID находки (например, finding_1)"
          />
        </div>
        <div>
          <label style={{ fontSize: 12, fontWeight: 600, display: 'block', marginBottom: 4 }}>
            Предмет (сущность)
          </label>
          <LInput
            value={subjectId}
            disabled
            placeholder="ID сущности"
          />
        </div>
        <div>
          <label style={{ fontSize: 12, fontWeight: 600, display: 'block', marginBottom: 4 }}>
            Причина / комментарий
          </label>
          <LTextArea
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            rows={3}
            placeholder="Опишите, что требует исправления"
          />
        </div>
      </div>
      <div style={{ marginTop: 16, display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
        <LButton onClick={onClose}>Отмена</LButton>
        <LButton
          type="primary"
          loading={submitting}
          disabled={!finding.trim() || !subjectId.trim() || !reason.trim()}
          onClick={() => void handleSubmit()}
        >
          Создать
        </LButton>
      </div>
    </LModal>
  );
}

export default CreateCorrectionModal;
