// One-time calibration of the P1/P2 rescan cases (spec 032, research.md R8).
//
// P2 is another scan of the P1 exposure at a different scale and crop. This
// finds the display width of P2 at which the crew has the size of P1's base
// render, and where the two faces are in that render, by a fine search of the
// normalized cross-correlation over the display width. It is a measuring aid
// for writing the recipe, not a benchmark: the result is checked by eye
// (crops written to OUT_DIR) and then copied into recipe.mjs (RESCAN).
//
//   node calibrate-rescan.mjs OUT_DIR
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import { PNG } from 'pngjs';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const { cv } = require('opencv-wasm');
const here = path.dirname(fileURLToPath(import.meta.url));
const pageUrl = `file://${path.resolve(here, '..', 'scenarios', 'photo-apollo11.html')}`;
const FACES = { collins: [700, 190, 150, 180], aldrin: [1090, 420, 160, 180] };

async function shot(page, cls, width) {
  await page.goto(pageUrl);
  await page.evaluate(({ c, w }) => {
    if (c) document.documentElement.classList.add(c);
    if (w) document.documentElement.style.setProperty('--rescan-width', `${w}px`);
  }, { c: cls, w: width });
  await page.evaluate(() => Promise.all([...document.images].map((i) => i.decode().catch(() => {}))));
  return PNG.sync.read(await page.screenshot({ type: 'png' }));
}

function gray(img) {
  const rgba = cv.matFromImageData({ data: new Uint8ClampedArray(img.data), width: img.width, height: img.height });
  const g = new cv.Mat();
  cv.cvtColor(rgba, g, cv.COLOR_RGBA2GRAY, 0);
  rgba.delete();
  return g;
}

function cropPng(img, [x, y, w, h]) {
  const out = new PNG({ width: w, height: h });
  for (let row = 0; row < h; row += 1) {
    img.data.copy(out.data, row * w * 4, ((y + row) * img.width + x) * 4, ((y + row) * img.width + x + w) * 4);
  }
  return out;
}

function best(sourceGray, templateGray) {
  const result = new cv.Mat();
  cv.matchTemplate(sourceGray, templateGray, result, cv.TM_CCOEFF_NORMED);
  const { maxVal, maxLoc } = cv.minMaxLoc(result);
  result.delete();
  return { score: maxVal, x: maxLoc.x, y: maxLoc.y };
}

const outDir = process.argv[2];
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1600, height: 1000 }, deviceScaleFactor: 1 });
const base = await shot(page, null, null);
const templates = Object.fromEntries(Object.entries(FACES).map(([k, r]) => [k, { rect: r, png: cropPng(base, r) }]));
const tGray = Object.fromEntries(Object.entries(templates).map(([k, t]) => [k, gray(t.png)]));

async function evaluate(width) {
  const img = await shot(page, 'rescan', width);
  const g = gray(img);
  const hits = Object.fromEntries(Object.keys(FACES).map((k) => [k, best(g, tGray[k])]));
  g.delete();
  return { width, img, hits, total: Object.values(hits).reduce((s, h) => s + h.score, 0) };
}

let top = null;
for (let w = 1400; w <= 1800; w += 10) {
  const r = await evaluate(w);
  if (!top || r.total > top.total) top = r;
}
for (let w = top.width - 10; w <= top.width + 10; w += 1) {
  const r = await evaluate(w);
  if (r.total > top.total) top = r;
}
fs.mkdirSync(outDir, { recursive: true });
const result = { width: top.width };
for (const [k, h] of Object.entries(top.hits)) {
  const [, , w, hgt] = FACES[k];
  result[k] = { x: h.x, y: h.y, width: w, height: hgt, score: Number(h.score.toFixed(4)) };
  fs.writeFileSync(path.join(outDir, `rescan-${k}.png`), PNG.sync.write(cropPng(top.img, [h.x, h.y, w, hgt])));
  fs.writeFileSync(path.join(outDir, `base-${k}.png`), PNG.sync.write(templates[k].png));
}
console.log(JSON.stringify(result));
await browser.close();
