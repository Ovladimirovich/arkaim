import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('@/shared/api/client', () => ({
  apiCall: vi.fn(),
}));

describe('getKnowledgeTrace contract', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('requests the trace endpoint without query params by default', async () => {
    const { apiCall } = await import('@/shared/api/client');
    const { getKnowledgeTrace } = await import('@/shared/api/contracts/knowledge');
    vi.mocked(apiCall).mockResolvedValue({} as never);

    await getKnowledgeTrace('archaeology:синташта');

    expect(apiCall).toHaveBeenCalledTimes(1);
    const [method, url] = vi.mocked(apiCall).mock.calls[0] as [string, string];
    expect(method).toBe('GET');
    expect(url.startsWith('/knowledge/cards/trace/')).toBe(true);
    expect(url).toContain(encodeURIComponent('archaeology:синташта'));
    expect(url).not.toContain('?');
  });

  it('passes offset and limit as query params for a later page', async () => {
    const { apiCall } = await import('@/shared/api/client');
    const { getKnowledgeTrace } = await import('@/shared/api/contracts/knowledge');
    vi.mocked(apiCall).mockResolvedValue({} as never);

    await getKnowledgeTrace('region_arkaim', { offset: 50, limit: 10 });

    const [, url] = vi.mocked(apiCall).mock.calls[0] as [string, string];
    expect(url).toContain('/knowledge/cards/trace/region_arkaim?offset=50&limit=10');
  });

  it('omits absent pagination params instead of sending empty values', async () => {
    const { apiCall } = await import('@/shared/api/client');
    const { getKnowledgeTrace } = await import('@/shared/api/contracts/knowledge');
    vi.mocked(apiCall).mockResolvedValue({} as never);

    await getKnowledgeTrace('region_arkaim', { offset: 0 });

    const [, url] = vi.mocked(apiCall).mock.calls[0] as [string, string];
    expect(url).toContain('?offset=0');
    expect(url).not.toContain('limit');
  });
});

describe('getKnowledgeCard contract', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('requests the card endpoint directly, without envelope params', async () => {
    const { apiCall } = await import('@/shared/api/client');
    const { getKnowledgeCard } = await import('@/shared/api/contracts/knowledge');
    vi.mocked(apiCall).mockResolvedValue({} as never);

    await getKnowledgeCard('region_arkaim');

    expect(apiCall).toHaveBeenCalledTimes(1);
    const [method, url] = vi.mocked(apiCall).mock.calls[0] as [string, string];
    expect(method).toBe('GET');
    expect(url).toBe('/knowledge/cards/region_arkaim');
  });

  it('encodes entity ids containing reserved characters', async () => {
    const { apiCall } = await import('@/shared/api/client');
    const { getKnowledgeCard } = await import('@/shared/api/contracts/knowledge');
    vi.mocked(apiCall).mockResolvedValue({} as never);

    await getKnowledgeCard('archaeology:синташта/юг');

    const [, url] = vi.mocked(apiCall).mock.calls[0] as [string, string];
    expect(url).toContain(encodeURIComponent('archaeology:синташта/юг'));
  });
});

describe('getKnowledgeCorrections contract', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('requests the corrections list endpoint directly', async () => {
    const { apiCall } = await import('@/shared/api/client');
    const { getKnowledgeCorrections } = await import('@/shared/api/contracts/knowledge');
    vi.mocked(apiCall).mockResolvedValue([] as never);

    await getKnowledgeCorrections();

    expect(apiCall).toHaveBeenCalledTimes(1);
    const [method, url] = vi.mocked(apiCall).mock.calls[0] as [string, string];
    expect(method).toBe('GET');
    expect(url).toBe('/knowledge/corrections');
  });

  it('passes status and subject_id filters as query params', async () => {
    const { apiCall } = await import('@/shared/api/client');
    const { getKnowledgeCorrections } = await import('@/shared/api/contracts/knowledge');
    vi.mocked(apiCall).mockResolvedValue([] as never);

    await getKnowledgeCorrections({ status: 'PENDING', subject_id: 'region_arkaim' });

    const [, url] = vi.mocked(apiCall).mock.calls[0] as [string, string];
    expect(url).toContain('/knowledge/corrections?');
    expect(url).toContain('status=PENDING');
    expect(url).toContain('subject_id=region_arkaim');
  });

  it('requests a single correction by id', async () => {
    const { apiCall } = await import('@/shared/api/client');
    const { getKnowledgeCorrection } = await import('@/shared/api/contracts/knowledge');
    vi.mocked(apiCall).mockResolvedValue({} as never);

    await getKnowledgeCorrection('corr_1');

    const [method, url] = vi.mocked(apiCall).mock.calls[0] as [string, string];
    expect(method).toBe('GET');
    expect(url).toBe('/knowledge/corrections/corr_1');
  });
});

