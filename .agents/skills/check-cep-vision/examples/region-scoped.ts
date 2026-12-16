// Region narrowing: resolve ambiguity when multiple similar elements exist.
//
// Problem: A page has six identical "Delete" buttons in a table.
// Full-page search → ambiguous (multiple candidates score ~equally).
// Solution: Narrow the search to the specific table row.

import { test, expect } from '@playwright/test';
import { vision } from 'check-cep-vision';
import { cepLog } from 'check-cep-helpers';

test('click delete button in specific table row', async ({ page }) => {
  await page.goto('items.html');

  // Define regions for specific table rows.
  // These are pixel rectangles relative to the 1280x720 viewport.
  const FIRST_ROW = { x: 740, y: 230, width: 530, height: 65 };

  // With the region narrowed to the first row, only one "Delete" button
  // is in scope → unambiguous match.
  await vision.clickByImage(page, 'assets/delete-btn.png', {
    region: FIRST_ROW,
  });

  await expect(page.locator('#item-1 .name')).toHaveText('(deleted)');
  await expect(page.locator('#item-2 .name')).toHaveText('Item 2');
  cepLog('Deleted first item');

  // Named presets work for coarser scoping.
  // 'topRight' = right half of viewport, top 35% height.
  await vision.clickByImage(page, 'assets/settings-icon.png', {
    region: 'topRight',
  });

  await expect(page.locator('#settings-panel')).toBeVisible();
  cepLog('Opened settings');

  // Custom rectangle for a sidebar panel.
  const SIDEBAR = { x: 0, y: 100, width: 250, height: 620 };
  await vision.clickByImage(page, 'assets/nav-dashboard.png', {
    region: SIDEBAR,
  });

  cepLog('Navigated to dashboard');
  await expect(page).toHaveURL(/dashboard/);
});
