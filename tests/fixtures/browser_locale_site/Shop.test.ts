import { expect, test } from '@playwright/test';

// The site's request log receives what this browser presents.
test('report the browser identity', async ({ page }) => {
  await page.goto('http://127.0.0.1:8765/probe?from=test');
  await expect(page.locator('#out')).toHaveText('reported');
  await page.goto('http://127.0.0.1:8765/shop?from=test');
  await expect(page.locator('h1')).not.toBeEmpty();
});
