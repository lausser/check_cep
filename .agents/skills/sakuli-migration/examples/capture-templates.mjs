// Captures the templates of the examples in this folder from the fixture
// pages. Run it inside the check_cep container (same render baseline as the
// tests):  node capture-templates.mjs   → PNG files in assets/

import { chromium } from '@playwright/test';
import { mkdirSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ASSETS_DIR = path.join(__dirname, 'assets');
const FIXTURE = pathToFileURL(path.join(__dirname, 'fixture')).href + '/';

async function shot(locator, name) {
  await locator.screenshot({ path: path.join(ASSETS_DIR, name), animations: 'disabled' });
}

async function captureTemplates() {
  mkdirSync(ASSETS_DIR, { recursive: true });
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1 });
  const page = await context.newPage();

  await page.goto(FIXTURE + 'start.html');
  await shot(page.locator('#cookie-banner .accept'), 'cookie-accept.png');

  await page.goto(FIXTURE + 'contact.html');
  for (const row of ['first-name', 'last-name', 'postal-code', 'city', 'email']) {
    await shot(page.locator(`#row-${row}`), `${row}-row.png`);
  }
  await shot(page.locator('#send'), 'send-btn.png');

  await page.goto(FIXTURE + 'wizard.html');
  await shot(page.locator('.next-step'), 'next-btn.png');

  await browser.close();
  console.log(`Templates saved to ${ASSETS_DIR}`);
}

captureTemplates().catch((error) => { console.error(error); process.exit(1); });
