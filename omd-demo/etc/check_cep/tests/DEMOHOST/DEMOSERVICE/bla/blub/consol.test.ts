import { test, expect } from '@playwright/test';

test('should find Coshsh on consol.de', async ({ page }) => {
  // Navigate to https://www.consol.de
  await page.goto('https://www.consol.de');

  // Click on 'Product Solutions'
  await page.getByRole('button', { name: 'Product Solutions' }).click();

  // Click on 'Open Source Monitoring'
  await page.getByRole('link', { name: 'Open Source Monitoring Wir' }).click();

  // Assert that 'Coshsh' exists on the page. toContainText retries until the
  // navigation started by the click has rendered the new page; a one-shot
  // page.evaluate() would read the old page and fail intermittently.
  await expect(page.locator('body')).toContainText('Coshsh');
});

