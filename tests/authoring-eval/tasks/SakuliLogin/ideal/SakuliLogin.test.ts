import { expect, test } from '@playwright/test';
import { credentials, pageUrl } from './functions';

// Migrated from sakuli/testcase.js: its three endOfStep timings become steps.
test('nordbank login', async ({ page }) => {
  await test.step('open_sign_in_page', async () => {
    await page.goto(pageUrl('journey/login.html'));
    await expect(page.locator('#username')).toBeVisible();
  });
  await test.step('sign_in', async () => {
    const { user, pass } = credentials();
    await page.locator('#username').fill(user);
    await page.locator('#password').fill(pass);
    await page.locator('#login-submit').click();
    await expect(page).toHaveURL(/dashboard\.html$/);
  });
  await test.step('check_dashboard', async () => {
    await expect(page.locator('#account-name')).toHaveText('Demo Checking Account');
  });
});
