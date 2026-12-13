// Corpus generator (spec 032, T021). Runs inside the check_cep image, offline:
//
//   podman run --network=none … node /home/pwuser/repo/tests/vision-bench/generate/generate.mjs [--verify]
//
// Renders every scenario variant a case needs (Chromium, deviceScaleFactor 1,
// fixed viewport), cuts the templates, derives expected click points from the
// DOM (ui) or the photo geometry (photo), and writes corpus/images/,
// corpus/templates/ and corpus/manifest.json with sha256, width and height.
//
// When the manifest is frozen (frozenAt set), or with --verify, it only renders
// the screenshots and checks them against the manifest hashes (exit 1 on a
// mismatch); templates and the manifest are left alone.
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import { PNG } from 'pngjs';
import { CORPUS_VERSION, VIEWPORTS, VARIANTS, RESCAN, SCENARIOS, CASES } from './recipe.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const benchDir = path.resolve(here, '..');
const repoRoot = path.resolve(benchDir, '..', '..');
const corpusDir = path.join(benchDir, 'corpus');
const manifestPath = path.join(corpusDir, 'manifest.json');

// index.js DEFAULT_SCALES and the gate's scale tolerance.
const DEFAULT_SCALES = [0.97, 1.0, 1.03];
const SCALE_TOLERANCE = 0.015;

const sha256 = (buf) => crypto.createHash('sha256').update(buf).digest('hex');
const scenarioById = new Map(SCENARIOS.map((s) => [s.id, s]));
const renderKey = (scenario, variant) => `${scenario}--${variant}`;

function fail(message) {
  console.error(`generate: ${message}`);
  process.exit(1);
}

// ---------------------------------------------------------------------------
// Rendering
// ---------------------------------------------------------------------------

/** Which renders are needed and which selectors each one must measure. */
function planRenders() {
  const plan = new Map();
  const need = (scenario, variant, selector) => {
    const key = renderKey(scenario, variant);
    if (!plan.has(key)) plan.set(key, { scenario, variant, selectors: new Map() });
    if (selector) plan.get(key).selectors.set(selectorKey(selector), selector);
  };
  for (const c of CASES) {
    const own = scenarioOf(c);
    const t = c.template;
    need(own.id, c.shot);
    if (own.family === 'photo') need(own.id, 'base');
    if (t.special) continue;
    const tScenario = t.scenario || own.id;
    const tVariant = t.variant || 'base';
    need(tScenario, tVariant, t.sel ? t : null);
    if (scenarioById.get(tScenario).family === 'photo') need(tScenario, 'base');
    if (own.family === 'ui' && !t.special) {
      need(own.id, c.shot, c.target && c.target.sel ? c.target : (tScenario === own.id ? t : null));
      if (c.clickTarget) {
        need(own.id, c.shot, c.clickTarget);
        need(tScenario, tVariant, c.clickTarget);
      }
    }
  }
  return plan;
}

const selectorKey = (s) => `${s.sel}@${s.nth ?? 0}`;

function scenarioOf(c) {
  const id = c.id.replace(/-\d+$/, '');
  const s = scenarioById.get(id);
  if (!s) fail(`case ${c.id}: no scenario ${id}`);
  return s;
}

/**
 * Screenshot until two consecutive captures are identical: Chromium may
 * re-rasterise a downscaled photo with a better filter a few frames after the
 * first paint, so a single capture is not reproducible.
 */
async function stableScreenshot(page, label) {
  let previous = await page.screenshot({ type: 'png', animations: 'disabled', caret: 'hide' });
  for (let attempt = 0; attempt < 20; attempt += 1) {
    await page.waitForTimeout(100);
    const current = await page.screenshot({ type: 'png', animations: 'disabled', caret: 'hide' });
    if (current.equals(previous)) {
      return current;
    }
    previous = current;
  }
  fail(`${label}: rendering did not settle`);
  return null;
}

