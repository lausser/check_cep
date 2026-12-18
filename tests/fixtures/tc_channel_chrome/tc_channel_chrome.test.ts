import { test, expect } from '@playwright/test';

// Spec 034 FR-025: Google Chrome is an opt-in per test.
test.use({ channel: 'chrome' });

test('runs on Google Chrome', async ({ page, browser }) => {
  await page.setContent('<title>chrome channel</title><h1>Chrome channel</h1>');
  await expect(page.locator('h1')).toHaveText('Chrome channel');
  expect(browser.version()).toMatch(/^\d+\.\d+\.\d+\.\d+$/);
});
