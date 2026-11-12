'use client';

import { useState, useCallback, useRef, useEffect } from 'react';
import { LButton, LInput, LSpace, LModal } from '@/shared/ui/light';
import { PlusOutlined, SearchOutlined, MessageOutlined, EditOutlined, CheckOutlined, CloseOutlined, ExclamationCircleOutlined } from '@ant-design/icons';
import { message, Tag, Table, Select, Space, Alert, Checkbox } from 'antd';
import {
  listElements,
  getElement,
  extractScene,
  addClaim,
  addLink,
  addAuthorConstraint,
  listAuthorIntents,
  elementDecision,
  researchElement,
  checkConsistency,
  getElementHistory,
  assignClaimOwner,
  clearClaimOwner,
  listPilotOwners,
  savePilotOwner,
  cancelPilotOwner,
  type WDElementType,
  type WDElementStatus,
  type WDProvenanceCategory,
  type WDDecisionAction,
  type WDAuthorIntent,
  type WDVerificationStatus,
  type WDClaimKind,
  type WDOwnerPilot,
  type WDOwnerPilotItem,
} from '@/shared/api/contracts/world-development';
import { ProtectedRoute } from '@/shared/lib/guards';
import { useAuth } from '@/app/providers';
import { useQuery, useQueryClient } from '@tanstack/react-query';

type ElementSummary = {
  id: string;
  type: WDElementType;
  name: string;
  nature?: WDClaimKind;
  status: WDElementStatus;
  lifecycle_status?: 'proposed' | 'accepted' | 'rejected' | 'superseded';
  version: number;
  claims_count: number;
  links_count: number;
  author_constraints_count: number;
  decisions_count: number;
};

type ClaimRow = {
  id: string;
  /** Составной адрес: элемент-владелец. */
  element_id?: string;
  /** Составной адрес целиком: `${element_id}:${id}`. */
  claim_ref?: string;
  text: string;
  provenance: WDProvenanceCategory;
  kind?: WDClaimKind;
  confidence: number;
  source_ref: string;
  notes?: string;
  evidence_span?: string;
  evidence_scope?: string;
  evidence_basis?: string;
  verification_status?: WDVerificationStatus;
  owner_element_id?: string | null;
  owner_basis?: string | null;
  owner_decided_at?: string | null;
  owner_decided_by?: string | null;
};

/**
 * Три уровня знания, которые нельзя смешивать.
 * SOURCE — текст книги; ATTRIBUTE/RELATION — характеристика или связь;
 * INFERRED/DEVELOPED — вывод или творческое развитие.
 */
type ClaimGroupId =
  | 'source'
  | 'attribute'
  | 'inferred'
  | 'developed'
  | 'hypothesis'
  | 'intent';

const CLAIM_GROUPS: Array<{ id: ClaimGroupId; title: string; note: string }> = [
  {
    id: 'source',
    title: 'ИСТОЧНИК — ТЕКСТ КНИГИ',
    note: 'Буквальный фрагмент книги. Подтверждает употребление слова, но не то, что это самостоятельный объект мира.',
  },
  {
    id: 'attribute',
    title: 'ХАРАКТЕРИСТИКА ИЛИ СВЯЗЬ',
    note: 'Признак или связь между объектами. Не самостоятельные объекты мира. Происхождение каждого утверждения указано внутри.',
  },
  {
    id: 'inferred',
    title: 'ВЫВОД',
    note: 'Следствие из материала. Основание вывода должно быть указано явно.',
  },
  {
    id: 'developed',
    title: 'РАЗРАБОТАНО',
    note: 'Творческое развитие. Не цитата и не подтверждённый факт книги.',
  },
  {
    id: 'hypothesis',
    title: 'ГИПОТЕЗА',
    note: 'Предположение, требующее проверки.',
  },
  {
    id: 'intent',
    title: 'АВТОРСКОЕ УКАЗАНИЕ',
    note: 'Смысловое указание автора. Не цитата книги.',
  },
];

/**
 * Уровень знания утверждения.
 *
 * Природа (характеристика или связь) проверяется первой: именно она не даёт
 * слову из абзаца выглядеть самостоятельным объектом мира. Происхождение
 * при этом никуда не девается — оно показано меткой на карточке.
 */
function groupOfClaim(c: ClaimRow): ClaimGroupId {
  if (c.kind === 'ATTRIBUTE' || c.kind === 'RELATION') return 'attribute';
  if (c.provenance === 'SOURCE') return 'source';
  if (c.provenance === 'AUTHOR_INTENT') return 'intent';
  if (c.provenance === 'HYPOTHESIS') return 'hypothesis';
  if (c.provenance === 'DEVELOPED') return 'developed';
  return 'inferred';
}

const provenanceColor = (p: WDProvenanceCategory) => {
  switch (p) {
    case 'SOURCE': return 'green';
    case 'AUTHOR_INTENT': return 'gold';
    case 'INFERRED': return 'blue';
    case 'HYPOTHESIS': return 'orange';
    case 'DEVELOPED': return 'purple';
    default: return 'default';
  }
};

const provenanceLabel = (p: WDProvenanceCategory) => {
  switch (p) {
    case 'SOURCE': return 'ИСТОЧНИК (книга)';
    case 'AUTHOR_INTENT': return 'АВТОРСКОЕ СМЫСЛОВОЕ УКАЗАНИЕ';
    case 'INFERRED': return 'ВЫВОД';
    case 'HYPOTHESIS': return 'ГИПОТЕЗА';
    case 'DEVELOPED': return 'РАЗРАБОТАНО';
    default: return p;
  }
};

const verificationLabel = (s?: WDVerificationStatus) => {
  switch (s) {
    case 'SUPPORTED': return 'ПОДТВЕРЖДЕНО';
    case 'PARTIAL': return 'ПОДТВЕРЖДЕНО ЧАСТИЧНО';
    case 'UNVERIFIED': return 'НЕ ПОДТВЕРЖДЕНО';
    case 'CONFLICT': return 'ПРОТИВОРЕЧИЕ';
    case 'NOT_APPLICABLE': return 'НЕ ПРОВЕРЯЕТСЯ';
    default: return 'НЕТ ДАННЫХ О ПОДТВЕРЖДЕНИИ';
  }
};

const verificationColor = (s?: WDVerificationStatus) => {
  switch (s) {
    case 'SUPPORTED': return 'green';
    case 'PARTIAL': return 'cyan';
    case 'UNVERIFIED': return 'default';
    case 'CONFLICT': return 'red';
    default: return 'default';
  }
};

const kindLabel = (k?: WDClaimKind) => {
  switch (k) {
    case 'ATTRIBUTE': return 'ХАРАКТЕРИСТИКА';
    case 'RELATION': return 'СВЯЗЬ';
    case 'ENTITY': return 'ОБЪЕКТ';
    default: return 'ОБЪЕКТ';
  }
};