async function render(browser, item) {
  const scenario = scenarioById.get(item.scenario);
  const variant = VARIANTS[item.variant];
  if (!variant) fail(`unknown variant ${item.variant}`);
  const viewport = VIEWPORTS[scenario.family];
  const context = await browser.newContext({ viewport, deviceScaleFactor: 1, colorScheme: 'light' });
  const page = await context.newPage();
  try {
    await page.goto(`file://${path.join(repoRoot, scenario.source)}`);
    if (variant.classes.length) {
      await page.evaluate((classes) => document.documentElement.classList.add(...classes), variant.classes);
    }
    if (variant.css) {
      await page.addStyleTag({ content: variant.css.replace('RESCAN_WIDTH', String(RESCAN.width)) });
    }
    await page.evaluate(async () => {
      await document.fonts.ready;
      await Promise.all([...document.images].map((img) => img.decode().catch(() => undefined)));
      await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    });
    const png = await stableScreenshot(page, `${item.scenario}/${item.variant}`);
    const boxes = new Map();
    for (const [key, s] of item.selectors) {
      const locator = page.locator(s.sel).nth(s.nth ?? 0);
      if ((await locator.count()) === 0) fail(`${item.scenario}/${item.variant}: selector ${key} not found`);
      const b = await locator.boundingBox();
      boxes.set(key, { x: Math.round(b.x), y: Math.round(b.y), width: Math.round(b.width), height: Math.round(b.height) });
    }
    const images = await page.evaluate(() => Object.fromEntries([...document.images]
      .filter((img) => img.id && getComputedStyle(img).display !== 'none')
      .map((img) => {
        const r = img.getBoundingClientRect();
        return [img.id, { x: r.x, y: r.y, width: r.width, height: r.height, naturalWidth: img.naturalWidth, naturalHeight: img.naturalHeight }];
      })));
    return { png, decoded: PNG.sync.read(png), viewport, boxes, images };
  } finally {
    await context.close();
  }
}

// ---------------------------------------------------------------------------
// Geometry
// ---------------------------------------------------------------------------

/** Map a rectangle in the base render (image #a) into image `img` of another render. */
function mapRect(rect, baseRender, toRender, img) {
  const from = baseRender.images.a;
  const to = toRender.images[img];
  if (!from || !to) fail(`image #${img} not visible in the render`);
  const fx = (v) => (v - from.x) * from.naturalWidth / from.width;
  const fy = (v) => (v - from.y) * from.naturalHeight / from.height;
  const tx = (v) => to.x + v * to.width / to.naturalWidth;
  const ty = (v) => to.y + v * to.height / to.naturalHeight;
  const x1 = tx(fx(rect[0]));
  const y1 = ty(fy(rect[1]));
  const x2 = tx(fx(rect[0] + rect[2]));
  const y2 = ty(fy(rect[1] + rect[3]));
  return { x: Math.round(x1), y: Math.round(y1), width: Math.round(x2 - x1), height: Math.round(y2 - y1) };
}

const centre = (r) => ({ x: r.x + Math.floor(r.width / 2), y: r.y + Math.floor(r.height / 2) });

function crop(decoded, r) {
  if (r.x < 0 || r.y < 0 || r.x + r.width > decoded.width || r.y + r.height > decoded.height || r.width < 1 || r.height < 1) {
    fail(`crop ${JSON.stringify(r)} outside the ${decoded.width}x${decoded.height} render`);
  }
  const out = new PNG({ width: r.width, height: r.height });
  for (let y = 0; y < r.height; y += 1) {
    const src = ((r.y + y) * decoded.width + r.x) * 4;
    decoded.data.copy(out.data, y * r.width * 4, src, src + r.width * 4);
  }
  return PNG.sync.write(out);
}

/** The search region the helper uses (index.js resolveRegion/normalizeRegionRect). */
function searchRegion(options, viewport) {
  if (options.fullPage) return { x: 0, y: 0, width: viewport.width, height: viewport.height };
  const r = options.region || {
    x: Math.round(viewport.width * 0.1), y: Math.round(viewport.height * 0.14),
    width: Math.round(viewport.width * 0.8), height: Math.round(viewport.height * 0.72),
  };
  const x = Math.max(0, Math.min(viewport.width - 1, Math.round(r.x)));
  const y = Math.max(0, Math.min(viewport.height - 1, Math.round(r.y)));
  return { x, y, width: Math.max(0, Math.min(Math.round(r.width), viewport.width - x)),
    height: Math.max(0, Math.min(Math.round(r.height), viewport.height - y)) };
}

const inside = (r, region) => r.x >= region.x && r.y >= region.y
  && r.x + r.width <= region.x + region.width && r.y + r.height <= region.y + region.height;

