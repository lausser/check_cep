import { test, expect } from '@playwright/test';
import { vision } from 'check-cep-vision';

const card = { region: { x: 630, y: 195, width: 400, height: 545 }, highlightMs: 900 };

test('operator signs in to the portal', async ({ page }) => {
  await page.goto('http://cloudops-portal:8080/login.html');
  await vision.typeByImage(page, 'assets/username-field.png', 'operator', card);
  await vision.typeByImage(page, 'assets/password-field.png', 's3cret!Pass', card);
  await vision.clickByImage(page, 'assets/signin-cta.png', card);
  await expect(page.locator('#result')).toContainText('Signed in as operator');
});
