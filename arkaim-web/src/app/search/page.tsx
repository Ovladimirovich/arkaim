'use client';

import { useState } from 'react';
import { SearchOutlined, DatabaseOutlined, BookOutlined, FileTextOutlined, TeamOutlined, BulbOutlined, GlobalOutlined, LikeOutlined } from '@ant-design/icons';
import { useQuery } from '@tanstack/react-query';
import { api } from '@/shared/lib/api';
import { ProtectedRoute } from '@/shared/lib/guards';
import { LCard } from '@/shared/ui/light/LCard';
import { LTabs } from '@/shared/ui/light/LTabs';
import { LTable } from '@/shared/ui/light/LTable';
import { LTag } from '@/shared/ui/light/LTag';
import { LSpace } from '@/shared/ui/light/LSpace';
import { LEmpty } from '@/shared/ui/light/LEmpty';
import { LSpin } from '@/shared/ui/light/LSpin';
import { LInput } from '@/shared/ui/light/LInput';
import { LButton } from '@/shared/ui/light/LButton';
import { StateView } from '@/shared/ui/StateView';
import { confColor, factProvenanceColor, factProvenanceLabel, isFactProvenanceWarning } from '@/shared/ui/provenance';
import { CorrectionsReasoningsSection } from '@/shared/ui/CorrectionsReasoningsSection';

// Формы ответов подтверждены живым backend (probe 2026-11-05):
// - GET /book/knowledge/search → {ok, data: KnowledgeItem[], total}
// - GET /book/os/facts/search  → FactResult[]  (голый массив, НЕ {facts})
// - GET /book/os/entities      → EntityResult[] (голый массив, НЕ {entities})

type KnowledgeItem = {
  source: 'expansion' | 'genome';
  topic?: string;        // expansion: тема
  score?: number;
  data?: {
    source?: string;     // путь к файлу знаний, напр. core\KNOWLEDGE\THEMES_DEEP.json.themes[1]
    confidence?: number;
    validation_score?: number;
    hidden_meaning?: string;
    content?: string;
    metadata?: { layers?: { literal?: string }; [k: string]: unknown };
    [k: string]: unknown;
  };
  type?: string;         // genome: theme|character|symbol|conflict
  name?: string;         // genome
  description?: string;  // genome
};

type FactResult = {
  id: string;
  statement: string;
  entity_id: string;
  doc_id: string;
  provenance: string;    // source|derived|interpretation|external|hypothesis
  confidence: number;
};

type EntityResult = {
  id: string;
  name: string;
  type?: string;
  aliases?: string[];
  description?: string;
  first_seen?: string | null;
};

const GENOME_TYPE_LABELS: Record<string, string> = {
  theme: 'Тема',
  character: 'Персонаж',
  symbol: 'Символ',
  conflict: 'Конфликт',
  expansion: 'Расширение',
};

function knowledgeTitle(item: KnowledgeItem): string {
  return (item.source === 'genome' ? item.name : item.topic) || '';
}

function knowledgeSnippet(item: KnowledgeItem): string {
  if (item.source === 'genome') return item.description || '';
  const d = item.data;
  if (!d) return '';
  return d.hidden_meaning || d.metadata?.layers?.literal || d.content || '';
}

/** Происхождение знания: файл KNOWLEDGE (для расширений) или «Геном книги». */
function knowledgeOrigin(item: KnowledgeItem): string {
  if (item.source === 'genome') return 'Геном книги';
  return String(item.data?.source || '—');
}

type Interpretation = {
  id: string;
  reader_name: string;
  text: string;
  themes: string[];
  characters: string[];
  likes: number;
  created_at: string;
};

type Artifact = {
  id: string;
  reader_name: string;
  title: string;
  description: string;
  category: string;
  related_themes: string[];
  location: string;
  likes: number;
  created_at: string;
};

// Честная индикация ошибок: единое описание для StateView (как на других экранах).
function errorDescription(error: unknown): string {
  return error instanceof Error
    ? `Сервер ответил ошибкой: ${error.message}.`
    : 'Проверьте связь с сервером и повторите попытку.';
}

