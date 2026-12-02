// Captures the reference images of the floor plan symbols into assets/.
// Run in the check_cep image, from the repository root (see ../README.md).
import { mkdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { chromium } from '@playwright/test';

const PORTAL = new URL('../portal/index.html', import.meta.url).href;
const ASSETS = fileURLToPath(new URL('./assets/', import.meta.url));
const SLOTS = [150, 450, 750].flatMap((x) => [130, 350].map((y) => ({ x, y })));
const SIZE = 110; // symbol including its white border; the selection ring lies outside

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1 });
await page.goto(PORTAL);
await page.getByLabel('Benutzername').fill('mmuster');
await page.getByLabel('Passwort').fill('demo');
await page.getByRole('button', { name: 'Anmelden' }).click();
await page.getByRole('heading', { name: 'Katalog' }).waitFor();
await page.evaluate(() => { location.hash = '#/order'; });

const canvas = page.locator('canvas');
await canvas.waitFor();
await canvas.scrollIntoViewIfNeeded();
const box = await canvas.boundingBox();
const names = await page.evaluate(() => Object.fromEntries(POINTS.map((p) => [p.name.de, p.id])));
const point = page.getByTestId('delivery-point');
mkdirSync(ASSETS, { recursive: true });

const written = new Set();
let before = await point.textContent();
for (const slot of SLOTS) {
  await page.mouse.click(box.x + slot.x, box.y + slot.y);
  const name = await point.textContent();
  if (name === before) continue; // empty slot
  before = name;
  await page.screenshot({
    path: `${ASSETS}${names[name]}.png`,
    clip: { x: box.x + slot.x - SIZE / 2, y: box.y + slot.y - SIZE / 2, width: SIZE, height: SIZE },
  });
  written.add(names[name]);
}
await browser.close();

const complete = Object.values(names).every((id) => written.has(id)) && written.size === Object.keys(names).length;
console.log(`written: ${[...written].sort().join(', ')}`);
process.exit(complete ? 0 : 1);
