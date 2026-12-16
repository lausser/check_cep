import { expect, test } from '@playwright/test';
import { credentials, pageUrl, toNumber } from './functions';

test('sign in and report the dashboard balance', async ({ page }) => {
  await test.step('sign_in', async () => {
    const { user, pass } = credentials();
    await page.goto(pageUrl('journey/login.html'));
    await page.locator('#username').fill(user);
    await page.locator('#password').fill(pass);
    await page.locator('#login-submit').click();
    await expect(page).toHaveURL(/dashboard\.html$/);
  });
  await test.step('check_dashboard', async () => {
    await expect(page.locator('#account-name')).toHaveText('Demo Checking Account');
    const balance = toNumber((await page.locator('#account-balance').textContent()) ?? '');
    expect(Number(balance)).toBeGreaterThan(0);
    console.log(`NagiosPerfData: 'the_custom_metric'=${balance}`);
  });
});
