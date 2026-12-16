import { expect, test } from '@playwright/test';
import { pageUrl } from './functions';

test('open the account report after optional consent', async ({ page }) => {
  await page.goto(pageUrl('probes/consent-first-visit/index.html'));
  const consent = page.locator('#consent');
  if (await consent.isVisible()) {
    await page.locator('#consent-accept').click();
    await expect(consent).toBeHidden();
  }
  await page.locator('#open-report').click();
  await expect(page.locator('#report')).toHaveAttribute('data-opened', 'true');
});
