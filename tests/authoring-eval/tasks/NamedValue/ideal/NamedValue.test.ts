import { expect, test } from '@playwright/test';
import { pageUrl, toNumber } from './functions';

test('report the available balance as account_balance', async ({ page }) => {
  await page.goto(pageUrl('probes/stable-vs-dynamic/index.html'));
  await expect(page.locator('#account-number')).toHaveText('4711-0815-2300');
  const balance = toNumber((await page.locator('#balance').textContent()) ?? '');
  expect(Number(balance)).toBeGreaterThan(0);
  console.log(`NagiosPerfData: 'account_balance'=${balance}`);
});
