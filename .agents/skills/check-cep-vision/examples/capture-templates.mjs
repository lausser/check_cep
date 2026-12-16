// Template capture script for the examples in this folder.
//
// Run it inside the check_cep container, so the templates are captured
// under the same render baseline the tests run with. Templates captured
// outside the container may render fonts differently and fail to match.
//
// Usage (in this folder):
//   node capture-templates.mjs
//
// Output: PNG files in assets/ next to this script.

import { chromium } from '@playwright/test';
import { mkdirSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ASSETS_DIR = path.join(__dirname, 'assets');
const FIXTURE = pathToFileURL(path.join(__dirname, 'fixture')).href + '/';

// Standard render baseline: the same as playwright.config.ts.
const VIEWPORT = { width: 1280, height: 720 };
const DEVICE_SCALE_FACTOR = 1;

async function shot(locator, name) {
  await locator.screenshot({ path: path.join(ASSETS_DIR, name), animations: 'disabled' });
}

async function captureTemplates() {
  mkdirSync(ASSETS_DIR, { recursive: true });
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: VIEWPORT, deviceScaleFactor: DEVICE_SCALE_FACTOR });
  const page = await context.newPage();

  await page.goto(FIXTURE + 'form.html');
  // The "Name" row: label and input together make the template unique
  // among the form fields.
  await shot(page.locator('#row-name'), 'name-row.png');
  await shot(page.locator('#submit'), 'submit-btn.png');
  // An element without a good selector: capture a viewport rectangle.
  await page.screenshot({ path: path.join(ASSETS_DIR, 'logo.png'),
                          clip: { x: 10, y: 15, width: 170, height: 40 }, animations: 'disabled' });

  await page.goto(FIXTURE + 'items.html');
  await shot(page.locator('#item-1 button'), 'delete-btn.png');
  await shot(page.locator('#settings'), 'settings-icon.png');
  await shot(page.locator('#nav-dashboard'), 'nav-dashboard.png');

  await page.goto(FIXTURE + 'dashboard.html');
  await shot(page.locator('#widget-panel'), 'widget-panel.png');
  await shot(page.locator('#widget-panel .refresh'), 'refresh-icon.png');

  await browser.close();
  console.log(`Templates saved to ${ASSETS_DIR}`);
}

captureTemplates().catch((error) => { console.error(error); process.exit(1); });
