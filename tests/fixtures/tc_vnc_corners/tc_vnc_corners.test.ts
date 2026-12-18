import { test, expect } from '@playwright/test';
import * as path from 'path';

// Spec 034 SC-007: four coloured squares in the viewport corners. On a VNC
// screen all four must be visible; headless the screenshot is compared with
// the one playwright-cli takes of the same page.
test('corner markers', async ({ page }, testInfo) => {
  await page.goto('file://' + path.join(__dirname, 'corners.html'));
  await expect(page.locator('#br')).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath('corners.png') });
  // Headed: hold the page so the VNC framebuffer can be read.
  if (process.env.HEADED) await page.waitForTimeout(20000);
});