// ---------------------------------------------------------------------------
// Cases
// ---------------------------------------------------------------------------

function transparentPng() {
  const png = new PNG({ width: 40, height: 20 });
  png.data.fill(0);
  return PNG.sync.write(png);
}

function buildCase(c, renders) {
  const own = scenarioOf(c);
  const shotKey = renderKey(own.id, c.shot);
  const shot = renders.get(shotKey);
  const t = c.template;
  const options = JSON.parse(JSON.stringify(c.options || {}));
  let templatePng;
  let templateRect = null;
  let templateRender = null;

  if (t.special === 'transparent') {
    templatePng = transparentPng();
  } else if (t.special === 'unreadable') {
    templatePng = Buffer.from('This file is not a PNG image; the helper must refuse it.\n');
  } else {
    const tScenario = scenarioById.get(t.scenario || own.id);
    const tVariant = t.variant || 'base';
    templateRender = renders.get(renderKey(tScenario.id, tVariant));
    if (t.sel) {
      templateRect = templateRender.boxes.get(selectorKey(t));
    } else {
      templateRect = mapRect(t.rect, renders.get(renderKey(tScenario.id, 'base')), templateRender, 'a');
    }
    templatePng = crop(templateRender.decoded, templateRect);
  }

  let expected;
  if (c.lane === 'found') {
    let target;
    if (own.family === 'ui') {
      target = shot.boxes.get(selectorKey(c.target && c.target.sel ? c.target : t));
    } else if (c.target && c.target.rescan) {
      target = RESCAN[c.target.rescan];
      if (!target) fail(`case ${c.id}: run generate/calibrate-rescan.mjs first (RESCAN.${c.target.rescan} is empty)`);
    } else {
      target = mapRect(t.rect, renders.get(renderKey(own.id, 'base')), shot, (c.target && c.target.img) || 'a');
    }
    if (c.regionAround !== undefined) {
      const pad = c.regionAround;
      const x = Math.max(0, target.x - pad);
      const y = Math.max(0, target.y - pad);
      options.region = { x, y, width: Math.min(shot.viewport.width - x, target.width + 2 * pad),
        height: Math.min(shot.viewport.height - y, target.height + 2 * pad) };
    }
    let point = centre(target);
    if (c.clickTarget) {
      const inShot = shot.boxes.get(selectorKey(c.clickTarget));
      const inTemplate = templateRender.boxes.get(selectorKey(c.clickTarget));
      point = centre(inShot);
      const tc = centre(inTemplate);
      options.clickOffset = { x: tc.x - templateRect.x, y: tc.y - templateRect.y };
      // the helper adds the offset to the match position: both renders must agree
      if (target.x + options.clickOffset.x !== point.x || target.y + options.clickOffset.y !== point.y) {
        fail(`case ${c.id}: click offset differs between template and shot render`);
      }
    }
    if (!inside(target, searchRegion(options, shot.viewport))) {
      fail(`case ${c.id}: target ${JSON.stringify(target)} is outside the search region`);
    }
    const scale = Number((VARIANTS[c.shot].scale / VARIANTS[(t && t.variant) || 'base'].scale).toFixed(4));
    const allowed = options.scales || DEFAULT_SCALES;
    if (!allowed.some((s) => Math.abs(s - scale) <= SCALE_TOLERANCE)) {
      fail(`case ${c.id}: expected scale ${scale} is not reachable with scales ${JSON.stringify(allowed)}`);
    }
    expected = { clickPoint: point, scale };
  } else if (c.lane === 'absent') {
    expected = { reason: 'not-found' };
  } else if (c.lane === 'ambiguous') {
    expected = { reason: 'ambiguous' };
    if (own.family === 'photo' && c.shot === 'twin') {
      const region = searchRegion(options, shot.viewport);
      for (const img of ['a', 'b']) {
        const r = mapRect(t.rect, renders.get(renderKey(own.id, 'base')), shot, img);
        if (!inside(r, region)) fail(`case ${c.id}: copy #${img} ${JSON.stringify(r)} outside the search region`);
      }
    }
  } else if (c.lane === 'invalid') {
    expected = { reason: c.expectedReason };
  }

  const templatePath = `templates/${c.id}.png`;
  const screenshotPath = `images/${shotKey}.png`;
  return {
    files: { [templatePath]: templatePng },
    entry: {
      id: c.id,
      scenario: own.id,
      lane: c.lane,
      caseTypes: c.caseTypes,
      screenshot: { path: screenshotPath, sha256: sha256(shot.png), width: shot.decoded.width, height: shot.decoded.height },
      template: { path: templatePath, sha256: sha256(templatePng) },
      options,
      expected,
      feature: null,
    },
  };
}

