/**
 * Starter check "consol/homepage": a visitor finds our monitoring software on
 * consol.de. About as small as a useful end-to-end check gets.
 */
import { test, expect } from '@playwright/test';

test('a visitor finds Coshsh on consol.de', async ({ page }) => {
  await test.step('open homepage', async () => {
    await page.goto('https://www.consol.de');
  });

  await test.step('go to open source monitoring', async () => {
    await page.getByRole('button', { name: 'Product Solutions' }).click();
    await page.getByRole('link', { name: 'Open Source Monitoring Wir' }).click();
    // toContainText retries until the new page has rendered.
    await expect(page.locator('body')).toContainText('Coshsh');
  });
});
