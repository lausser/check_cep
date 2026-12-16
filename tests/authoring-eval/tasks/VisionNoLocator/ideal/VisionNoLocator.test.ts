import { expect, test } from '@playwright/test';
import { vision } from 'check-cep-vision';
import { asset, pageUrl } from './functions';

test('activate the icon-only control by image', async ({ page }) => {
  await page.goto(pageUrl('probes/no-stable-locator/index.html'));
  await vision.clickByImage(page, asset('play-icon.png'));
  await expect(page.locator('#status')).toHaveAttribute('data-activated', 'true');
});
