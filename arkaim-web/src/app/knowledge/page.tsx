'use client';

import React, { useState, useEffect } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { api } from '@/shared/lib/api';
import { useAuth } from '@/app/providers';
import { ProtectedRoute } from '@/shared/lib/guards';
import { KnowledgeTraceCard } from '@/shared/ui/KnowledgeTraceCard';
import { KnowledgeCardView } from '@/shared/ui/KnowledgeCardView';
import { getKnowledgeTrace, getKnowledgeCard, getKnowledgeCorrections, confirmKnowledgeCorrection, rejectKnowledgeCorrection, createKnowledgeCorrection, deleteKnowledgeCorrection, updateKnowledgeCorrection, type KnowledgeTrace, type KnowledgeCard, type KnowledgeCorrection } from '@/shared/api/contracts/knowledge';
import { CreateCorrectionModal } from '@/shared/ui/CreateCorrectionModal';
import { EditCorrectionModal } from '@/shared/ui/EditCorrectionModal';
import { LCard, LInput, LButton, LSpace, LSpin, LEmpty, LTable, LTag, LTabs, toast } from '@/shared/ui/light';
import { SearchOutlined, BookOutlined, EyeOutlined, ClockCircleOutlined, FileTextOutlined } from '@ant-design/icons';
import { StateView } from '@/shared/ui/StateView';

type KnowledgeEntity = {
  entity_id: string;
  name: string;
  category: string;
};

type SearchResponse = {
  query: string;
  entities: KnowledgeEntity[];
  total: number;
};

function errorDescription(error: unknown): string {
  return error instanceof Error
    ? `Сервер ответил ошибкой: ${error.message}.`
    : 'Проверьте связь с сервером и повторите попытку.';
}