function SearchBar({ value, onChange, onSearch, placeholder, loading }: {
  value: string; onChange: (v: string) => void; onSearch: () => void;
  placeholder: string; loading?: boolean;
}) {
  return (
    <div style={{ display: 'flex', gap: 8, marginBottom: 16 }}>
      <div style={{ flex: 1 }}>
        <LInput
          value={value}
          onChange={e => onChange(e.target.value)}
          placeholder={placeholder}
          onPressEnter={onSearch}
          prefix={<SearchOutlined />}
          size="large"
        />
      </div>
      <LButton onClick={onSearch} loading={loading}><SearchOutlined /> Найти</LButton>
    </div>
  );
}

function GlobalSearchPanel() {
  const [query, setQuery] = useState('');
  const [searchQuery, setSearchQuery] = useState('');

  const {
    data: knowledgeData,
    isLoading: knowledgeLoading,
    isError: knowledgeIsError,
    error: knowledgeError,
    refetch: refetchKnowledge,
  } = useQuery({
    queryKey: ['search-knowledge', searchQuery],
    queryFn: () => api.get<{ ok: boolean; data: KnowledgeItem[]; total: number }>(
      `/book/knowledge/search?q=${encodeURIComponent(searchQuery)}&limit=5`,
    ),
    enabled: searchQuery.length >= 2,
  });

  const {
    data: communityData,
    isLoading: communityLoading,
    isError: communityIsError,
    error: communityError,
    refetch: refetchCommunity,
  } = useQuery({
    queryKey: ['search-community', searchQuery],
    queryFn: () => api.get<{ interpretations: Interpretation[]; artifacts: Artifact[]; total: number }>(`/book/community/search?q=${encodeURIComponent(searchQuery)}&limit=5`),
    enabled: searchQuery.length >= 2,
  });

  const isLoading = knowledgeLoading || communityLoading;
  const knowledgeResults = knowledgeData?.data || [];
  const interpretations = communityData?.interpretations || [];
  const artifacts = communityData?.artifacts || [];
  const totalResults = knowledgeResults.length + interpretations.length + artifacts.length;
  // Честная индикация: при сбое (хотя бы одного из двух запросов) — ошибка с повтором, а не «Ничего не найдено».
  const isError = knowledgeIsError || communityIsError;
  const firstError = knowledgeError || communityError;

  const handleSearch = () => {
    if (query.trim().length >= 2) setSearchQuery(query.trim());
  };

  if (isError) {
    return (
      <StateView
        state="error"
        title="Не удалось выполнить поиск"
        description={errorDescription(firstError)}
        onRetry={() => {
          void refetchKnowledge();
          void refetchCommunity();
        }}
      />
    );
  }

  return (
    <div>
      <SearchBar value={query} onChange={setQuery} onSearch={handleSearch} placeholder="Поиск по всему — знания, факты, интерпретации, артефакты..." loading={isLoading} />

      {searchQuery && !isLoading && (
        <LTag color="blue" style={{ marginBottom: 16 }}>Найдено: {totalResults} результатов</LTag>
      )}

      {isLoading ? (
        <div style={{ textAlign: 'center', padding: 48 }}><LSpin /></div>
      ) : totalResults > 0 ? (
        <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap' }}>
          {knowledgeResults.length > 0 && (
            <div style={{ flex: '1 1 400px' }}>
              <LCard title={<><BookOutlined /> Знания ({knowledgeResults.length})</>} size="small">
                {knowledgeResults.map((item: KnowledgeItem, i: number) => (
                  <div key={`${item.source}-${knowledgeTitle(item)}-${i}`} style={{ padding: '8px 0', borderBottom: '1px solid #f5f5f5' }}>
                    <LSpace size={8} wrap>
                      <LTag color={item.source === 'genome' ? 'purple' : 'blue'}>
                        {item.source === 'genome' ? 'Геном книги' : 'Расширение знаний'}
                      </LTag>
                      <strong style={{ fontSize: 13 }}>{knowledgeTitle(item)}</strong>
                      {item.data?.confidence != null && (
                        <span style={{ fontSize: 12, color: confColor(item.data.confidence), fontWeight: 600 }}>
                          {Math.round(item.data.confidence * 100)}%
                        </span>
                      )}
                    </LSpace>
                    {knowledgeSnippet(item) && (
                      <div style={{ fontSize: 12, color: '#555', marginTop: 2 }}>
                        {knowledgeSnippet(item).substring(0, 100)}...
                      </div>
                    )}
                    <div style={{ fontSize: 11, color: '#999', marginTop: 2 }}>
                      Происхождение: {knowledgeOrigin(item)}
                      {item.data?.validation_score != null && ` · валидация ${Math.round(item.data.validation_score * 100)}%`}
                    </div>
                  </div>
                ))}
              </LCard>
            </div>
          )}

          {interpretations.length > 0 && (
            <div style={{ flex: '1 1 400px' }}>
              <LCard title={<><BulbOutlined /> Интерпретации ({interpretations.length})</>} size="small">
                {interpretations.map((item: Interpretation) => (
                  <div key={item.id} style={{ padding: '8px 0', borderBottom: '1px solid #f5f5f5' }}>
                    <LSpace size={8}>
                      <span style={{ fontWeight: 600, fontSize: 13 }}>{item.reader_name}</span>
                      <LikeOutlined style={{ fontSize: 12 }} /> <span style={{ fontSize: 12 }}>{item.likes}</span>
                    </LSpace>
                    <div style={{ fontSize: 12, color: '#555', marginTop: 2 }}>{item.text.substring(0, 100)}...</div>
                    <LSpace wrap size={4} style={{ marginTop: 4 }}>
                      {item.themes.slice(0, 3).map((t, i) => <LTag key={i} style={{ fontSize: 10 }}>{t}</LTag>)}
                    </LSpace>
                  </div>
                ))}
              </LCard>
            </div>
          )}

          {artifacts.length > 0 && (
            <div style={{ flex: '1 1 400px' }}>
              <LCard title={<><DatabaseOutlined /> Артефакты ({artifacts.length})</>} size="small">
                {artifacts.map((item: Artifact) => (
                  <div key={item.id} style={{ padding: '8px 0', borderBottom: '1px solid #f5f5f5' }}>
                    <LSpace size={8}>
                      <LTag color={item.category === 'archaeology' ? 'brown' : 'blue'}>{item.category}</LTag>
                      <span style={{ fontWeight: 600, fontSize: 13 }}>{item.title}</span>
                      <LikeOutlined style={{ fontSize: 12 }} /> <span style={{ fontSize: 12 }}>{item.likes}</span>
                    </LSpace>
                    <div style={{ fontSize: 12, color: '#555', marginTop: 2 }}>{item.description.substring(0, 100)}...</div>
                    {item.location && <span style={{ fontSize: 11, color: '#999' }}> · {item.location}</span>}
                  </div>
                ))}
              </LCard>
            </div>
          )}
        </div>
      ) : searchQuery ? (
        <LEmpty description="Ничего не найдено" />
      ) : null}
    </div>
  );
}

