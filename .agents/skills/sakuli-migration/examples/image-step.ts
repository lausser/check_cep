// Migration example: Sakuli image step → check-cep-vision
//
// Strategy: STRICT IMAGE PRESERVED
// The original used image matching and the visual target is stable,
// so the migration preserves strict image matching without DOM fallback.
//
// BEFORE (Sakuli v1):
//   await screen.find("first_name.png").mouseMove().click().type("Max");

import { test, expect } from '@playwright/test';
import { vision } from 'check-cep-vision';
import { cepLog } from 'check-cep-helpers';

test('image step stays an image step', async ({ page }) => {
  await page.goto('contact.html');

  // The Sakuli step used image matching, so the migrated step uses image
  // matching too, not a DOM selector: this preserves the locator intent.
  await vision.typeByImage(page, 'assets/first-name-row.png', 'Max', {
    region: 'main',
    clickOffset: { x: 280, y: 18 }, // shift the click from the label into the input
  });
  await expect(page.locator('#first-name')).toHaveValue('Max');
  cepLog('Filled first name field via vision');
});

// Key differences from the Sakuli original:
// - Template re-captured at 1280x720 / DPR 1 inside the container
//   (capture-templates.mjs)
// - clickOffset used because the template includes label + input
// - region: 'main' narrows the search area for reliability
// - typeByImage = click by image + keyboard.type(text)
