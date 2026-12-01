import { test, expect } from '@playwright/test';

test('dashboard shows the cluster overview', async ({ page }) => {
  await page.goto('http://cloudops-portal:8080/dashboard.html');
  await expect(page.getByRole('heading', { name: 'CloudOps Dashboard' })).toBeVisible();
  await expect(page.locator('main')).toContainText('12 healthy');
});
