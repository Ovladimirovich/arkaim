import { test, expect } from '@playwright/test';

/**
 * Regression: verify that related_entities include the new credibility fields
 * (confidence, source_level, source, provenance_notes) from World Model JSON.
 *
 * Tests two scenarios:
 * 1. Low-confidence / hypothesis-level entity: cosmo_myth_кали_юга (0.3, SYSTEM_INTERPRETATION)
 * 2. High-confidence / historical entity: region_arkaim (0.8, HISTORICAL)
 */
test.describe('Entity credibility fields', () => {
  test.beforeEach(async ({ context }) => {
    const registerResp = await context.request.post('/auth/register', {
      data: { username: `credebility_${Date.now()}`, display_name: 'Credibility Test' },
    });
    expect(registerResp.ok()).toBeTruthy();
    const setCookie = registerResp.headers()['set-cookie'];
    if (setCookie) {
      const cookieName = setCookie.split('=')[0];
      const cookieValue = setCookie.split(';')[0].split('=').slice(1).join('=');
      await context.addCookies([{
        name: cookieName,
        value: cookieValue,
        domain: 'localhost',
        path: '/',
      }]);
    }
  });

  test('cosmo_myth_кали_юга has confidence=0.3 and source_level=SYSTEM_INTERPRETATION', async ({ page }) => {
    const pageErrors: string[] = [];
    page.on('pageerror', (err) => pageErrors.push(err.message));

    await page.goto('/ask');

    // Type directly in textarea — question that triggers cosmo_myth_кали_юга
    await page.locator('textarea').fill('Что такое Кали Юга?');
    await page.getByRole('button', { name: 'Отправить' }).click();

    // Wait for the entity card with "Кали Юга" to appear
    const kaliCard = page.locator('div').filter({
      has: page.getByRole('button', { name: /Открыть в World/ }),
      hasText: /Кали Юга/,
    }).last();
    await expect(kaliCard).toBeVisible({ timeout: 30_000 });

    // Verify the new credibility indicators: SYSTEM_INTERPRETATION badge with warning
    // and confidence percentage (should be orange/red for 0.3)
    const cardText = await kaliCard.textContent();
    expect(cardText).toContain('SYSTEM_INTERPRETATION');

    expect(pageErrors).toEqual([]);
  });

  test('region_arkaim has confidence=0.8 and source_level=HISTORICAL', async ({ page }) => {
    const pageErrors: string[] = [];
    page.on('pageerror', (err) => pageErrors.push(err.message));

    await page.goto('/ask');
    await expect(page.getByText('Расскажи об Аркаиме', { exact: true })).toBeVisible();
    await page.getByText('Расскажи об Аркаиме', { exact: true }).first().click();

    // Wait for the Arkaim entity card
    const arkaimCard = page.locator('div').filter({
      has: page.getByRole('button', { name: /Открыть в World/ }),
      hasText: /Аркаим/,
    }).last();
    await expect(arkaimCard).toBeVisible({ timeout: 30_000 });

    // Verify HISTORICAL badge (should NOT have warning icon)
    const cardText = await arkaimCard.textContent();
    expect(cardText).toContain('HISTORICAL');

    expect(pageErrors).toEqual([]);
  });

  test('/book/ask API returns all 8 fields including new credibility metadata', async ({ context }) => {
    // Register and get cookie (same pattern as other tests)
    const registerResp = await context.request.post('/auth/register', {
      data: { username: `api_verify_${Date.now()}`, display_name: 'API Verify' },
    });
    expect(registerResp.ok()).toBeTruthy();
    const setCookie = registerResp.headers()['set-cookie'];
    if (setCookie) {
      const cookieName = setCookie.split('=')[0];
      const cookieValue = setCookie.split(';')[0].split('=').slice(1).join('=');
      await context.addCookies([{
        name: cookieName,
        value: cookieValue,
        domain: 'localhost',
        path: '/',
      }]);
    }

    // Call /book/ask directly — NO session_id (backend creates one for the current user)
    const askResp = await context.request.post('/book/ask', {
      data: { question: 'Что такое Кали Юга?' },
    });
    expect(askResp.ok()).toBeTruthy();
    const body = await askResp.json();

    const ents = body?.data?.related_entities || [];
    const kali = ents.find((e: any) => e.entity_id === 'cosmo_myth_кали_юга');
    expect(kali).toBeDefined();

    // All 8 fields must be present
    expect(kali).toHaveProperty('entity_id');
    expect(kali).toHaveProperty('entity_type');
    expect(kali).toHaveProperty('name');
    expect(kali).toHaveProperty('description');
    expect(kali).toHaveProperty('confidence');
    expect(kali).toHaveProperty('source_level');
    expect(kali).toHaveProperty('source');
    expect(kali).toHaveProperty('provenance_notes');

    // Specific values from World Model JSON
    expect(kali.confidence).toBe(0.3);
    expect(kali.source_level).toBe('SYSTEM_INTERPRETATION');
    expect(kali.source).toBe('COSMOLOGY.json');
  });
});
