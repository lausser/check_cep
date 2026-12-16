// Migration example: Sakuli image-first with DOM fallback
//
// Strategy: IMAGE-FIRST WITH JUSTIFIED DOM FALLBACK
// The original Sakuli script already had a try/catch fallback to DOM,
// so the migration uses clickByImageOr/typeByImageOr to preserve that pattern.
//
// BEFORE (Sakuli v1 — image step that had a known DOM fallback):
//   try {
//     await screen.find("next.png").click();
//   } catch {
//     _click(_button("Next"));
//   }

import { test, expect } from '@playwright/test';
import { vision } from 'check-cep-vision';
import { cepLog } from 'check-cep-helpers';

test('image-first steps with the fallback the original had', async ({ page }) => {
  await page.goto('wizard.html');

  // clickByImageOr: tries vision first, falls back to DOM candidates.
  // Use it only when the original Sakuli step already had a fallback; do not
  // add a fallback to strict image-only steps.
  // Candidates are Playwright Locator objects.
  const result = await vision.clickByImageOr(
    page,
    'assets/next-btn.png',
    [
      page.getByRole('button', { name: 'Next' }),
      page.locator('button.next-step'),
    ],
    { region: 'main' },
  );
  await expect(page.locator('#step-2')).toBeVisible();
  cepLog(`Clicked Next via ${result.strategy}`);

  // typeByImageOr: selectors are CSS strings (not Locator objects).
  const fillResult = await vision.typeByImageOr(
    page,
    'assets/email-row.png',
    'user@example.com',
    ['#email', 'input[name="email"]', 'input[type="email"]'],
    {
      region: 'main',
      clickOffset: { x: 280, y: 18 },
    },
  );
  await expect(page.locator('#email')).toHaveValue('user@example.com');
  cepLog(`Filled email via ${fillResult.strategy}`);
});
