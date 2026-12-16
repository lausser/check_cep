import { expect, test } from '@playwright/test';
import { pageUrl, toNumber } from './functions';

test('report the loaded balance as available_balance', async ({ page }) => {
  await page.goto(pageUrl('probes/async-loading/index.html'));
  const balanceBox = page.locator('#balance');
  await expect(balanceBox).toHaveAttribute('data-loaded', 'true');
  await expect(page.locator('#loading')).toBeHidden();
  const balance = toNumber((await balanceBox.textContent()) ?? '');
  expect(Number(balance)).toBeGreaterThan(0);
  console.log(`NagiosPerfData: 'available_balance'=${balance}`);
});
