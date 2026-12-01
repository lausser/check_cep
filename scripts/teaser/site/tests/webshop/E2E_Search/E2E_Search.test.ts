import { test, expect } from '@playwright/test';

test('search finds a product', async ({ page }) => {
  await page.goto('http://webshop:8080/shop.html');
  await page.getByLabel('Search products').fill('widget');
  await page.getByRole('button', { name: 'Search' }).click();
  await expect(page.locator('#results')).toContainText('Blue Widget');
});