const kindColor = (k?: WDClaimKind) => {
  switch (k) {
    case 'ATTRIBUTE': return 'geekblue';
    case 'RELATION': return 'magenta';
    default: return 'default';
  }
};

/** Составной адрес утверждения: элемент-владелец + идентификатор claim. */
const claimKey = (c: ClaimRow, elementId: string) => `${c.element_id ?? elementId}:${c.id}`;

/**
 * Строка пилота разметки: фрагмент книги, граница доказательства,
 * подсказки и решение автора.
 */
function PilotRow({
  item,
  ownerOptions,
  canEdit,
  onSave,
  onCancel,
}: {
  item: WDOwnerPilotItem;
  ownerOptions: Array<{ id: string; name: string; type: string }>;
  canEdit: boolean;
  onSave: (itemId: string, ownerId: string | null, basis: string) => void;
  onCancel: (itemId: string) => void;
}) {
  const [owner, setOwner] = useState<string | null>(item.decision.owner_element_id ?? null);
  const [basis, setBasis] = useState(item.decision.basis ?? '');

  useEffect(() => {
    setOwner(item.decision.owner_element_id ?? null);
    setBasis(item.decision.basis ?? '');
  }, [item.decision.owner_element_id, item.decision.basis]);

  const decided = item.decision.decided;
  return (
    <div style={{ border: '1px solid #d9d9d9', borderRadius: 4, padding: 8, background: '#fff' }}>
      <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap', marginBottom: 6 }}>
        <Tag color="geekblue">{item.characteristic}</Tag>
        <Tag color={decided ? 'green' : 'default'}>
          {decided ? (item.decision.owner_element_id ? 'ВЛАДЕЛЕЦ НАЗНАЧЕН' : 'БЕЗ ВЛАДЕЛЬЦА') : 'НЕ РЕШЕНО'}
        </Tag>
        <span style={{ fontSize: 11, color: '#666' }}>абзац: {item.paragraph_id}</span>
      </div>
      <div style={{ fontSize: 11, color: '#666', marginBottom: 2 }}>Точный фрагмент книги</div>
      <div style={{ fontSize: 13, marginBottom: 6 }}>
        <span style={{ background: '#fff1b8', padding: '1px 4px', borderRadius: 2, fontWeight: 600 }}>
          {item.anchor}
        </span>
        <span style={{ color: '#666', marginLeft: 8 }}>{item.sentence}</span>
      </div>
      <div style={{ fontSize: 11, color: '#666', marginBottom: 2 }}>Граница доказательства</div>
      <div style={{ fontSize: 12, color: '#555', marginBottom: 6 }}>{item.evidence_scope}</div>
      <div style={{ fontSize: 11, color: '#666', marginBottom: 6 }}>
        Подсказки (не решение): {item.suggestions.length > 0 ? item.suggestions.join(', ') : 'нет'}
        {' — '}
        {item.suggestion_note}
      </div>
      <Space size="small" wrap>
        <Select
          style={{ minWidth: 240 }}
          placeholder="Выбрать владельца"
          allowClear
          value={owner ?? undefined}
          options={ownerOptions.map((el) => ({ value: el.id, label: `${el.name} (${el.type})` }))}
          onChange={(value) => setOwner(value ?? null)}
        />
        <LInput
          placeholder="основание решения"
          value={basis}
          onChange={(e) => setBasis(e.target.value)}
          style={{ minWidth: 260 }}
        />
        {canEdit ? (
          <>
            <LButton size="small" type="primary" onClick={() => onSave(item.id, owner, basis)}>
              Сохранить решение
            </LButton>
            {decided && (
              <LButton size="small" onClick={() => onCancel(item.id)}>
                Отменить решение
              </LButton>
            )}
          </>
        ) : (
          <span style={{ fontSize: 11, color: '#999' }}>
            Изменять решения может редактор или администратор
          </span>
        )}
      </Space>
    </div>
  );
}


