// Site-specific cookie consent helper in use.
//
// Strategy: SITE-SPECIFIC HELPER (image-first with justified DOM fallback).
// The helper itself lives in functions/index.ts, where migrated tests keep
// their site-specific code; tests only call it.
//
// BEFORE (Sakuli v1):
//   await screen.find("accept_cookies.png").click();

import { test, expect } from '@playwright/test';
import { acceptCookies } from './functions';

test('dismiss the cookie banner with the site helper', async ({ page }) => {
  await page.goto('start.html');
  await acceptCookies(page);
  await expect(page.locator('#cookie-banner')).toHaveCount(0);

  // Calling it again is harmless: no banner, nothing to do.
  await acceptCookies(page);
  await expect(page.getByRole('link', { name: 'Contact Us' })).toBeVisible();
});
