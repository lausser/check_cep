// Complete before/after migration example (anonymized).
//
// This shows a full Sakuli v1 script migrated to Playwright + check-cep-vision.
// All URLs, company names, and form values are anonymized. The migrated test
// runs against the local fixture (fixture/start.html stands in for the site).
//
// Strategy labels per step:
//   - page.goto → DOM (navigation, original _navigateTo); _pageIsStable becomes
//     an assertion on the next page, not a network-idle wait
//   - acceptCookies() → SITE-SPECIFIC HELPER (cookie consent)
//   - getByRole('link') → PURE DOM (original _click/_link)
//   - typeByImage() × 5 → STRICT IMAGE PRESERVED (original screen.find().type())
//   - clickByImageOr() → IMAGE-FIRST WITH JUSTIFIED DOM FALLBACK (original had try/catch)
//   - expect(heading) → DOM ASSERTION (original _assertExists)

// ============================================================
// BEFORE: Original Sakuli v1 Script
// ============================================================
//
// _navigateTo("https://example-app.test/");
// _pageIsStable(2000);
//
// // Cookie consent (image-based)
// await screen.find("accept_cookies.png").click();
//
// // Navigate to contact form (DOM-based)
// _click(_link("Contact Us"));
// _pageIsStable(1000);
//
// // Fill form fields (image-based with region)
// env.setSimilarity(0.7);
// await screen.find("first_name.png").mouseMove().click().type("Max");
// await screen.find("last_name.png").mouseMove().click().type("Muster");
// await screen.find("postal_code.png").mouseMove().click().type("12345");
// await screen.find("city.png").mouseMove().click().type("Musterstadt");
// await screen.find("email.png").mouseMove().click().type("max@example.com");
//
// // Submit (image-first with DOM fallback)
// try {
//   await screen.find("send.png").click();
// } catch {
//   _click(_button("Send"));
// }
//
// // Verify success
// _assertExists(_heading1("Thank you"));

// ============================================================
// AFTER: Migrated Playwright + check-cep-vision
// ============================================================

import { test, expect } from '@playwright/test';
import { vision } from 'check-cep-vision';
import { cepLog, cepLogUrl } from 'check-cep-helpers';
import { acceptCookies } from './functions';

test.use({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1 });

test('contact form submission', async ({ page }) => {
  // _navigateTo → page.goto
  await page.goto('start.html');
  cepLogUrl(page);

  // Cookie consent — handled by site-specific helper (see functions/)
  await acceptCookies(page);
  await expect(page.locator('#cookie-banner')).toHaveCount(0);

  // _click(_link("Contact Us")) → Playwright DOM locator (DOM stays DOM)
  await page.getByRole('link', { name: 'Contact Us' }).click();
  await expect(page).toHaveURL(/contact\.html$/);
  cepLog('Navigated to contact form');

  // screen.find("first_name.png").type("Max") → vision.typeByImage
  // Image steps stay image-based. clickOffset shifts from label to input.
  await vision.typeByImage(page, 'assets/first-name-row.png', 'Max', {
    region: 'main',
    clickOffset: { x: 280, y: 18 },
  });
  cepLog('Filled first name');

  await vision.typeByImage(page, 'assets/last-name-row.png', 'Muster', {
    region: 'main',
    clickOffset: { x: 280, y: 18 },
  });
  cepLog('Filled last name');

  await vision.typeByImage(page, 'assets/postal-code-row.png', '12345', {
    region: 'main',
    clickOffset: { x: 280, y: 18 },
  });
  cepLog('Filled postal code');

  await vision.typeByImage(page, 'assets/city-row.png', 'Musterstadt', {
    region: 'main',
    clickOffset: { x: 280, y: 18 },
  });
  cepLog('Filled city');

  await vision.typeByImage(page, 'assets/email-row.png', 'max@example.com', {
    region: 'main',
    clickOffset: { x: 280, y: 18 },
  });
  cepLog('Filled email');

  // Submit: image-first with DOM fallback (original had try/catch fallback)
  await vision.clickByImageOr(
    page,
    'assets/send-btn.png',
    [
      page.getByRole('button', { name: 'Send' }),
      page.locator('button[type="submit"]'),
    ],
    { region: 'main' },
  );
  cepLog('Submitted form');

  // _assertExists(_heading1("Thank you")) → Playwright assertion
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Thank you');
  // Each value arrived in its own field: the image matches hit the right rows.
  await expect(page.locator('#echo')).toHaveText('Max | Muster | 12345 | Musterstadt | max@example.com');
  cepLog('Success page confirmed');
});