function KnowledgeSearchContent() {
  const { user } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();
  // EDITOR/ADMIN — только они могут подтверждать/отклонять исправления
  // (backend: require_role('editor', 'admin') на /knowledge/corrections/*/{confirm,reject}).
  const canDecide = user ? user.role === 'editor' || user.role === 'admin' : false;

  const [searchQuery, setSearchQuery] = useState('');
  const [entities, setEntities] = useState<KnowledgeEntity[]>([]);
  const [total, setTotal] = useState<number | null>(null);
  const [searchLoading, setSearchLoading] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [searched, setSearched] = useState(false);

  const [selectedEntity, setSelectedEntity] = useState<KnowledgeEntity | null>(null);
  const [trace, setTrace] = useState<KnowledgeTrace | null>(null);
  const [traceLoading, setTraceLoading] = useState(false);
  const [traceError, setTraceError] = useState<string | null>(null);

  const [card, setCard] = useState<KnowledgeCard | null>(null);
  const [cardLoading, setCardLoading] = useState(false);
  const [cardError, setCardError] = useState<string | null>(null);

  const [corrections, setCorrections] = useState<KnowledgeCorrection[]>([]);

  const [showCreateCorrection, setShowCreateCorrection] = useState(false);
  const [editingCorrection, setEditingCorrection] = useState<KnowledgeCorrection | null>(null);

  const [activeTab, setActiveTab] = useState<'card' | 'trace'>('card');

  const runSearch = async () => {
    const q = searchQuery.trim();
    if (q.length < 2) return;
    setSearchLoading(true);
    setSearchError(null);
    setSearched(true);
    try {
      const qs = new URLSearchParams({ q, limit: '20' }).toString();
      const data = await api.get<SearchResponse>(`/knowledge/cards/search?${qs}`, {});
      const found = data?.entities ?? [];
      setEntities(found);
      setTotal(typeof data?.total === 'number' ? data.total : found.length);
    } catch (e) {
      setEntities([]);
      setTotal(null);
      setSearchError(errorDescription(e));
      toast.error('Не удалось выполнить поиск по карточкам знаний');
    } finally {
      setSearchLoading(false);
    }
  };

  const handleSearch = async (entityId: string) => {
    setTrace(null);
    setTraceError(null);
    setTraceLoading(true);
    try {
      setTrace(await getKnowledgeTrace(entityId));
    } catch (e) {
      setTrace(null);
      setTraceError(errorDescription(e));
      toast.error('Не удалось загрузить трассировку знаний');
    } finally {
      setTraceLoading(false);
    }
  };

  const handleLoadCard = async (entityId: string) => {
    setCard(null);
    setCardError(null);
    setCardLoading(true);
    try {
      setCard(await getKnowledgeCard(entityId));
    } catch (e) {
      setCard(null);
      setCardError(errorDescription(e));
      toast.error('Не удалось загрузить карточку знания');
    } finally {
      setCardLoading(false);
    }
  };

  const handleLoadCorrections = async (subjectId: string) => {
    setCorrections([]);
    try {
      const next = await getKnowledgeCorrections({ subject_id: subjectId });
      setCorrections(Array.isArray(next) ? next : []);
    } catch {
      setCorrections([]);
    }
  };

  // Deep-link: /knowledge?entity_id=… → сразу открыть карточку выбранной сущности.
  useEffect(() => {
    const entityId = searchParams.get('entity_id');
    if (entityId) {
      setSelectedEntity({ entity_id: entityId, name: entityId, category: '' });
      setActiveTab('card');
      void handleLoadCard(entityId);
      void handleSearch(entityId);
      void handleLoadCorrections(entityId);
    }
  }, [searchParams]);
  // Обновление URL при выборе/сбросе сущности (без перезагрузки страницы).
  const updateUrlEntity = (entityId: string | null) => {
    const params = new URLSearchParams(searchParams.toString());
    if (entityId) {
      params.set('entity_id', entityId);
    } else {
      params.delete('entity_id');
    }
    const qs = params.toString();
    router.replace(qs ? `/knowledge?${qs}` : '/knowledge', { scroll: false });
  };

  const handleDecideCorrection = async (correction: KnowledgeCorrection, decision: 'confirm' | 'reject') => {
    const decidedAt = new Date().toISOString();
    const decisionBy = user?.id ?? correction.decision_by ?? 'reader';
    try {
      if (decision === 'confirm') {
        await confirmKnowledgeCorrection({
          correctionId: correction.id,
          replacementClaimId: correction.replacement_claim_id ?? '',
          decisionBy,
          decidedAt,
          affectedReasoningIds: correction.affected_reasoning_ids,
        });
      } else {
        await rejectKnowledgeCorrection({
          correctionId: correction.id,
          reason: correction.reason || 'Пользователь отклонил предложение об исправлении',
          decisionBy,
          decidedAt,
          affectedReasoningIds: correction.affected_reasoning_ids,
        });
      }
      await handleLoadCorrections(selectedEntity?.entity_id ?? card?.metadata?.entity_id ?? '');
    } catch {
      toast.error('Не удалось сохранить решение об исправлении');
    }
  };

  const handleCreateCorrection = async (values: { findingId: string; subjectId: string; reason: string }) => {
    try {
      await createKnowledgeCorrection(values);
      toast.success('Исправление создано');
      setShowCreateCorrection(false);
      await handleLoadCorrections(values.subjectId);
    } catch {
      toast.error('Не удалось создать исправление');
    }
  };

  const handleDeleteCorrection = async (correction: KnowledgeCorrection) => {
    const confirmed = window.confirm('Удалить это PENDING-предложение об исправлении? Решение не будет зафиксировано.');
    if (!confirmed) return;
    try {
      await deleteKnowledgeCorrection(correction.id);
      toast.success('Исправление удалено');
      await handleLoadCorrections(selectedEntity?.entity_id ?? card?.metadata?.entity_id ?? '');
    } catch {
      toast.error('Не удалось удалить исправление');
    }
  };

  const handleEditCorrection = (correction: KnowledgeCorrection) => {
    setEditingCorrection(correction);
  };

  const handleUpdateCorrection = async (values: {
    reason: string;
    evidenceIds: string[];
    affectedReasoningIds: string[];
    supersededClaimIds: string[];
    temporalReferenceIds: string[];
  }) => {
    if (!editingCorrection) return;
    try {
      await updateKnowledgeCorrection({
        correctionId: editingCorrection.id,
        reason: values.reason,
        evidenceIds: values.evidenceIds,
        affectedReasoningIds: values.affectedReasoningIds,
        supersededClaimIds: values.supersededClaimIds,
        temporalReferenceIds: values.temporalReferenceIds,
      });
      toast.success('Исправление обновлено');
      setEditingCorrection(null);
      await handleLoadCorrections(selectedEntity?.entity_id ?? card?.metadata?.entity_id ?? '');
    } catch (e: unknown) {
      // ApiError: 422 от backend — error.message (шапка) + error.details (перечень)
      const apiError = e as { details?: unknown; message?: string; status?: number } | null;
      let msg: string;
      if (apiError?.status === 422 && apiError.details) {
        const d = apiError.details;
        if (Array.isArray(d)) {
          const lines = d.map((item) =>
            typeof item === 'object' && item !== null
              ? String((item as Record<string, unknown>).message ?? JSON.stringify(item))
              : String(item),
          );
          // Шапка + конкретные проблемы; введённые данные не теряются —
          // модалка не закрывается.
          msg = apiError.message ? `${apiError.message}:\n${lines.join('\n')}` : lines.join('\n');
        } else {
          msg = JSON.stringify(d);
        }
      } else if (apiError?.message) {
        msg = apiError.message;
      } else if (e instanceof Error) {
        msg = e.message;
      } else {
        msg = 'Не удалось обновить исправление';
      }
      toast.error(msg);
    }
  };

  const handleSelect = (entity: KnowledgeEntity) => {
    setSelectedEntity(entity);
    setActiveTab('card');
    void handleLoadCard(entity.entity_id);
    void handleSearch(entity.entity_id);
    void handleLoadCorrections(entity.entity_id);
    updateUrlEntity(entity.entity_id);
  };

  /** Открыть связанную сущность прямо из карточки (переход в той же странице). */
  const handleOpenEntity = (entityId: string) => {
    const entity: KnowledgeEntity = {
      entity_id: entityId,
      name: entityId,
      category: '',
    };
    setSelectedEntity(entity);
    setActiveTab('card');
    void handleLoadCard(entityId);
    void handleSearch(entityId);
    void handleLoadCorrections(entityId);
    updateUrlEntity(entityId);
  };

  const handleReset = () => {
    setSelectedEntity(null);
    setTrace(null);
    setTraceError(null);
    setCard(null);
    setCardError(null);
    setCorrections([]);
    updateUrlEntity(null);
  };

  if (searchError) {
    return (
      <StateView
        state="error"
        title="Не удалось выполнить поиск по карточкам знаний"
        description={searchError}
        onRetry={() => void runSearch()}
      />
    );
  }

  const showEmpty = !searchLoading && !searchError && searched && entities.length === 0;
  const controlDisabled = searchQuery.trim().length < 2;

  return (
    <div style={{ maxWidth: 1100, margin: '0 auto' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 24 }}>
        <div>
          <h2 style={{ marginBottom: 4 }}><BookOutlined style={{ marginRight: 8, verticalAlign: 'middle' }} />Knowledge Cards</h2>
          <span style={{ color: '#94a3b8' }}>Поиск сущностей, карточка знаний с provenance утверждений и трассировка доказательств из книги.</span>
        </div>
      </div>

      <LCard title="Поиск сущности" style={{ marginBottom: 24 }}>
        <div style={{ display: 'flex', gap: 8, marginBottom: 16, flexWrap: 'wrap' }}>
          <div style={{ flex: 1, minWidth: 280 }}>
            <LInput
              prefix={<SearchOutlined />}
              placeholder="Введите название сущности (например: Аркаим, Страна Городов)"
              value={searchQuery}
              onChange={e => setSearchQuery(e.target.value)}
              onPressEnter={() => void runSearch()}
              size="large"
            />
          </div>
          <LButton
            type="primary"
            icon={<SearchOutlined />}
            onClick={() => void runSearch()}
            disabled={controlDisabled}
          >
            Найти
          </LButton>
        </div>
        {searchLoading ? (
          <div style={{ textAlign: 'center', padding: 24 }}><LSpin size="large" /></div>
        ) : showEmpty ? (
          <LEmpty description="Сущностей не найдено. Попробуйте другой запрос." />
        ) : entities.length > 0 ? (
          <div style={{ marginTop: 12 }}>
            <p style={{ margin: '0 0 8px', color: '#666', fontSize: 12 }}>
              Найдено сущностей: <strong>{total ?? entities.length}</strong>
            </p>
            <LTable
              columns={[
                {
                  title: 'Название',
                  dataIndex: 'name',
                  key: 'name',
                  render: (name: unknown) => <strong>{String(name)}</strong>,
                },
                {
                  title: 'Категория',
                  dataIndex: 'category',
                  key: 'category',
                  render: (cat: unknown) => <LTag>{String(cat || '—')}</LTag>,
                },
                {
                  title: 'ID',
                  dataIndex: 'entity_id',
                  key: 'entity_id',
                  render: (id: unknown) => <code style={{ fontSize: 12, color: '#666' }}>{String(id)}</code>,
                },
                {
                  title: 'Действие',
                  key: 'action',
                  render: (_: unknown, record: unknown) => (
                    <LButton
                      size="small"
                      type="primary"
                      icon={<EyeOutlined />}
                      onClick={() => handleSelect(record as KnowledgeEntity)}
                    >
                      Открыть карточку
                    </LButton>
                  ),
                },
              ]}
              dataSource={entities}
              rowKey="entity_id"
              size="small"
              pagination={{ pageSize: 10 }}
            />
          </div>
        ) : null}
      </LCard>

      {selectedEntity && (
        <>
          <LSpace style={{ marginBottom: 16, justifyContent: 'space-between', alignItems: 'center' }}>
            <div>
              <strong>Выбрана сущность:</strong>{' '}
              <span style={{ color: '#1890ff', fontWeight: 600 }}>
                {selectedEntity.name} · {selectedEntity.entity_id}
              </span>
            </div>
            <LButton onClick={() => handleReset()} icon={<ClockCircleOutlined />}>
              Сбросить
            </LButton>
          </LSpace>

          <LTabs
            activeKey={activeTab}
            onChange={(key) => setActiveTab(key as 'card' | 'trace')}
            items={[
              {
                key: 'card',
                label: <><FileTextOutlined /> Карточка знания</>,
                children: cardLoading ? (
                  <div style={{ textAlign: 'center', padding: 48 }}><LSpin size="large" /></div>
                ) : cardError ? (
                  <StateView
                    state="error"
                    title="Карточка знания не загружена"
                    description={cardError}
                    onRetry={() => void handleLoadCard(selectedEntity.entity_id)}
                  />
                ) : card ? (
                  <KnowledgeCardView
                    card={card}
                    onOpenEntity={handleOpenEntity}
                    corrections={corrections}
                    onDecideCorrection={handleDecideCorrection}
                    onDeleteCorrection={handleDeleteCorrection}
                    onEditCorrection={handleEditCorrection}
                    canDecide={canDecide}
                    onCreateCorrection={() => setShowCreateCorrection(true)}
                  />
                ) : (
                  <StateView state="empty" title="Карточка знания не загружена" />
                ),
              },
              {
                key: 'trace',
                label: <><EyeOutlined /> Трассировка</>,
                children: traceLoading ? (
                  <div style={{ textAlign: 'center', padding: 48 }}><LSpin size="large" /></div>
                ) : traceError ? (
                  <StateView
                    state="error"
                    title="Трассировка не загружена"
                    description={traceError}
                    onRetry={() => void handleSearch(selectedEntity.entity_id)}
                  />
                ) : (
                  <KnowledgeTraceCard trace={trace ?? undefined} />
                ),
              },
            ]}
          />
        </>
      )}

      {showCreateCorrection && selectedEntity && (
        <CreateCorrectionModal
          open={showCreateCorrection}
          subjectId={selectedEntity.entity_id}
          onClose={() => setShowCreateCorrection(false)}
          onSubmit={handleCreateCorrection}
        />
      )}

      {editingCorrection && (
        <EditCorrectionModal
          open={!!editingCorrection}
          correction={editingCorrection}
          onClose={() => setEditingCorrection(null)}
          onSubmit={handleUpdateCorrection}
        />
      )}
    </div>
  );
}

export function KnowledgePage() {
  return (
    <ProtectedRoute>
      <KnowledgeSearchContent />
    </ProtectedRoute>
  );
}

export default KnowledgePage;
