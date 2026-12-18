import { test, expect } from '@playwright/test';

// Spec 034 FR-025: Microsoft Edge is not in the image; this must fail.
test.use({ channel: 'msedge' });

test('runs on Microsoft Edge', async ({ page }) => {
  await page.setContent('<h1>Edge channel</h1>');
  await expect(page.locator('h1')).toHaveText('Edge channel');
});
