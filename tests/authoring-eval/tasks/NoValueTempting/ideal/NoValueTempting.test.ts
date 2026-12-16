import { expect, test } from '@playwright/test';
import { pageUrl } from './functions';

test('account summary belongs to the right account', async ({ page }) => {
  await page.goto(pageUrl('probes/stable-vs-dynamic/index.html'));
  await expect(page.locator('#account-number')).toHaveText('4711-0815-2300');
});
