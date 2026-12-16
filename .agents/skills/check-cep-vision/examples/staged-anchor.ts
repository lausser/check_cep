// Multi-stage anchor-then-target pattern.
//
// Problem: A small button template is too generic to find reliably on
// the full page: fixture/dashboard.html has the same "Refresh" icon in two
// panels, so a page-wide search is ambiguous.
//
// Solution: Use a larger, easier-to-find "anchor" image to locate the
// general area first, then search for the small target within that
// narrowed region.
//
// This is a standard technique for migrating Sakuli tests where the
// original image assets were captured under different conditions.

import { test, expect } from '@playwright/test';
import { vision } from 'check-cep-vision';
import { cepLog } from 'check-cep-helpers';

test('find small button via anchor image', async ({ page }) => {
  await page.goto('dashboard.html');

  // Stage 1: Find the larger anchor image.
  // The "widget panel" screenshot includes the panel header, borders,
  // and surrounding layout — highly unique and easy to locate.
  const anchor = await vision.locateByImage(page, 'assets/widget-panel.png', {
    region: 'main',
  });

  if (!anchor.found) {
    throw new Error(`Anchor not found: ${anchor.reason}`);
  }

  cepLog(`Anchor found at (${anchor.bestCandidate!.x}, ${anchor.bestCandidate!.y})`);

  // Stage 2: Derive a search region from the anchor position.
  // The small "Refresh" button is inside the widget panel, roughly
  // at the top-right corner of the panel.
  const panelRegion = {
    x: anchor.bestCandidate!.x,
    y: anchor.bestCandidate!.y,
    width: anchor.bestCandidate!.width,
    height: anchor.bestCandidate!.height,
  };

  // Stage 3: Search for the small target within the narrowed region.
  // Now there is only ONE "Refresh" icon in scope → unambiguous.
  await vision.clickByImage(page, 'assets/refresh-icon.png', {
    region: panelRegion,
  });

  cepLog('Clicked refresh in widget panel');
  await expect(page.locator('.widget-data')).toContainText(/updated/i);
  await expect(page.locator('.queue-data')).toHaveText('Not refreshed yet');
});