function KnowledgeSearchPanel() {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<KnowledgeItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [searched, setSearched] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const handleSearch = async () => {
    if (!query.trim()) return;
    setLoading(true);
    setSearched(true);
    setError(null);
    try {
      const data = await api.get<{ ok: boolean; data: KnowledgeItem[]; total: number }>(
        `/book/knowledge/search?q=${encodeURIComponent(query.trim())}&limit=20`,
      );
      setResults(Array.isArray(data?.data) ? data.data : []);
    } catch (e) {
      setError(e);
      setResults([]);
    } finally {
      setLoading(false);
    }
  };

  // Честная индикация: при сбое — ошибка с повтором, а не «Ничего не найдено».
  if (error) {
    return (
      <StateView
        state="error"
        title="Не удалось выполнить поиск знаний"
        description={errorDescription(error)}
        onRetry={() => void handleSearch()}
      />
    );
  }

  const columns = [
    {
      title: 'Источник', key: 'source', width: 150,
      render: (_: unknown, record: unknown) => {
        const r = record as KnowledgeItem;
        return (
          <LTag color={r.source === 'genome' ? 'purple' : 'blue'}>
            {r.source === 'genome' ? (GENOME_TYPE_LABELS[r.type || ''] || 'Геном') : 'Расширение'}
          </LTag>
        );
      },
    },
    {
      title: 'Название', key: 'title',
      render: (_: unknown, record: unknown) => {
        const r = record as KnowledgeItem;
        return <strong style={{ fontSize: 13 }}>{knowledgeTitle(r) || '—'}</strong>;
      },
    },
    {
      title: 'Происхождение', key: 'origin',
      render: (_: unknown, record: unknown) => {
        const r = record as KnowledgeItem;
        return (
          <span style={{ fontSize: 11, color: '#666', fontFamily: 'monospace' }} title={knowledgeOrigin(r)}>
            {knowledgeOrigin(r)}
          </span>
        );
      },
    },
    {
      title: 'Достоверность', key: 'confidence', width: 160,
      render: (_: unknown, record: unknown) => {
        const r = record as KnowledgeItem;
        const conf = r.data?.confidence;
        const val = r.data?.validation_score;
        if (conf == null && val == null) return <span style={{ color: '#999' }}>—</span>;
        return (
          <span style={{ display: 'inline-flex', gap: 6, alignItems: 'center' }}>
            {conf != null && (
              <span style={{ color: confColor(conf), fontWeight: 600, fontSize: 12 }}>{Math.round(conf * 100)}%</span>
            )}
            {val != null && (
              <span style={{ color: '#999', fontSize: 11 }}>валидация {Math.round(val * 100)}%</span>
            )}
          </span>
        );
      },
    },
    {
      title: 'Описание', key: 'description',
      render: (_: unknown, record: unknown) => {
        const s = knowledgeSnippet(record as KnowledgeItem);
        if (!s) return <span style={{ color: '#999' }}>—</span>;
        return <span style={{ fontSize: 13 }}>{s.length > 200 ? s.slice(0, 200) + '...' : s}</span>;
      },
    },
  ];

  return (
    <div>
      <SearchBar value={query} onChange={setQuery} onSearch={handleSearch} placeholder="Поиск по базе знаний книги..." loading={loading} />

      {searched && (
        <LSpace style={{ marginBottom: 16 }}>
          <LTag>Найдено: {results.length} результатов</LTag>
        </LSpace>
      )}

      {loading ? (
        <div style={{ textAlign: 'center', padding: 48 }}><LSpin /></div>
      ) : results.length > 0 ? (
        <LTable columns={columns} dataSource={results} rowKey="id" size="small" pagination={{ pageSize: 10 }} />
      ) : searched ? (
        <LEmpty description="Ничего не найдено" />
      ) : null}
    </div>
  );
}

