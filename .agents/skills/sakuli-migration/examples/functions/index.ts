// Site-specific helpers of the migrated test (fixture site).
//
// Cookie consent banners are the most common source of migration failures on
// live sites. They are restyled often, which makes strict image matching
// fragile, so the helper is image-first with a DOM fallback (Rule 3a).
// Keep such helpers here, not inline in the test.

import { Page } from '@playwright/test';
import { vision } from 'check-cep-vision';
import { cepLog } from 'check-cep-helpers';

/**
 * Dismiss the cookie consent banner. Call it right after the first
 * page.goto(). Layers: the accept button by image (DOM candidates as
 * fallback), then the settings path, then "no banner".
 */
export async function acceptCookies(page: Page): Promise<void> {
  try {
    // The banner sits at the bottom of the viewport: search the footer.
    await vision.clickByImageOr(
      page,
      'assets/cookie-accept.png',
      [
        page.getByRole('button', { name: /accept|akzeptieren|agree/i }),
        page.locator('[data-testid="cookie-accept"]'),
        page.locator('.cookie-banner button.accept'),
      ],
      {
        region: 'footer',
        timeoutMs: 3000, // banners may load asynchronously
      },
    );
    cepLog('Cookie consent accepted');
  } catch {
    // Some sites use a multi-step consent flow.
    try {
      await page.getByRole('button', { name: /settings|einstellungen/i }).click({ timeout: 2000 });
      await page.getByRole('button', { name: /accept all|alle akzeptieren/i }).click({ timeout: 2000 });
      cepLog('Cookie consent accepted via settings');
    } catch {
      // No banner: already dismissed or absent.
      cepLog('No cookie banner found (may be already dismissed)');
    }
  }
}