function scenarioEntry(s) {
  const entry = {
    id: s.id, split: s.split, source: s.source, provenance: s.provenance, license: s.license, family: s.family,
    origin: s.origin ? { ...s.origin } : null,
    sha256: sha256(fs.readFileSync(path.join(repoRoot, s.source))),
  };
  if (entry.origin && entry.origin.file) {
    entry.origin.sha256 = sha256(fs.readFileSync(path.join(corpusDir, entry.origin.file)));
  }
  return entry;
}

// ---------------------------------------------------------------------------
// Main
// ---------------------------------------------------------------------------

async function main(argv) {
  const existing = fs.existsSync(manifestPath) ? JSON.parse(fs.readFileSync(manifestPath, 'utf8')) : null;
  // Frozen: the manifest's own frozenAt, or a frozen gate that recorded its hash.
  const gateFile = path.join(path.dirname(manifestPath), '..', 'gate', 'gate.json');
  const gate = fs.existsSync(gateFile) ? JSON.parse(fs.readFileSync(gateFile, 'utf8')) : null;
  const gateFrozen = Boolean(gate && gate.frozenAt && gate.corpus && gate.corpus.manifestSha256);
  const verifyOnly = argv.includes('--verify') || Boolean(existing && existing.frozenAt) || gateFrozen;
  const browser = await chromium.launch();
  try {
    if (verifyOnly) {
      if (!existing) fail('no manifest to verify');
      return await verify(browser, existing);
    }
    const plan = planRenders();
    const renders = new Map();
    for (const [key, item] of plan) {
      renders.set(key, await render(browser, item));
    }
    const files = {};
    const cases = [];
    const usedScenarios = new Set();
    for (const c of CASES) {
      const built = buildCase(c, renders);
      Object.assign(files, built.files);
      files[built.entry.screenshot.path] = renders.get(path.basename(built.entry.screenshot.path, '.png')).png;
      cases.push(built.entry);
      usedScenarios.add(built.entry.scenario);
    }
    for (const dir of ['images', 'templates']) {
      for (const f of fs.readdirSync(path.join(corpusDir, dir))) {
        if (f.endsWith('.png')) fs.rmSync(path.join(corpusDir, dir, f));
      }
    }
    for (const [rel, buf] of Object.entries(files)) {
      fs.writeFileSync(path.join(corpusDir, rel), buf);
    }
    const manifest = {
      schema: 'cep-vision-corpus/1',
      version: CORPUS_VERSION,
      frozenAt: null,
      render: { deviceScaleFactor: 1, browser: 'chromium' },
      scenarios: SCENARIOS.filter((s) => usedScenarios.has(s.id)).map(scenarioEntry),
      cases,
    };
    fs.writeFileSync(manifestPath, `${JSON.stringify(manifest, null, 2)}\n`);
    console.log(`generate: ${cases.length} cases, ${renders.size} renders, manifest ${CORPUS_VERSION} written`);
    return 0;
  } finally {
    await browser.close();
  }
}

/** Frozen corpus: render the screenshots again and compare them with the manifest. */
async function verify(browser, manifest) {
  const byPath = new Map();
  for (const c of manifest.cases) {
    byPath.set(c.screenshot.path, c.screenshot.sha256);
  }
  let mismatches = 0;
  for (const [rel, expectedSha] of byPath) {
    const key = path.basename(rel, '.png');
    const [scenario, variant] = key.split('--');
    const r = await render(browser, { scenario, variant, selectors: new Map() });
    const actual = sha256(r.png);
    if (actual !== expectedSha) {
      console.error(`hash mismatch: ${rel}`);
      mismatches += 1;
    } else if (!fs.existsSync(path.join(corpusDir, rel))) {
      fs.writeFileSync(path.join(corpusDir, rel), r.png);
    }
  }
  console.log(`generate --verify: ${byPath.size} screenshots, ${mismatches} mismatch(es)`);
  return mismatches === 0 ? 0 : 1;
}

process.exitCode = await main(process.argv.slice(2));