function CommunitySearchPanel() {
  const [query, setQuery] = useState('');
  const [searchQuery, setSearchQuery] = useState('');

  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ['community-search-tab', searchQuery],
    queryFn: () => api.get<{ interpretations: Interpretation[]; artifacts: Artifact[]; total: number }>(`/book/community/search?q=${encodeURIComponent(searchQuery)}&limit=20`),
    enabled: searchQuery.length >= 2,
  });

  const interpretations = data?.interpretations || [];
  const artifacts = data?.artifacts || [];

  const handleSearch = () => {
    if (query.trim().length >= 2) setSearchQuery(query.trim());
  };

  // Честная индикация: при сбое — ошибка с повтором, а не «Ничего не найдено».
  if (isError) {
    return (
      <StateView
        state="error"
        title="Не удалось выполнить поиск в сообществе"
        description={errorDescription(error)}
        onRetry={() => void refetch()}
      />
    );
  }

  return (
    <div>
      <SearchBar value={query} onChange={setQuery} onSearch={handleSearch} placeholder="Поиск по интерпретациям и артефактам сообщества..." loading={isLoading} />

      {isLoading ? (
        <div style={{ textAlign: 'center', padding: 48 }}><LSpin /></div>
      ) : (interpretations.length + artifacts.length) > 0 ? (
        <LTabs
          items={[
            {
              key: 'interpretations',
              label: <><BulbOutlined /> Интерпретации ({interpretations.length})</>,
              children: (
                <div>
                  {interpretations.map((item: Interpretation) => (
                    <LCard key={item.id} size="small" style={{ marginBottom: 8 }}>
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 4, width: '100%' }}>
                        <LSpace size={8}>
                          <span style={{ fontWeight: 600, fontSize: 13 }}>{item.reader_name}</span>
                          <LikeOutlined style={{ fontSize: 12 }} /> <span style={{ fontSize: 12 }}>{item.likes}</span>
                        </LSpace>
                        <span>{item.text}</span>
                        <LSpace wrap size={4}>
                          {item.themes.map((t, i) => <LTag key={i}>{t}</LTag>)}
                          {item.characters.map((c, i) => <LTag key={i} color="blue">{c}</LTag>)}
                        </LSpace>
                      </div>
                    </LCard>
                  ))}
                </div>
              ),
            },
            {
              key: 'artifacts',
              label: <><DatabaseOutlined /> Артефакты ({artifacts.length})</>,
              children: (
                <div>
                  {artifacts.map((item: Artifact) => (
                    <LCard key={item.id} size="small" style={{ marginBottom: 8 }} title={item.title}>
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 4, width: '100%' }}>
                        <LSpace size={8}>
                          <LTag color={item.category === 'archaeology' ? 'brown' : 'blue'}>{item.category}</LTag>
                          <span style={{ color: '#999', fontSize: 13 }}>{item.location}</span>
                          <LikeOutlined style={{ fontSize: 12 }} /> <span style={{ fontSize: 12 }}>{item.likes}</span>
                        </LSpace>
                        <span>{item.description}</span>
                        <LSpace wrap size={4}>
                          {item.related_themes.map((t, i) => <LTag key={i}>{t}</LTag>)}
                        </LSpace>
                      </div>
                    </LCard>
                  ))}
                </div>
              ),
            },
          ]}
        />
      ) : searchQuery ? (
        <LEmpty description="Ничего не найдено" />
      ) : null}
    </div>
  );
}

