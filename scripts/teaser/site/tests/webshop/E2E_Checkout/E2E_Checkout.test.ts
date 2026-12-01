import { test, expect } from '@playwright/test';

test('a product can be added to the cart', async ({ page }) => {
  await page.goto('http://webshop:8080/shop.html');
  await page.getByRole('button', { name: 'Search' }).click();
  await page.getByRole('button', { name: 'Add to cart' }).first().click();
  await expect(page.locator('#cart')).toContainText('Cart: Blue Widget');
});
