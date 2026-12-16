// Minimal example: click a button found by its visual appearance.
//
// This is the simplest vision-based interaction. The template image
// 'assets/submit-btn.png' is a tightly cropped screenshot of the
// submit button, captured inside the container at 1280x720 / DPR 1
// (capture-templates.mjs). The page is fixture/form.html.

import { test, expect } from '@playwright/test';
import { vision } from 'check-cep-vision';

test('click submit button by image', async ({ page }) => {
  await page.goto('form.html');

  // Always provide a region to reduce ambiguity and improve speed.
  // Named presets: 'header', 'main', 'footer', 'topLeft', 'topRight', 'left', 'right'
  await vision.clickByImage(page, 'assets/submit-btn.png', {
    region: 'main',
  });

  await expect(page).toHaveURL(/success/);
});