describe('create/reject/confirm correction contract', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('creates a new correction via POST /knowledge/corrections', async () => {
    const { apiCall } = await import('@/shared/api/client');
    const { createKnowledgeCorrection } = await import('@/shared/api/contracts/knowledge');
    vi.mocked(apiCall).mockResolvedValue({} as never);

    await createKnowledgeCorrection({
      findingId: 'finding_1',
      subjectId: 'region_arkaim',
      reason: 'Даты не совпадают',
      supersededClaimIds: ['claim_old'],
    });

    const [method, url, opts] = vi.mocked(apiCall).mock.calls[0] as [string, string, { body?: unknown }];
    expect(method).toBe('POST');
    expect(url).toBe('/knowledge/corrections');
    expect((opts.body as Record<string, unknown>).finding_id).toBe('finding_1');
    expect((opts.body as Record<string, unknown>).subject_id).toBe('region_arkaim');
    expect((opts.body as Record<string, unknown>).reason).toBe('Даты не совпадают');
  });

  it('confirms a correction with required fields', async () => {
    const { apiCall } = await import('@/shared/api/client');
    const { confirmKnowledgeCorrection } = await import('@/shared/api/contracts/knowledge');
    vi.mocked(apiCall).mockResolvedValue({} as never);

    await confirmKnowledgeCorrection({
      correctionId: 'corr_1',
      replacementClaimId: 'claim_2',
      reason: 'reason',
      decisionBy: 'editor_1',
      decidedAt: '2026-11-05T12:00:00Z',
      affectedReasoningIds: ['reasoning_1'],
    });

    const [method, url] = vi.mocked(apiCall).mock.calls[0] as [string, string];
    expect(method).toBe('POST');
    expect(url).toBe('/knowledge/corrections/corr_1/confirm');
  });

  it('rejects a correction with required fields', async () => {
    const { apiCall } = await import('@/shared/api/client');
    const { rejectKnowledgeCorrection } = await import('@/shared/api/contracts/knowledge');
    vi.mocked(apiCall).mockResolvedValue({} as never);

    await rejectKnowledgeCorrection({
      correctionId: 'corr_1',
      reason: 'reason',
      decisionBy: 'editor_1',
      decidedAt: '2026-11-05T12:00:00Z',
    });

    const [method, url] = vi.mocked(apiCall).mock.calls[0] as [string, string];
    expect(method).toBe('POST');
    expect(url).toBe('/knowledge/corrections/corr_1/reject');
  });

  it('updates a PENDING correction via PATCH /knowledge/corrections/{id}', async () => {
    const { apiCall } = await import('@/shared/api/client');
    const { updateKnowledgeCorrection } = await import('@/shared/api/contracts/knowledge');
    vi.mocked(apiCall).mockResolvedValue({} as never);

    await updateKnowledgeCorrection({
      correctionId: 'corr_1',
      reason: 'updated reason',
      evidenceIds: ['ev_1', 'ev_2'],
    });

    const [method, url, opts] = vi.mocked(apiCall).mock.calls[0] as [string, string, { body?: unknown }];
    expect(method).toBe('PATCH');
    expect(url).toBe('/knowledge/corrections/corr_1');
    expect((opts.body as Record<string, unknown>).reason).toBe('updated reason');
    expect((opts.body as Record<string, unknown>).evidence_ids).toEqual(['ev_1', 'ev_2']);
  });

  it('deletes a PENDING correction via DELETE /knowledge/corrections/{id}', async () => {
    const { apiCall } = await import('@/shared/api/client');
    const { deleteKnowledgeCorrection } = await import('@/shared/api/contracts/knowledge');
    vi.mocked(apiCall).mockResolvedValue({ id: 'corr_1', deleted: true });

    await deleteKnowledgeCorrection('corr_1');

    const [method, url] = vi.mocked(apiCall).mock.calls[0] as [string, string];
    expect(method).toBe('DELETE');
    expect(url).toBe('/knowledge/corrections/corr_1');
  });
});

describe('getReasonings contract', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('requests the reasoning list endpoint directly', async () => {
    const { apiCall } = await import('@/shared/api/client');
    const { getReasonings } = await import('@/shared/api/contracts/knowledge');
    vi.mocked(apiCall).mockResolvedValue([] as never);

    await getReasonings();

    expect(apiCall).toHaveBeenCalledTimes(1);
    const [method, url] = vi.mocked(apiCall).mock.calls[0] as [string, string];
    expect(method).toBe('GET');
    expect(url).toBe('/knowledge/reasoning');
  });

  it('passes subject_id and status filters as query params', async () => {
    const { apiCall } = await import('@/shared/api/client');
    const { getReasonings } = await import('@/shared/api/contracts/knowledge');
    vi.mocked(apiCall).mockResolvedValue([] as never);

    await getReasonings({ subject_id: 'world_model', status: 'RESOLVED' });

    const [, url] = vi.mocked(apiCall).mock.calls[0] as [string, string];
    expect(url).toContain('/knowledge/reasoning?');
    expect(url).toContain('subject_id=world_model');
    expect(url).toContain('status=RESOLVED');
  });

  it('requests a single reasoning by id', async () => {
    const { apiCall } = await import('@/shared/api/client');
    const { getReasoning } = await import('@/shared/api/contracts/knowledge');
    vi.mocked(apiCall).mockResolvedValue({} as never);

    await getReasoning('reasoning_1');

    const [method, url] = vi.mocked(apiCall).mock.calls[0] as [string, string];
    expect(method).toBe('GET');
    expect(url).toBe('/knowledge/reasoning/reasoning_1');
  });
});
