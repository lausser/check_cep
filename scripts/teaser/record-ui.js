#!/usr/bin/env node
/**
 * record-ui.js — records the Thruk / report-viewer / Playwright-report scenes
 * of the monitoring teaser (spec 027). Runs inside the check_cep image with
 * --network container:<site>; called by scripts/generate-teaser.sh.
 *
 *   record-ui.js services --base URL --out DIR --host H --service S --script FILE
 *   record-ui.js history  --base URL --out DIR --host H --service S --incident-ts TS
 *
 * Elements are found by visible text/role only; a missing element throws and
 * the process exits non-zero (the generator then aborts, nothing is published).
 * Every page it shows is saved as text in DIR/texts for the publishability scan.
 */
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

const VIEW = { width: 800, height: 450 };
const THRUK_USER = 'omdadmin';
const THRUK_PASSWORD = 'omd';

function parseArgs(argv) {
  const [phase, ...rest] = argv;
  const args = { phase };
  for (let i = 0; i < rest.length; i += 2) {
    const key = rest[i];
    if (!key.startsWith('--') || rest[i + 1] === undefined) {
      throw new Error(`bad argument: ${key}`);
    }
    args[key.slice(2)] = rest[i + 1];
  }
  for (const need of ['base', 'out', 'host', 'service']) {
    if (!args[need]) throw new Error(`missing --${need}`);
  }
  return args;
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

let snapCount = 0;
let textsDir = '';

/** Save the visible text, title and link targets of the page for the text scan. */
async function snap(page, scene) {
  const data = await page.evaluate(() => ({
    title: document.title,
    text: document.body ? document.body.innerText : '',
    links: Array.from(document.querySelectorAll('a[href]')).map((a) => a.getAttribute('href')),
  }));
  snapCount += 1;
  fs.writeFileSync(
    path.join(textsDir, `${scene}-${snapCount}.txt`),
    `${data.title}\n${data.text}\n${data.links.join('\n')}\n`,
  );
}

/** A locator that must resolve to something visible, otherwise abort with a clear message. */
async function need(locator, what, timeout = 15000) {
  try {
    await locator.first().waitFor({ state: 'visible', timeout });
  } catch (e) {
    throw new Error(`element not found: ${what}`);
  }
  return locator.first();
}

/**
 * Highlight box around an element, drawn as a fixed overlay on <html> from the
 * element's on-screen box. (check-cep-vision's highlightLocator draws inside
 * <body>, which is off and half cut at the zoomed scale.)
 */
async function mark(page, locator, ms = 1200) {
  const box = await locator.boundingBox();
  if (!box) throw new Error('element not found: highlight target has no box');
  await page.evaluate(({ box, ms }) => {
    const el = document.createElement('div');
    el.style.cssText = `position:fixed;left:${box.x - 3}px;top:${box.y - 3}px;width:${box.width + 6}px;
      height:${box.height + 6}px;box-sizing:border-box;border:3px solid #ffb300;border-radius:4px;
      background:rgba(255,193,7,0.22);box-shadow:0 0 10px 2px rgba(255,179,0,0.7);
      z-index:2147483645;pointer-events:none;`;
    document.documentElement.appendChild(el);
    setTimeout(() => el.remove(), ms);
  }, { box, ms });
  await sleep(ms);
}

async function loginAndStorage(browser, base) {
  const ctx = await browser.newContext({ viewport: VIEW, deviceScaleFactor: 1, ignoreHTTPSErrors: true });
  const page = await ctx.newPage();
  await page.goto(`${base}/thruk/cgi-bin/login.cgi`);
  await page.locator('input[name="login"]').fill(THRUK_USER);
  await page.locator('input[name="password"]').fill(THRUK_PASSWORD);
  await page.locator('button[type="submit"], input[type="submit"]').first().click();
  await page.waitForURL((u) => !u.pathname.endsWith('login.cgi'), { timeout: 20000 });
  const state = await ctx.storageState();
  state.cookies = state.cookies.filter((c) => c.name !== 'thruk_message');
  await ctx.close();
  return state;
}

async function recordedContext(browser, state, out, name) {
  const dir = path.join(out, `video-${name}`);
  fs.mkdirSync(dir, { recursive: true });
  const ctx = await browser.newContext({
    viewport: VIEW,
    deviceScaleFactor: 1,
    storageState: state,
    ignoreHTTPSErrors: true,
    recordVideo: { dir, size: VIEW },
  });
  const page = await ctx.newPage();
  return { ctx, page, dir };
}

async function finishVideo(rec, out, target) {
  const video = rec.page.video();
  await rec.ctx.close();
  fs.renameSync(await video.path(), path.join(out, target));
  fs.rmSync(rec.dir, { recursive: true, force: true });
}

/** At 800 px the Status Information column (with the Report/History links) is cut off:
 *  hide the Last Check, Duration and Attempt columns of the service table. */
async function fitColumns(page) {
  await page.addStyleTag({ content:
    'table.mainTable th:nth-child(n+4):nth-child(-n+6), table.mainTable td:nth-child(n+4):nth-child(-n+6){display:none}' });
}

function groupUrl(base) {
  return `${base}/thruk/cgi-bin/status.cgi?servicegroup=e2e&style=detail`;
}

/** Row of the service in the servicegroup table. */
function serviceRow(page, service) {
  return page.locator('tr', { has: page.getByRole('link', { name: service, exact: true }) });
}

/**
 * CSS zoom (transform transition on <body>, text stays sharp) onto the stretch
 * between two elements of one row, e.g. service name -> History link. The scale
 * is limited so the whole stretch stays inside the frame, and the stretch is
 * centred horizontally; a plain zoom around the page centre cut off the links.
 */
async function zoomSpan(page, fromLoc, toLoc, maxScale = 1.6, ms = 1500) {
  const a = await fromLoc.boundingBox();
  const b = await toLoc.boundingBox();
  if (!a || !b) throw new Error('element not found: zoom target has no box');
  await page.evaluate(({ a, b, maxScale, ms }) => {
    const left = Math.min(a.x, b.x);
    const right = Math.max(a.x + a.width, b.x + b.width);
    const scale = Math.max(1, Math.min(maxScale, (window.innerWidth - 60) / (right - left)));
    const cx = (left + right) / 2;
    const cy = a.y + a.height / 2;
    const body = document.body;
    const r = body.getBoundingClientRect();
    body.style.transformOrigin = `${cx - r.left}px ${cy - r.top}px`;
    body.style.transition = `transform ${ms}ms ease-in-out`;
    body.style.transform = `translate(${window.innerWidth / 2 - cx}px, 0) scale(${scale})`;
  }, { a, b, maxScale, ms });
  await sleep(ms + 200);
}

// ---- visible mouse pointer (Playwright videos do not show the real one) -----------
let pointer = { x: 760, y: 430 };

async function installPointer(page) {
  await page.evaluate(({ x, y }) => {
    if (document.getElementById('cep-pointer')) return;
    const el = document.createElement('div');
    el.id = 'cep-pointer';
    el.style.cssText = `position:fixed;left:${x}px;top:${y}px;width:26px;height:26px;z-index:2147483647;
      pointer-events:none;transition:left 1s ease-in-out, top 1s ease-in-out;`;
    el.innerHTML = '<svg width="26" height="26" viewBox="0 0 24 24"><path d="M3 2 L3 19 L8 14.5 L11.5 22 L14.5 20.5 L11 13.5 L18 13.5 Z" ' +
      'fill="#111" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></svg>';
    // appended to <html>, not <body>, so the body zoom does not scale or move it
    document.documentElement.appendChild(el);
  }, pointer);
}

/** Glide the pointer onto the element and show a click ripple there. */
async function pointerClickOn(page, locator) {
  await installPointer(page);
  const box = await locator.boundingBox();
  if (!box) throw new Error('element not found: pointer target has no box');
  pointer = { x: Math.round(box.x + box.width / 2), y: Math.round(box.y + box.height / 2) };
  await page.evaluate(({ x, y }) => {
    const el = document.getElementById('cep-pointer');
    el.style.left = `${x - 4}px`;
    el.style.top = `${y - 3}px`;
  }, pointer);
  await sleep(1200);
  await page.evaluate(({ x, y }) => {
    const ring = document.createElement('div');
    ring.style.cssText = `position:fixed;left:${x - 18}px;top:${y - 18}px;width:36px;height:36px;border-radius:50%;
      border:3px solid #e53935;z-index:2147483646;pointer-events:none;opacity:1;
      transition:transform 500ms ease-out, opacity 500ms ease-out;`;
    document.documentElement.appendChild(ring);
    requestAnimationFrame(() => { ring.style.transform = 'scale(1.8)'; ring.style.opacity = '0'; });
  }, pointer);
  await sleep(450);
}

async function phaseServices(browser, state, args) {
  textsDir = path.join(args.out, 'texts');
  fs.mkdirSync(textsDir, { recursive: true });

  const rec = await recordedContext(browser, state, args.out, 'services');
  const { page } = rec;
  await page.goto(groupUrl(args.base));
  await fitColumns(page);
  await snap(page, 'services');
  const row = await need(serviceRow(page, args.service), `row of ${args.service}`);
  const critical = row.getByText('CRITICAL', { exact: true });
  await need(critical, `CRITICAL state of ${args.service}`);
  await sleep(1500);
  await snap(page, 'services');
  await mark(page, row, 1500);
  await zoomSpan(page, row.getByRole('link', { name: args.service, exact: true }),
    row.getByRole('link', { name: 'History', exact: true }), 1.6, 1500);
  await sleep(1500);
  await finishVideo(rec, args.out, 'services.webm');

  // The test script glimpse: lines of the deployed test, 3 s.
  if (args.script) {
    const lines = fs.readFileSync(args.script, 'utf8').split('\n').filter(Boolean);
    const html = lines.map((l) => {
      const [n, ...rest] = l.split('\t');
      const code = rest.join('\t').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
      return `<div><span class="n">${n}</span>${code}</div>`;
    }).join('');
    const rec2 = await recordedContext(browser, state, args.out, 'script');
    await rec2.page.setContent(`<!doctype html><html><body style="margin:0;background:#1e1e2e;color:#cdd6f4;
      font-family:monospace;font-size:17px;line-height:30px;padding:30px 14px;overflow:hidden">` +
      `<div style="color:#89b4fa;margin-bottom:16px;white-space:normal">cloudops-portal / ${args.service}.test.ts</div>` +
      `<div style="white-space:pre">${html}</div>` +
      '<style>.n{color:#6c7086;display:inline-block;width:40px}</style></body></html>');
    await sleep(3000);
    await finishVideo(rec2, args.out, 'script.webm');
  }
}

async function phaseHistory(browser, state, args) {
  if (!args['incident-ts']) throw new Error('missing --incident-ts');
  textsDir = path.join(args.out, 'texts');
  fs.mkdirSync(textsDir, { recursive: true });

  const rec = await recordedContext(browser, state, args.out, 'history');
  const { page } = rec;
  const t0 = Date.now();
  await page.goto(groupUrl(args.base));
  await fitColumns(page);
  await snap(page, 'history');
  const row = await need(serviceRow(page, args.service), `row of ${args.service}`);
  await need(row.getByText('OK', { exact: true }), `OK state of ${args.service}`);
  // The service is green again: let the viewer take that in before anything moves.
  await sleep(2500);
  await mark(page, row, 1800);
  const historyLink = await need(row.getByRole('link', { name: 'History', exact: true }), 'History link');
  await zoomSpan(page, row.getByRole('link', { name: args.service, exact: true }), historyLink, 1.6, 1500);
  await sleep(1000);
  await mark(page, historyLink, 2000);
  await snap(page, 'history');
  await pointerClickOn(page, historyLink);
  await Promise.all([page.waitForLoadState('load'), historyLink.click()]);

  // A page the viewer has not seen before: single out its title.
  await snap(page, 'history');
  const title = await need(page.getByText(/^Report history:/), 'title of the report history page');
  await sleep(800);
  await mark(page, title, 3000);
  await sleep(800);
  const rows = page.locator('tr', { has: page.getByRole('link', { name: 'Report', exact: true }) });
  await need(rows, 'run history rows');
  const count = await rows.count();
  if (count < 5) throw new Error(`run history has ${count} rows, expected at least 5`);
  const newest = rows.first();
  if ((await newest.innerText()).indexOf('OK') === -1) throw new Error('newest history row is not OK');

  const incident = page.locator('tr', {
    has: page.locator(`a[href*="/${args['incident-ts']}/"]`),
  });
  const incidentRow = await need(incident, `history row of run ${args['incident-ts']}`);
  if ((await incidentRow.innerText()).indexOf('CRITICAL') === -1) {
    throw new Error(`history row of run ${args['incident-ts']} is not CRITICAL`);
  }
  await incidentRow.scrollIntoViewIfNeeded();
  const reportLink = incidentRow.locator(`a[href*="/${args['incident-ts']}/"]`, { hasText: 'Report' }).first();
  await need(reportLink, 'Report link of the incident run');
  const href = await reportLink.getAttribute('href');
  const opened = (href.match(/\/(\d{9,})\//) || [])[1];
  await mark(page, incidentRow, 2200);
  await mark(page, reportLink, 2000);
  await snap(page, 'history');
  await pointerClickOn(page, reportLink);
  const reportClickMs = Date.now() - t0;
  await Promise.all([page.waitForLoadState('load'), reportLink.click()]);

  // Playwright report: open the failed test, expand the error, show the screenshot.
  await snap(page, 'report');
  const failed = await need(page.getByText('operator signs in to the portal').first(), 'failed test in the report');
  await pointerClickOn(page, failed);
  await failed.click();
  await page.waitForLoadState('load');
  await snap(page, 'report');
  await need(page.getByText('Invalid credentials').first(), 'error text of the failed run');
  await sleep(1500);
  const shot = await need(page.locator('img'), 'failure screenshot in the report');
  await shot.scrollIntoViewIfNeeded();
  await sleep(2500);
  await snap(page, 'report');
  await finishVideo(rec, args.out, 'history-report.webm');
  fs.writeFileSync(
    path.join(args.out, 'marks.json'),
    JSON.stringify({ report_click_ms: reportClickMs, opened_ts: opened }) + '\n',
  );
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const browser = await chromium.launch();
  try {
    const state = await loginAndStorage(browser, args.base);
    if (args.phase === 'services') await phaseServices(browser, state, args);
    else if (args.phase === 'history') await phaseHistory(browser, state, args);
    else throw new Error(`unknown phase: ${args.phase}`);
  } finally {
    await browser.close();
  }
}

main().catch((e) => {
  console.error(`ERROR: record-ui: ${e.message}`);
  process.exit(1);
});