function WorldDevelopmentPage() {
  const [searchQuery, setSearchQuery] = useState('');
  const [showInactive, setShowInactive] = useState(false);
  const [extractOpen, setExtractOpen] = useState(false);
  const extractTextRef = useRef<HTMLTextAreaElement | null>(null);
  const [detailOpen, setDetailOpen] = useState(false);
  const [detailId, setDetailId] = useState<string | null>(null);
  const [detailElement, setDetailElement] = useState<any>(null);
  const [claimOpen, setClaimOpen] = useState(false);
  const claimTextRef = useRef<HTMLTextAreaElement | null>(null);
  const claimBasisRef = useRef<HTMLTextAreaElement | null>(null);
  const [claimProv, setClaimProv] = useState<WDProvenanceCategory>('DEVELOPED');
  const [claimKind, setClaimKind] = useState<WDClaimKind>('ENTITY');
  const [claimWarnings, setClaimWarnings] = useState<string[]>([]);
  const [linkOpen, setLinkOpen] = useState(false);
  const linkTargetRef = useRef<HTMLInputElement | null>(null);
  const linkRelationRef = useRef<HTMLInputElement | null>(null);
  const [decisionOpen, setDecisionOpen] = useState(false);
  const [decisionAction, setDecisionAction] = useState<WDDecisionAction>('accept');
  const decisionNoteRef = useRef<HTMLTextAreaElement | null>(null);
  const [authorConstraintOpen, setAuthorConstraintOpen] = useState(false);
  const authorConstraintTextRef = useRef<HTMLInputElement | null>(null);
  const [consistencyReport, setConsistencyReport] = useState<any>(null);
  const [researchResult, setResearchResult] = useState<any>(null);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [historyData, setHistoryData] = useState<any>(null);
  const [ownerDraft, setOwnerDraft] = useState<Record<string, string>>({});

  const queryClient = useQueryClient();
  const { user } = useAuth();
  // Читать раздел могут все авторизованные; менять — редактор и администратор.
  const canEdit = user?.role === 'editor' || user?.role === 'admin';

  const { data: authorIntents = [] } = useQuery<WDAuthorIntent[]>({
    queryKey: ['wd-author-intents'],
    queryFn: async () => (await listAuthorIntents()).author_intents,
  });

  const { data: elementList, isLoading } = useQuery<{
    elements: ElementSummary[];
    active_total?: number;
    records_total?: number;
  }>({
    queryKey: ['wd-elements', searchQuery, showInactive],
    queryFn: async () => {
      const res = await listElements(undefined, 200, showInactive);
      let items = res.elements as ElementSummary[];
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        items = items.filter((e) => e.name.toLowerCase().includes(q));
      }
      return { ...res, elements: items };
    },
  });
  const elements = elementList?.elements ?? [];
  const activeTotal = elementList?.active_total;
  const recordsTotal = elementList?.records_total;

  const { data: pilot } = useQuery<WDOwnerPilot>({
    queryKey: ['wd-pilot-owners'],
    queryFn: listPilotOwners,
  });

  const handleExtract = useCallback(async () => {
    const text = extractTextRef.current?.value.trim();
    if (!text) { message.warning('Введите текст сцены'); return; }
    let success = false;
    try {
      const res = await extractScene({ scene_text: text, source: 'book' });
      message.success(`Извлечено элементов: ${res.total}`);
      success = true;
    } catch (err: any) {
      message.error(err.message || 'Ошибка извлечения');
    } finally {
      if (success) {
        setExtractOpen(false);
        if (extractTextRef.current) extractTextRef.current.value = '';
      }
      await queryClient.invalidateQueries({ queryKey: ['wd-elements'] });
    }
  }, [queryClient]);

  const openDetail = async (id: string) => {
    setDetailId(id);
    setDetailOpen(true);
    setConsistencyReport(null);
    setResearchResult(null);
    try {
      const el = await getElement(id);
      setDetailElement(el);
    } catch (err: any) {
      message.error(err.message || 'Не удалось загрузить элемент');
      setDetailOpen(false);
    }
  };

  const handleAddClaim = useCallback(async () => {
    const text = claimTextRef.current?.value.trim();
    const basis = claimBasisRef.current?.value.trim();
    if (!detailId || !text) return;
    try {
      const res = await addClaim(detailId, {
        text,
        provenance: claimProv,
        kind: claimKind,
        confidence: 0.5,
        ...(basis ? { evidence_basis: basis } : {}),
      });
      const warnings = (res as any).warnings || [];
      setClaimWarnings(warnings);
      if (warnings.length > 0) {
        message.warning(`Внимание: ${warnings.length} предупреждение(я) о конфликте с исходным материалом`);
      } else {
        message.success('Утверждение добавлено');
      }
      setClaimOpen(false);
      setClaimProv('DEVELOPED');
      setClaimKind('ENTITY');
      if (claimTextRef.current) claimTextRef.current.value = '';
      if (claimBasisRef.current) claimBasisRef.current.value = '';
      await openDetail(detailId!);
    } catch (err: any) { message.error(err.message || 'Ошибка добавления утверждения'); }
  }, [detailId, claimProv, claimKind]);

  const handleAddAuthorConstraint = useCallback(async () => {
    const intentId = authorConstraintTextRef.current?.value.trim();
    if (!detailId || !intentId) return;
    try {
      await addAuthorConstraint(detailId, { intent_id: intentId });
      message.success('Авторское намерение привязано к элементу');
      setAuthorConstraintOpen(false);
      if (authorConstraintTextRef.current) authorConstraintTextRef.current.value = '';
      await openDetail(detailId!);
    } catch (err: any) { message.error(err.message || 'Ошибка привязки намерения'); }
  }, [detailId]);

  const handleAddLink = useCallback(async () => {
    const target = linkTargetRef.current?.value.trim();
    const relation = linkRelationRef.current?.value.trim();
    if (!detailId || !target || !relation) return;
    try {
      await addLink(detailId, { target_element_id: target, relation });
      message.success('Связь добавлена');
      setLinkOpen(false);
      if (linkTargetRef.current) linkTargetRef.current.value = '';
      if (linkRelationRef.current) linkRelationRef.current.value = '';
      await openDetail(detailId!);
    } catch (err: any) { message.error(err.message || 'Ошибка добавления связи'); }
  }, [detailId]);

  const handleDecision = useCallback(async () => {
    const note = decisionNoteRef.current?.value.trim();
    if (!detailId) return;
    try {
      const res = await elementDecision(detailId, decisionAction, { action: decisionAction, by: 'editor', note });
      message.success(`Решение: ${decisionAction} (v${res.version})`);
      setDecisionOpen(false);
      if (decisionNoteRef.current) decisionNoteRef.current.value = '';
      await openDetail(detailId!);
      await queryClient.invalidateQueries({ queryKey: ['wd-elements'] });
    } catch (err: any) { message.error(err.message || 'Ошибка решения'); }
  }, [detailId, decisionAction, queryClient]);

  const handleResearch = useCallback(async () => {
    if (!detailId) return;
    try {
      const res = await researchElement({ element_id: detailId });
      setResearchResult(res);
      message.success('Контекст исследован');
    } catch (err: any) { message.error(err.message || 'Ошибка исследования'); }
  }, [detailId]);

  const handleConsistency = useCallback(async () => {
    if (!detailId) return;
    try {
      const res = await checkConsistency({ element_id: detailId });
      setConsistencyReport(res);
      message.success('Проверка выполнена');
    } catch (err: any) { message.error(err.message || 'Ошибка проверки'); }
  }, [detailId]);

  const handleOpenHistory = useCallback(async () => {
    if (!detailId) return;
    try {
      const res = await getElementHistory(detailId);
      setHistoryData(res);
      setHistoryOpen(true);
    } catch (err: any) { message.error(err.message || 'Ошибка загрузки истории'); }
  }, [detailId]);

  const handleAssignOwner = useCallback(async (
    elementId: string,
    claimId: string,
    ownerElementId: string | null,
    basis?: string,
  ) => {
    try {
      await assignClaimOwner(elementId, claimId, {
        owner_element_id: ownerElementId,
        basis: basis ?? '',
        by: 'owner',
      });
      message.success(ownerElementId ? 'Владелец назначен' : 'Решение сохранено: без владельца');
      await openDetail(elementId);
    } catch (err: any) {
      message.error(err.message || 'Не удалось назначить владельца');
    }
  }, []);

  const handleClearOwner = useCallback(async (elementId: string, claimId: string) => {
    try {
      await clearClaimOwner(elementId, claimId);
      message.success('Назначение отменено');
      await openDetail(elementId);
    } catch (err: any) {
      message.error(err.message || 'Не удалось отменить назначение');
    }
  }, []);

  const handlePilotSave = useCallback(async (itemId: string, ownerId: string | null, basis: string) => {
    try {
      await savePilotOwner(itemId, { owner_element_id: ownerId, basis, by: 'owner' });
      message.success(ownerId ? 'Владелец назначен' : 'Решение сохранено: без владельца');
      await queryClient.invalidateQueries({ queryKey: ['wd-pilot-owners'] });
    } catch (err: any) {
      message.error(err.message || 'Не удалось сохранить решение');
    }
  }, [queryClient]);

  const handlePilotCancel = useCallback(async (itemId: string) => {
    try {
      await cancelPilotOwner(itemId);
      message.success('Решение отменено');
      await queryClient.invalidateQueries({ queryKey: ['wd-pilot-owners'] });
    } catch (err: any) {
      message.error(err.message || 'Не удалось отменить решение');
    }
  }, [queryClient]);

  const columns = [
    { title: 'Имя', dataIndex: 'name', key: 'name', render: (t: string) => <span style={{ fontWeight: 500 }}>{t}</span> },
    { title: 'Тип', dataIndex: 'type', key: 'type', render: (t: string) => <Tag color="blue">{t}</Tag> },
    {
      title: 'Природа',
      dataIndex: 'nature',
      key: 'nature',
      render: (t?: WDClaimKind) => <Tag color={kindColor(t)}>{kindLabel(t)}</Tag>,
    },
    {
      title: 'Состояние',
      dataIndex: 'lifecycle_status',
      key: 'lifecycle_status',
      render: (t?: string) => (
        <Tag color={t === 'accepted' ? 'green' : t === 'rejected' ? 'red' : t === 'superseded' ? 'default' : 'orange'}>
          {t === 'rejected' ? 'ВЫВЕДЕН' : t === 'superseded' ? 'ЗАМЕНЁН' : t === 'accepted' ? 'ПРИНЯТ' : 'ЧЕРНОВИК'}
        </Tag>
      ),
    },
    { title: 'Версия', dataIndex: 'version', key: 'version' },
    { title: 'Утвержд.', dataIndex: 'claims_count', key: 'claims_count' },
    { title: 'Автор. ogr.', dataIndex: 'author_constraints_count', key: 'author_constraints_count' },
    { title: 'Связи', dataIndex: 'links_count', key: 'links_count' },
    { title: 'Решения', dataIndex: 'decisions_count', key: 'decisions_count' },
    { title: 'Действия', key: 'action', render: (t: any, r: ElementSummary) => <LButton size="small" onClick={() => openDetail(r.id)}>Открыть</LButton> },
  ];

  const linkColumns = [
    { title: 'Целевой элемент', dataIndex: 'target_element_id', key: 'target_element_id' },
    { title: 'Отношение', dataIndex: 'relation', key: 'relation' },
  ];

  const decisionColumns = [
    { title: 'Действие', dataIndex: 'action', key: 'action' },
    { title: 'Автор', dataIndex: 'by', key: 'by' },
    { title: 'Версия', dataIndex: 'version', key: 'version' },
    { title: 'Примечание', dataIndex: 'note', key: 'note' },
  ];

  return (
    <div style={{ padding: 24 }}>
      <LSpace style={{ justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <span style={{ fontWeight: 600, fontSize: 20 }}><PlusOutlined /> World Development — расширенный мир</span>
        <LSpace size="middle"><LButton type="primary" icon={<PlusOutlined />} onClick={() => setExtractOpen(true)}>Извлечь из сцены</LButton></LSpace>
      </LSpace>
      <LSpace size="middle" style={{ marginBottom: 16 }}>
        <LInput value={searchQuery} onChange={(e) => setSearchQuery(e.target.value)} allowClear suffix={<SearchOutlined />} placeholder="Поиск по имени..." />
        <Checkbox checked={showInactive} onChange={(e) => setShowInactive(e.target.checked)}>
          Показать выведенные из оборота
        </Checkbox>
        {activeTotal !== undefined && (
          <span style={{ fontSize: 12, color: '#666' }}>
            В обороте: {activeTotal}
            {recordsTotal !== undefined && recordsTotal !== activeTotal
              ? ` · в архиве: ${recordsTotal - activeTotal}`
              : ''}
          </span>
        )}
      </LSpace>
      {isLoading ? <div style={{ padding: 24, textAlign: 'center' }}>Загрузка...</div> : elements.length === 0 ? (
        <div style={{ padding: 24, textAlign: 'center' }}>Элементов расширенного мира пока нет. Создайте первый или извлеките из сцены.</div>
      ) : <Table columns={columns} dataSource={elements} rowKey="id" size="middle" scroll={{ x: 'max-content' }} />}

      {/* Пилот авторской разметки владельцев характеристик */}
      {pilot && pilot.total > 0 && (
        <div style={{ marginTop: 24, borderTop: '1px solid var(--card-border)', paddingTop: 16 }}>
          <div style={{ fontWeight: 600, marginBottom: 4 }}>Пилот авторской разметки владельцев</div>
          <div style={{ fontSize: 12, color: '#666', marginBottom: 12 }}>
            Пунктов: {pilot.total} · с решением: {pilot.decided} · с владельцем: {pilot.with_owner}.
            Подсказки — только подсказки: решение принимает автор, и оно не меняет
            доказательство (якорь, границу и статус проверки).
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            {pilot.items.map((item: WDOwnerPilotItem) => (
              <PilotRow
                key={item.id}
                item={item}
                ownerOptions={pilot.owner_options}
                canEdit={canEdit}
                onSave={handlePilotSave}
                onCancel={handlePilotCancel}
              />
            ))}
          </div>
        </div>
      )}

      {/* Извлечение из сцены */}
      <LModal open={extractOpen} title="Извлечение из сцены книги" onCancel={() => setExtractOpen(false)} width={520}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div style={{ fontWeight: 600, marginBottom: 4 }}>Текст сцены</div>
          <textarea
            ref={extractTextRef}
            rows={4}
            style={{ width: '100%', padding: 8, border: '1px solid #d9d9d9', borderRadius: 4 }}
            placeholder="Введите текст сцены из книги..."
          />
        </div>
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 16 }}>
          <LButton onClick={() => setExtractOpen(false)}>Отмена</LButton>
          <LButton type="primary" onClick={handleExtract}>Извлечь</LButton>
        </div>
      </LModal>

      {/* Карточка элемента */}
      <LModal open={detailOpen} title={detailElement ? detailElement.name : 'Элемент'} onCancel={() => setDetailOpen(false)} width={700}>
        {detailElement ? (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <div>
              <span style={{ fontSize: 18, fontWeight: 600 }}>{detailElement.name}</span>
              <Space size="middle" style={{ marginTop: 8 }}>
                <Tag color="blue">{detailElement.type}</Tag>
                <Tag color={kindColor(detailElement.nature)}>{kindLabel(detailElement.nature)}</Tag>
                <Tag color={detailElement.lifecycle_status === 'rejected' ? 'red' : detailElement.lifecycle_status === 'superseded' ? 'default' : 'orange'}>
                  {detailElement.lifecycle_status === 'rejected'
                    ? 'ВЫВЕДЕН ИЗ ОБОРОТА'
                    : detailElement.lifecycle_status === 'superseded'
                      ? 'ЗАМЕНЁН БОЛЕЕ НОВОЙ ВЕРСИЕЙ'
                      : detailElement.lifecycle_status === 'accepted'
                        ? 'ПРИНЯТ'
                        : 'ЧЕРНОВИК'}
                </Tag>
                <Tag>v{detailElement.version}</Tag>
              </Space>
              <div style={{ marginTop: 8, color: '#666', fontSize: 12 }}>{detailElement.source_scene?.chapter} / {detailElement.source_scene?.paragraph}</div>
            </div>

            {detailElement.author_constraints?.length > 0 && (
              <div style={{ borderTop: '1px solid var(--card-border)', paddingTop: 12 }}>
                <div style={{ fontWeight: 600, marginBottom: 8 }}>Авторские намерения</div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                  {detailElement.author_constraints.map((ref: string, i: number) => {
                    const intent = detailElement.author_intents?.find(
                      (it: WDAuthorIntent) => `author_intent:${it.id}` === ref,
                    );
                    return (
                      <div key={i} style={{ padding: 6, border: '1px solid #d9d9d9', borderRadius: 4, background: '#fff7e6' }}>
                        <div style={{ fontSize: 13, marginBottom: 2 }}>{intent ? intent.text : ref}</div>
                        {intent?.author_constraints?.length > 0 && (
                          <div style={{ fontSize: 12, color: '#666', marginBottom: 4 }}>
                            {intent.author_constraints.map((c: string, j: number) => (
                              <div key={j}>• {c}</div>
                            ))}
                          </div>
                        )}
                        <Tag color="gold" style={{ fontSize: 11 }}>АВТОРСКОЕ НАМЕРЕНИЕ</Tag>
                      </div>
                    );
                  })}
                </div>
                <LButton size="small" style={{ marginTop: 8 }} onClick={() => setAuthorConstraintOpen(true)}><PlusOutlined /> Привязать намерение</LButton>
              </div>
            )}
            {!detailElement.author_constraints?.length && (
              <div style={{ borderTop: '1px solid var(--card-border)', paddingTop: 12 }}>
                <div style={{ fontWeight: 600, marginBottom: 8 }}>Авторские намерения</div>
                <div style={{ color: '#999', fontSize: 12 }}>Нет привязанных авторских намерений</div>
                <LButton size="small" style={{ marginTop: 8 }} onClick={() => setAuthorConstraintOpen(true)}><PlusOutlined /> Привязать намерение</LButton>
              </div>
            )}

            <div style={{ borderTop: '1px solid var(--card-border)', paddingTop: 12 }}>
              <div style={{ fontWeight: 600, marginBottom: 4 }}>Утверждения и доказательства</div>
              <div style={{ fontSize: 11, color: '#666', marginBottom: 8 }}>
                Утверждения разделены по уровням знания: текст книги, характеристика или связь,
                вывод и творческое развитие. Наличие слова в книге не означает, что это
                самостоятельный объект мира.
              </div>
              {detailElement.claims?.length === 0 ? <div style={{ color: '#999', fontSize: 12 }}>Нет утверждений</div> : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                  {CLAIM_GROUPS.map((group) => {
                    const items = (detailElement.claims as ClaimRow[]).filter(
                      (c) => groupOfClaim(c) === group.id,
                    );
                    if (items.length === 0) return null;
                    // Один и тот же абзац книги в группе показывается один раз:
                    // иначе карточка «Фигура» повторяла бы его пять раз.
                    const shownParagraphs = new Set<string>();
                    return (
                      <div
                        key={group.id}
                        style={{ border: '1px solid var(--card-border)', borderRadius: 4, padding: 8, background: '#fff' }}
                      >
                        <div style={{ fontWeight: 600, fontSize: 12, marginBottom: 2 }}>
                          {group.title} ({items.length})
                        </div>
                        <div style={{ fontSize: 11, color: '#666', marginBottom: 8 }}>{group.note}</div>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                          {items.map((c: ClaimRow) => {
                            const paragraphKey = `${c.source_ref}::${c.text}`;
                            const repeated = shownParagraphs.has(paragraphKey);
                            shownParagraphs.add(paragraphKey);
                            return (
                            <div
                              key={claimKey(c, detailElement.id)}
                              style={{ padding: 8, border: '1px solid #d9d9d9', borderRadius: 4, background: '#fafafa' }}
                            >
                              <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap', marginBottom: 6 }}>
                                <Tag color={provenanceColor(c.provenance)}>{provenanceLabel(c.provenance)}</Tag>
                                <Tag color={kindColor(c.kind)}>{kindLabel(c.kind)}</Tag>
                                <Tag color={verificationColor(c.verification_status)}>{verificationLabel(c.verification_status)}</Tag>
                                {c.source_ref && <span style={{ fontSize: 11, color: '#666' }}>источник: {c.source_ref}</span>}
                              </div>

                              {c.provenance === 'SOURCE' ? (
                                repeated ? (
                                  <div style={{ fontSize: 11, color: '#666', marginBottom: 8 }}>
                                    Исходный контекст — тот же абзац книги, что показан выше
                                  </div>
                                ) : (
                                  <>
                                    <div style={{ fontSize: 11, color: '#666', marginBottom: 2 }}>Исходный контекст — буквальный абзац книги</div>
                                    <div style={{ fontSize: 13, marginBottom: 8, padding: 6, background: '#fff', border: '1px solid #f0f0f0', borderRadius: 4 }}>
                                      {c.text}
                                    </div>
                                  </>
                                )
                              ) : (
                                <>
                                  <div style={{ fontSize: 11, color: '#666', marginBottom: 2 }}>
                                    {c.provenance === 'INFERRED' ? 'Вывод системы — не цитата книги' : 'Утверждение'}
                                  </div>
                                  <div style={{ fontSize: 13, marginBottom: 8 }}>{c.text}</div>
                                </>
                              )}

                              {c.evidence_span && (
                                <>
                                  <div style={{ fontSize: 11, color: '#666', marginBottom: 2 }}>Опорный фрагмент</div>
                                  <div style={{ fontSize: 13, marginBottom: 8 }}>
                                <span style={{ background: '#fff1b8', padding: '1px 4px', borderRadius: 2, fontWeight: 600 }}>{c.evidence_span}</span>
                              </div>
                                </>
                              )}

                              <div style={{ fontSize: 11, color: '#666', marginBottom: 2 }}>Подтверждаемый элемент</div>
                              <div style={{ fontSize: 13, marginBottom: 8 }}>{detailElement.name} ({detailElement.type})</div>

                              {c.evidence_scope && (
                                <>
                                  <div style={{ fontSize: 11, color: '#666', marginBottom: 2 }}>Граница подтверждения</div>
                                  <div style={{ fontSize: 12, color: '#555', marginBottom: 6 }}>{c.evidence_scope}</div>
                                </>
                              )}
                              {c.evidence_basis && (
                                <>
                                  <div style={{ fontSize: 11, color: '#666', marginBottom: 2 }}>Основание вывода</div>
                                  <div style={{ fontSize: 12, color: '#555', marginBottom: 6 }}>{c.evidence_basis}</div>
                                </>
                              )}
                              {c.notes && (
                                <div style={{ fontSize: 12, color: '#666' }}>{c.notes}</div>
                              )}
                              {c.provenance !== 'SOURCE' && (
                                <div style={{ fontSize: 11, color: '#999' }}>уверенность вывода: {(c.confidence * 100).toFixed(0)}%</div>
                              )}
                              {c.kind === 'ATTRIBUTE' && (
                                <div style={{ marginTop: 6, padding: 6, background: '#f0f8ff', border: '1px solid #d6e9ff', borderRadius: 4 }}>
                                  <div style={{ fontSize: 11, color: '#666', marginBottom: 2 }}>Владелец признака — решение автора</div>
                                  {c.owner_element_id ? (
                                    <div style={{ fontSize: 12, marginBottom: 4 }}>
                                      назначен: <b>{c.owner_element_id}</b>
                                      {c.owner_basis ? ` — ${c.owner_basis}` : ''}
                                      {c.owner_decided_at ? ` (${c.owner_decided_at.slice(0, 10)})` : ''}
                                    </div>
                                  ) : (
                                    <div style={{ fontSize: 12, marginBottom: 4, color: '#856404' }}>
                                      не назначен — принадлежность не установлена
                                    </div>
                                  )}
                                  <div style={{ fontSize: 11, color: '#666', marginBottom: 4 }}>
                                    Назначение владельца не меняет доказательство: якорь, граница и статус остаются прежними.
                                  </div>
                                  <Space size="small" wrap>
                                    <Select
                                      style={{ minWidth: 220 }}
                                      placeholder="Выбрать владельца"
                                      value={c.owner_element_id ?? undefined}
                                      options={(elements as ElementSummary[]).map((el) => ({
                                        value: el.id,
                                        label: `${el.name} (${el.type})`,
                                      }))}
                                      onChange={(value) =>
                                        handleAssignOwner(
                                          detailElement.id,
                                          c.id,
                                          value,
                                          ownerDraft[claimKey(c, detailElement.id)] ?? c.owner_basis ?? '',
                                        )
                                      }
                                    />
                                    <LInput
                                      placeholder="основание решения"
                                      value={ownerDraft[claimKey(c, detailElement.id)] ?? c.owner_basis ?? ''}
                                      onChange={(e) =>
                                        setOwnerDraft((prev) => ({
                                          ...prev,
                                          [claimKey(c, detailElement.id)]: e.target.value,
                                        }))
                                      }
                                      onPressEnter={() =>
                                        handleAssignOwner(
                                          detailElement.id,
                                          c.id,
                                          c.owner_element_id ?? null,
                                          ownerDraft[claimKey(c, detailElement.id)] ?? c.owner_basis ?? '',
                                        )
                                      }
                                      style={{ minWidth: 240 }}
                                    />
                                    {c.owner_element_id && (
                                      <LButton size="small" onClick={() => handleClearOwner(detailElement.id, c.id)}>
                                        Отменить
                                      </LButton>
                                    )}
                                  </Space>
                                </div>
                              )}
                              <div style={{ fontSize: 10, color: '#aaa', marginTop: 4 }}>
                                адрес: {c.claim_ref ?? claimKey(c, detailElement.id)}
                              </div>
                            </div>
                            );
                          })}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
              <LButton size="small" style={{ marginTop: 8 }} onClick={() => setClaimOpen(true)}><PlusOutlined /> Добавить утверждение</LButton>
            </div>

            <div style={{ borderTop: '1px solid var(--card-border)', paddingTop: 12 }}>
              <div style={{ fontWeight: 600, marginBottom: 8 }}>Связи</div>
              {detailElement.links?.length === 0 ? <div style={{ color: '#999', fontSize: 12 }}>Нет связей</div> : (
                <Table columns={linkColumns} dataSource={detailElement.links} size="small" />
              )}
              <LButton size="small" style={{ marginTop: 8 }} onClick={() => setLinkOpen(true)}><PlusOutlined /> Добавить связь</LButton>
            </div>

            <div style={{ borderTop: '1px solid var(--card-border)', paddingTop: 12 }}>
              <div style={{ fontWeight: 600, marginBottom: 8 }}>Авторские решения</div>
              {detailElement.decisions?.length === 0 ? <div style={{ color: '#999', fontSize: 12 }}>Нет решений</div> : (
                <Table columns={decisionColumns} dataSource={detailElement.decisions} size="small" />
              )}
              <Space size="middle" style={{ marginTop: 8 }}>
                <LButton size="small" type="primary" onClick={() => { setDecisionAction('accept'); setDecisionOpen(true); }}><CheckOutlined /> Принять</LButton>
                <LButton size="small" onClick={() => { setDecisionAction('reject'); setDecisionOpen(true); }}><CloseOutlined /> Отклонить</LButton>
                <LButton size="small" onClick={() => { setDecisionAction('modify'); setDecisionOpen(true); }}><EditOutlined /> Изменить</LButton>
              </Space>
              <Space size="middle" style={{ marginTop: 8 }}>
                <LButton size="small" onClick={handleResearch}>Исследовать контекст</LButton>
                <LButton size="small" onClick={handleConsistency}>Проверить согласованность</LButton>
              </Space>
            </div>

            {researchResult && (
              <div style={{ borderTop: '1px solid var(--card-border)', paddingTop: 12 }}>
                <div style={{ fontWeight: 600, marginBottom: 8 }}>Контекст элемента</div>
                <div style={{ fontSize: 12, color: researchResult.context_found ? '#555' : '#856404', marginBottom: 8 }}>
                  {researchResult.context_note}
                </div>
                {researchResult.book_claims?.length > 0 ? (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                    {researchResult.book_claims.map((bc: any, i: number) => (
                      <div key={i} style={{ padding: 6, border: '1px solid #d9d9d9', borderRadius: 4, background: '#fff' }}>
                        <div style={{ fontSize: 13 }}>{bc.text}</div>
                        {bc.source_ref && <div style={{ fontSize: 11, color: '#666' }}>{bc.source_ref}</div>}
                      </div>
                    ))}
                  </div>
                ) : (
                  <div style={{ fontSize: 12, color: '#999' }}>Подтверждающих книжных фрагментов нет</div>
                )}
              </div>
            )}

            {consistencyReport && (
              <div style={{ borderTop: '1px solid var(--card-border)', paddingTop: 12 }}>
                <div style={{ fontWeight: 600, marginBottom: 8 }}>Проверка на противоречия</div>
                <div style={{ fontSize: 12, color: '#666', marginBottom: 8 }}>
                  Отсутствие противоречий не означает, что содержание подтверждено.
                </div>
                {consistencyReport.checks?.map((ch: any, i: number) => (
                  <div key={i} style={{ padding: 6, border: '1px solid #d9d9d9', borderRadius: 4, background: '#fff', marginBottom: 4 }}>
                    <div style={{ fontSize: 13, fontWeight: 600 }}>
                      {ch.checker} — {ch.passed ? 'противоречий не найдено' : 'найдены нарушения'}
                    </div>
                    <div style={{ fontSize: 12, color: '#666' }}>{ch.details}</div>
                    {ch.violations?.length > 0 && (
                      <div style={{ fontSize: 12, color: '#a8071a', marginTop: 4 }}>
                        {ch.violations.map((v: string, j: number) => (<div key={j}>• {v}</div>))}
                      </div>
                    )}
                  </div>
                ))}
                {consistencyReport.recommendations?.length > 0 && (
                  <div style={{ fontSize: 12, color: '#555', marginTop: 6 }}>
                    {consistencyReport.recommendations.map((r: string, i: number) => (<div key={i}>• {r}</div>))}
                  </div>
                )}
              </div>
            )}

            <div style={{ borderTop: '1px solid var(--card-border)', paddingTop: 12 }}>
              <div style={{ fontWeight: 600, marginBottom: 8 }}><MessageOutlined /> История решений</div>
              <LButton size="small" style={{ marginTop: 8 }} onClick={handleOpenHistory}>Открыть историю</LButton>
            </div>
          </div>
        ) : <div style={{ padding: 24, textAlign: 'center' }}>Загрузка...</div>}
        <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 16 }}>
          <LButton onClick={() => setDetailOpen(false)}>Закрыть</LButton>
        </div>
      </LModal>

      {/* История решений */}
      <LModal open={historyOpen} title="История решений" onCancel={() => setHistoryOpen(false)} width={700}>
        {historyData ? (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div style={{ fontSize: 12, color: '#666' }}>
              Текущая версия: v{historyData.current_version} · статус: {historyData.current_status}
            </div>
            <div>
              <div style={{ fontWeight: 600, marginBottom: 6 }}>Решения</div>
              {historyData.decisions?.length === 0 ? (
                <div style={{ fontSize: 12, color: '#999' }}>Авторских решений по элементу ещё не было</div>
              ) : (
                <Table columns={decisionColumns} dataSource={historyData.decisions} size="small" />
              )}
            </div>
            <div>
              <div style={{ fontWeight: 600, marginBottom: 6 }}>Утверждения</div>
              {historyData.claims?.map((c: ClaimRow) => (
                <div key={claimKey(c, historyData.element_id)} style={{ padding: 6, border: '1px solid #d9d9d9', borderRadius: 4, background: '#fafafa', marginBottom: 4 }}>
                  <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
                    <Tag color={provenanceColor(c.provenance)}>{provenanceLabel(c.provenance)}</Tag>
                    <Tag color={kindColor(c.kind)}>{kindLabel(c.kind)}</Tag>
                    <Tag color={verificationColor(c.verification_status)}>{verificationLabel(c.verification_status)}</Tag>
                    {c.source_ref && <span style={{ fontSize: 11, color: '#666' }}>{c.source_ref}</span>}
                  </div>
                  <div style={{ fontSize: 12, marginTop: 4 }}>{c.text}</div>
                  {c.evidence_span && (
                    <div style={{ fontSize: 12, marginTop: 4 }}>
                      Опорный фрагмент:{' '}
                      <span style={{ background: '#fff1b8', padding: '1px 4px', borderRadius: 2 }}>{c.evidence_span}</span>
                    </div>
                  )}
                  {c.evidence_scope && <div style={{ fontSize: 11, color: '#666', marginTop: 4 }}>{c.evidence_scope}</div>}
                  {c.evidence_basis && <div style={{ fontSize: 11, color: '#666', marginTop: 4 }}>Основание вывода: {c.evidence_basis}</div>}
                  <div style={{ fontSize: 10, color: '#aaa', marginTop: 4 }}>
                    адрес: {c.claim_ref ?? claimKey(c, historyData.element_id)}
                  </div>
                </div>
              ))}
            </div>
          </div>
        ) : <div style={{ padding: 24, textAlign: 'center' }}>Загрузка...</div>}
        <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 16 }}>
          <LButton onClick={() => setHistoryOpen(false)}>Закрыть</LButton>
        </div>
      </LModal>

      {/* Добавление утверждения */}
      <LModal open={claimOpen} title="Добавить утверждение" onCancel={() => setClaimOpen(false)} width={520}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          {detailElement && (
            <div style={{ padding: 8, background: '#f5f5f5', borderRadius: 4, fontSize: 12, color: '#666' }}>
              <div style={{ fontWeight: 600, marginBottom: 2, color: '#333' }}>Исходный материал элемента:</div>
              <div>{detailElement.source_scene?.text || '—'}</div>
              {detailElement.author_constraints?.length > 0 && (
                <>
                  <div style={{ fontWeight: 600, marginTop: 8, marginBottom: 2, color: '#333' }}>Авторские намерения:</div>
                  {detailElement.author_intents?.length > 0 ? (
                    <div style={{ fontSize: 12, color: '#856404', background: '#fff7e6', padding: 6, borderRadius: 4 }}>
                      {detailElement.author_intents.map((it: WDAuthorIntent) => (
                        <div key={it.id} style={{ marginBottom: 4 }}>
                          <div style={{ fontWeight: 600 }}>{it.text}</div>
                          {it.author_constraints?.map((c: string, j: number) => (<div key={j}>• {c}</div>))}
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div style={{ fontSize: 12, color: '#999' }}>К элементу не привязано ни одного авторского намерения</div>
                  )}
                </>
              )}
            </div>
          )}
          <div style={{ fontWeight: 600, marginBottom: 4 }}>Текст утверждения</div>
          <textarea
            ref={claimTextRef}
            rows={3}
            style={{ width: '100%', padding: 8, border: '1px solid #d9d9d9', borderRadius: 4 }}
          />
          <div style={{ fontWeight: 600, marginBottom: 4 }}>Происхождение</div>
          <Select value={claimProv} onChange={(v) => setClaimProv(v)} style={{ width: '100%' }}>
            <Select.Option value="SOURCE">ИСТОЧНИК (книга)</Select.Option>
            <Select.Option value="AUTHOR_INTENT">АВТОРСКОЕ ИЗЫСКАНИЕ</Select.Option>
            <Select.Option value="INFERRED">ВЫВОД</Select.Option>
            <Select.Option value="HYPOTHESIS">ГИПОТЕЗА</Select.Option>
            <Select.Option value="DEVELOPED">РАЗРАБОТАНО</Select.Option>
          </Select>
          <div style={{ fontWeight: 600, marginBottom: 4, marginTop: 8 }}>Природа утверждения</div>
          <Select value={claimKind} onChange={(v) => setClaimKind(v)} style={{ width: '100%' }}>
            <Select.Option value="ENTITY">ОБЪЕКТ — самостоятельный объект мира</Select.Option>
            <Select.Option value="ATTRIBUTE">ХАРАКТЕРИСТИКА — признак объекта</Select.Option>
            <Select.Option value="RELATION">СВЯЗЬ — между объектами</Select.Option>
          </Select>
          {claimKind === 'ATTRIBUTE' && (
            <Alert
              message="Это характеристика, а не объект мира"
              description="Слово в книге подтверждает употребление признака, но не то, что он принадлежит конкретному объекту. Такое утверждение не создаёт самостоятельный элемент мира."
              type="info"
              showIcon
              icon={<ExclamationCircleOutlined />}
              style={{ marginTop: 8 }}
            />
          )}
          {claimProv === 'INFERRED' && (
            <>
              <div style={{ fontWeight: 600, marginBottom: 4, marginTop: 8 }}>Основание вывода</div>
              <div style={{ fontSize: 11, color: '#666', marginBottom: 4 }}>
                Одна ссылка на сцену основанием не является. Укажите, из чего именно следует утверждение.
                Без основания вывод сохранится как неподтверждённый.
              </div>
              <textarea
                ref={claimBasisRef}
                rows={2}
                style={{ width: '100%', padding: 8, border: '1px solid #d9d9d9', borderRadius: 4 }}
                placeholder="Например: оба термина упомянуты в одном абзаце p_0009, поэтому связь следует из совместного контекста."
              />
            </>
          )}
          {claimProv === 'DEVELOPED' && (
            <Alert
              message="Внимание"
              description="Это утверждение будет создано творчески (DEVELOPED) и НЕ является подтверждённым фактом книги. Оно требует авторского рассмотрения."
              type="warning"
              showIcon
              icon={<ExclamationCircleOutlined />}
              style={{ marginTop: 8 }}
            />
          )}
          {claimProv === 'HYPOTHESIS' && (
            <Alert
              message="Внимание"
              description="Это утверждение является гипотезой и требует проверки."
              type="warning"
              showIcon
              icon={<ExclamationCircleOutlined />}
              style={{ marginTop: 8 }}
            />
          )}
          {claimWarnings.length > 0 && (
            <Alert
              message="Конфликт с исходным материалом"
              description={claimWarnings.join('; ')}
              type="error"
              showIcon
              icon={<ExclamationCircleOutlined />}
              style={{ marginTop: 8 }}
            />
          )}
        </div>
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 16 }}>
          <LButton onClick={() => setClaimOpen(false)}>Отмена</LButton>
          <LButton type="primary" onClick={handleAddClaim}>Добавить</LButton>
        </div>
      </LModal>

      {/* Привязка авторского намерения */}
      <LModal open={authorConstraintOpen} title="Привязать авторское намерение" onCancel={() => setAuthorConstraintOpen(false)} width={520}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          {detailElement && (
            <div style={{ padding: 8, background: '#f5f5f5', borderRadius: 4, fontSize: 12, color: '#666' }}>
              <div style={{ fontWeight: 600, marginBottom: 2, color: '#333' }}>Исходный материал элемента:</div>
              <div>{detailElement.source_scene?.text || '—'}</div>
            </div>
          )}
          <div style={{ fontWeight: 600, marginBottom: 4 }}>ID авторского намерения</div>
          <div style={{ fontSize: 12, color: '#666', marginBottom: 4 }}>
            Например: ai_peshera_uedinenie_001
          </div>
          <input
            ref={authorConstraintTextRef}
            list="wd-author-intent-ids"
            style={{ width: '100%', padding: 8, border: '1px solid #d9d9d9', borderRadius: 4 }}
          />
          <datalist id="wd-author-intent-ids">
            {authorIntents.map((it) => (
              <option key={it.id} value={it.id}>{it.text}</option>
            ))}
          </datalist>
          {authorIntents.length > 0 && (
            <div style={{ fontSize: 12, color: '#666' }}>
              Доступные намерения:
              {authorIntents.map((it) => (
                <div key={it.id}>• {it.id} — {it.text}</div>
              ))}
            </div>
          )}
          <Alert
            message="Что это значит"
            description="Авторское намерение — это указание автора о том, как следует понимать элемент. Текст намерения хранится только в AUTHOR_INTENT.json, здесь сохраняется лишь ссылка на него. Намерение не является цитатой из книги, но является обязательной основой для проверки всех новых утверждений."
            type="info"
            showIcon
            style={{ marginTop: 8 }}
          />
        </div>
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 16 }}>
          <LButton onClick={() => setAuthorConstraintOpen(false)}>Отмена</LButton>
          <LButton type="primary" onClick={handleAddAuthorConstraint}>Привязать</LButton>
        </div>
      </LModal>

      {/* Добавление связи */}
      <LModal open={linkOpen} title="Добавить связь" onCancel={() => setLinkOpen(false)} width={520}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div style={{ fontWeight: 600, marginBottom: 4 }}>Целевой элемент (ID)</div>
          <input
            ref={linkTargetRef}
            style={{ width: '100%', padding: 8, border: '1px solid #d9d9d9', borderRadius: 4 }}
          />
          <div style={{ fontWeight: 600, marginBottom: 4 }}>Отношение</div>
          <input
            ref={linkRelationRef}
            style={{ width: '100%', padding: 8, border: '1px solid #d9d9d9', borderRadius: 4 }}
            placeholder="Напр. содержит, связан с"
          />
        </div>
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 16 }}>
          <LButton onClick={() => setLinkOpen(false)}>Отмена</LButton>
          <LButton type="primary" onClick={handleAddLink}>Добавить</LButton>
        </div>
      </LModal>

      {/* Решение автора */}
      <LModal open={decisionOpen} title="Авторское решение" onCancel={() => setDecisionOpen(false)} width={520}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div style={{ fontWeight: 600, marginBottom: 4 }}>Действие: {decisionAction === 'accept' ? 'Принять' : decisionAction === 'reject' ? 'Отклонить' : 'Изменить'}</div>
          <div style={{ fontWeight: 600, marginBottom: 4 }}>Примечание</div>
          <textarea
            ref={decisionNoteRef}
            rows={3}
            style={{ width: '100%', padding: 8, border: '1px solid #d9d9d9', borderRadius: 4 }}
          />
        </div>
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 16 }}>
          <LButton onClick={() => setDecisionOpen(false)}>Отмена</LButton>
          <LButton type="primary" onClick={handleDecision}>Применить</LButton>
        </div>
      </LModal>
    </div>
  );
}

export default function WorldDevelopmentPageContent() {
  return <ProtectedRoute><WorldDevelopmentPage /></ProtectedRoute>;
}