function FactsSearchPanel() {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<FactResult[]>([]);
  const [loading, setLoading] = useState(false);
  const [searched, setSearched] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const handleSearch = async () => {
    if (!query.trim()) return;
    setLoading(true);
    setSearched(true);
    setError(null);
    try {
      const data = await api.get<FactResult[]>(`/book/os/facts/search?statement=${encodeURIComponent(query.trim())}`);
      setResults(Array.isArray(data) ? data : []);
    } catch (e) {
      setError(e);
      setResults([]);
    } finally {
      setLoading(false);
    }
  };

  // Честная индикация: при сбое — ошибка с повтором, а не «Фактов не найдено».
  if (error) {
    return (
      <StateView
        state="error"
        title="Не удалось найти факты"
        description={errorDescription(error)}
        onRetry={() => void handleSearch()}
      />
    );
  }

  const columns = [
    { title: 'Утверждение', dataIndex: 'statement', key: 'statement', render: (v: unknown) => <span>{v as string}</span> },
    { title: 'Сущность', dataIndex: 'entity_id', key: 'entity', render: (v: unknown) => <LTag>{v as string}</LTag> },
    {
      title: 'Происхождение', key: 'provenance', width: 200,
      render: (_: unknown, record: unknown) => {
        const r = record as FactResult;
        const color = factProvenanceColor(r.provenance);
        const warn = isFactProvenanceWarning(r.provenance);
        return (
          <LTag
            title={r.doc_id}
            style={{ margin: 0, background: color + '22', color, borderColor: color + '44' }}
          >
            {warn ? '⚠ ' : ''}{factProvenanceLabel(r.provenance)}
          </LTag>
        );
      },
    },
    {
      title: 'Уверенность', dataIndex: 'confidence', key: 'confidence', width: 130,
      render: (v: unknown) => {
        const c = v as number;
        return <span style={{ color: confColor(c), fontWeight: 600 }}>{Math.round(c * 100)}%</span>;
      },
    },
  ];

  return (
    <div>
      <SearchBar value={query} onChange={setQuery} onSearch={handleSearch} placeholder="Поиск по фактам книги..." loading={loading} />

      {searched && (
        <LSpace style={{ marginBottom: 16 }}>
          <LTag>Найдено: {results.length} фактов</LTag>
        </LSpace>
      )}

      {loading ? (
        <div style={{ textAlign: 'center', padding: 48 }}><LSpin /></div>
      ) : results.length > 0 ? (
        <LTable columns={columns} dataSource={results} rowKey="id" size="small" pagination={{ pageSize: 10 }} />
      ) : searched ? (
        <LEmpty description="Фактов не найдено" />
      ) : null}
    </div>
  );
}

