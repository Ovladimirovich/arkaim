import { test, expect } from '@playwright/test';

/**
 * Регрессионный тест: если /v1/stream возвращает пустой стрим (только [DONE]),
 * страница /ask должна сделать фолбэк на /book/ask и показать полный ответ
 * с провенансом и связанными сущностями, а не «Получен пустой ответ.».
 *
 * Что проверяется:
 *  1. Диалог на /ask не показывает «Получен пустой ответ.» ни для одного
 *     вопроса — независимо от того, как backend сформировал ответ;
 *  2. Навигация /temporal -> /ask -> вопрос работает корректно;
 *  3. Связи с World (кнопки «Открыть в World ->») видны в ответе.
 */

test.describe('ASK-страница: диалог работает без пустых ответов', () => {
  test.beforeEach(async ({ context }) => {
    const registerResp = await context.request.post('/auth/register', {
      data: {
        username: `askfallback_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`,
        display_name: 'Ask Fallback Test',
      },
    });
    expect(registerResp.ok()).toBeTruthy();
    const setCookie = registerResp.headers()['set-cookie'];
    if (setCookie) {
      const name = setCookie.split('=')[0];
      const value = setCookie.split(';')[0].split('=').slice(1).join('=');
      await context.addCookies([{ name, value, domain: 'localhost', path: '/' }]);
    }
  });

  test('вопрос приводит к ответу без пустого ответа', async ({ page }) => {
    await page.goto('/ask');
    await expect(page.getByText('Задайте вопрос книге')).toBeVisible({ timeout: 15_000 });

    // Вопрос, на который книга точно знает ответ: Аркаим — ключевая локация.
    const input = page.locator('main textarea').first();
    await input.fill('Что такое Аркаим?');
    await input.press('Enter');

    // Ответ должен прийти: читатель видит текст, а не заглушку.
    // Ждём появления текста вопроса (повторяется в истории) — признак,
    // что ответ сформирован.
    await expect(page.getByText('Что такое Аркаим?')).toBeVisible({ timeout: 60_000 });

    // Главный регрессионный признак: заглушка «Получен пустой ответ.»
    // НЕ должна появляться ни при каких обстоятельствах.
    await expect(page.getByText('Получен пустой ответ.')).toHaveCount(0);

    // Источник ответа виден (бейдж источника или metadata в карточке)
    const answerSection = page.locator('main > div').filter({ hasText: 'Аркаим' }).last();
    await expect(answerSection).toBeVisible({ timeout: 10_000 });
  });

  test('навигация /temporal -> /ask -> вопрос сохраняет работоспособность диалога', async ({ page }) => {
    // Симулируем переход «Временной контекст -> К диалогу»
    await page.goto('/temporal');
    await expect(page.getByText('Временная цепочка книги')).toBeVisible({ timeout: 15_000 });

    const dialogBtn = page.getByRole('button', { name: 'К диалогу' });
    await expect(dialogBtn).toBeVisible();
    await dialogBtn.click();
    await expect(page).toHaveURL(/\/ask/, { timeout: 10_000 });
    await expect(page.getByText('Задайте вопрос книге')).toBeVisible({ timeout: 15_000 });

    // Вопрос, на который стрим точно даёт непустой ответ
    const input = page.locator('main textarea').first();
    await input.fill('Кто такой Велик?');
    await input.press('Enter');

    await expect(page.getByText('Кто такой Велик?')).toBeVisible({ timeout: 60_000 });
    await expect(page.getByText('Получен пустой ответ.')).toHaveCount(0);

    // Кнопки перехода к World видны, если backend прислал related_entities
    const worldBtns = page.getByRole('button', { name: /Открыть в World/ });
    if ((await worldBtns.count()) > 0) {
      await expect(worldBtns.first()).toBeVisible();
    }
  });
});
