// Migration example: Sakuli DOM step → Playwright locator
//
// Strategy: PURE DOM (original was DOM-based)
// The original used Sahi DOM selectors, so the migration stays DOM-only.
// No image matching needed or appropriate here.
//
// BEFORE (Sakuli v1 — Sahi-style DOM selection):
//   _setValue(_textbox("username"), "testuser");
//   _click(_button("Login"));
//   _click(_link("Impressum"));

import { test, expect } from '@playwright/test';
import { cepLog } from 'check-cep-helpers';

test('DOM steps stay DOM steps', async ({ page }) => {
  await page.goto('login.html');

  // _setValue(_textbox("username"), "testuser") → locator.fill()
  await page.locator('input[name="username"]').fill('testuser');
  cepLog('Filled username');

  // _click(_button("Login")) → getByRole('button')
  await page.getByRole('button', { name: 'Login' }).click();
  await expect(page.locator('#welcome')).toHaveText('Welcome, testuser');
  cepLog('Clicked Login button');

  // _click(_link("Impressum")) → getByRole('link')
  await page.getByRole('link', { name: 'Impressum' }).click();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Impressum');
  cepLog('Clicked Impressum link');
});

// Key rules:
// - DOM steps in Sakuli → DOM locators in Playwright (not image matching)
// - Prefer getByRole() when the element has accessible text
// - Use page.locator() with a CSS selector when role-based won't work
// - _setValue → fill() (direct value set, not keystroke simulation)