function EntitiesSearchPanel() {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<EntityResult[]>([]);
  const [loading, setLoading] = useState(false);
  const [searched, setSearched] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [selectedEntity, setSelectedEntity] = useState<EntityResult | null>(null);

  const handleSearch = async () => {
    if (!query.trim()) return;
    setLoading(true);
    setSearched(true);
    setError(null);
    setSelectedEntity(null);
    try {
      const data = await api.get<EntityResult[]>(`/book/os/entities?query=${encodeURIComponent(query.trim())}`);
      setResults(Array.isArray(data) ? data : []);
    } catch (e) {
      setError(e);
      setResults([]);
    } finally {
      setLoading(false);
    }
  };

  // Честная индикация: при сбое — ошибка с повтором, а не «Сущностей не найдено».
  if (error) {
    return (
      <StateView
        state="error"
        title="Не удалось найти сущности"
        description={errorDescription(error)}
        onRetry={() => void handleSearch()}
      />
    );
  }

  const columns = [
    { title: 'Название', dataIndex: 'name', key: 'name', render: (v: unknown) => <strong>{v as string}</strong> },
    { title: 'Тип', dataIndex: 'type', key: 'type', width: 140, render: (v: unknown) => v ? <LTag>{v as string}</LTag> : '—' },
    {
      title: 'Описание', key: 'description',
      render: (_: unknown, record: unknown) => {
        const d = (record as EntityResult).description || '';
        if (!d) return <span style={{ color: '#999' }}>—</span>;
        return <span style={{ fontSize: 12, color: '#555' }}>{d.length > 160 ? d.slice(0, 160) + '...' : d}</span>;
      },
    },
    {
      title: 'ID', dataIndex: 'id', key: 'id', width: 180,
      render: (v: unknown) => {
        const s = String(v ?? '');
        if (!s) return '—';
        return <span style={{ fontSize: 11, color: '#999', fontFamily: 'monospace' }} title={s}>{s.length > 24 ? s.slice(0, 24) + '…' : s}</span>;
      },
    },
    {
      title: '', key: 'actions', width: 100,
      render: (_: unknown, record: unknown) => {
        const r = record as EntityResult;
        return (
          <LButton
            size="small"
            type={selectedEntity?.id === r.id ? 'primary' : 'default'}
            onClick={() => setSelectedEntity(selectedEntity?.id === r.id ? null : r)}
          >
            {selectedEntity?.id === r.id ? 'Скрыть' : 'Подробнее'}
          </LButton>
        );
      },
    },
  ];

  return (
    <div>
      <SearchBar value={query} onChange={setQuery} onSearch={handleSearch} placeholder="Поиск по сущностям (персонажи, локации, события)..." loading={loading} />

      {searched && (
        <LSpace style={{ marginBottom: 16 }}>
          <LTag>Найдено: {results.length} сущностей</LTag>
        </LSpace>
      )}

      {loading ? (
        <div style={{ textAlign: 'center', padding: 48 }}><LSpin /></div>
      ) : results.length > 0 ? (
        <>
          <LTable columns={columns} dataSource={results} rowKey="id" size="small" pagination={{ pageSize: 10 }} />
          {selectedEntity && (
            <div style={{ marginTop: 16 }}>
              <CorrectionsReasoningsSection subjectId={selectedEntity.id} />
            </div>
          )}
        </>
      ) : searched ? (
        <LEmpty description="Сущностей не найдено" />
      ) : null}
    </div>
  );
}

function GraphSearchPanel() {
  const [entityId, setEntityId] = useState('');
  const [results, setResults] = useState<unknown[]>([]);
  const [loading, setLoading] = useState(false);
  const [searched, setSearched] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const handleSearch = async () => {
    if (!entityId.trim()) return;
    setLoading(true);
    setSearched(true);
    setError(null);
    try {
      const data = await api.get<{ neighbors: { id: string; name: string; type: string; relationship: string }[] }>(`/book/graph/entity/${encodeURIComponent(entityId.trim())}/neighbors?depth=2`);
      setResults(data.neighbors || []);
    } catch (e) {
      setError(e);
      setResults([]);
    } finally {
      setLoading(false);
    }
  };

  // Честная индикация: при сбое — ошибка с повтором, а не «Связей не найдено».
  if (error) {
    return (
      <StateView
        state="error"
        title="Не удалось найти связи"
        description={errorDescription(error)}
        onRetry={() => void handleSearch()}
      />
    );
  }

  const columns = [
    { title: 'ID', dataIndex: 'id', key: 'id', render: (v: unknown) => <LTag>{v as string}</LTag> },
    { title: 'Название', dataIndex: 'name', key: 'name', render: (v: unknown) => <strong>{v as string}</strong> },
    { title: 'Тип', dataIndex: 'type', key: 'type', render: (v: unknown) => v ? <LTag>{v as string}</LTag> : '—' },
    { title: 'Связь', dataIndex: 'relationship', key: 'rel', render: (v: unknown) => (v as string) || '—' },
  ];

  return (
    <div>
      <SearchBar value={entityId} onChange={setEntityId} onSearch={handleSearch} placeholder="Введите ID сущности для поиска связей..." loading={loading} />

      {searched && (
        <LSpace style={{ marginBottom: 16 }}>
          <LTag>Найдено: {results.length} связей</LTag>
        </LSpace>
      )}

      {loading ? (
        <div style={{ textAlign: 'center', padding: 48 }}><LSpin /></div>
      ) : results.length > 0 ? (
        <LTable columns={columns} dataSource={results} rowKey="id" size="small" pagination={{ pageSize: 10 }} />
      ) : searched ? (
        <LEmpty description="Связей не найдено" />
      ) : null}
    </div>
  );
}

function SearchContent() {
  const items = [
    { key: 'global', label: <><GlobalOutlined /> Везде</>, children: <GlobalSearchPanel /> },
    { key: 'knowledge', label: <><BookOutlined /> Знания</>, children: <KnowledgeSearchPanel /> },
    { key: 'community', label: <><TeamOutlined /> Сообщество</>, children: <CommunitySearchPanel /> },
    { key: 'facts', label: <><FileTextOutlined /> Факты</>, children: <FactsSearchPanel /> },
    { key: 'entities', label: <><DatabaseOutlined /> Сущности</>, children: <EntitiesSearchPanel /> },
    { key: 'graph', label: 'Граф', children: <GraphSearchPanel /> },
  ];

  return (
    <div style={{ maxWidth: 1000, margin: '0 auto' }}>
      <h2><SearchOutlined /> Поиск</h2>
      <p style={{ color: '#666' }}>
        Ищите информацию в базе знаний книги — знания, факты, сущности, связи, интерпретации и артефакты сообщества.
      </p>
      <LTabs items={items} defaultActiveKey="global" />
    </div>
  );
}

export default function SearchPage() {
  return (
    <ProtectedRoute>
      <SearchContent />
    </ProtectedRoute>
  );
}