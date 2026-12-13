/**
 * Vision benchmark round (spec 032, contracts/bench-cli.md "Harness behaviour").
 *
 * One check_cep run = one round for one engine: the cold probe case first (the
 * first match in this fresh container), then every corpus case in the round's
 * seeded order, each with `warmupPerCase` unmeasured and
 * `measuredPerCasePerRound` measured calls of the public
 * `vision.locateByImage(page, template, options)`. Results and timings go to
 * /home/pwuser/results/vision-bench/round.json (harness/ROUND-FORMAT.md).
 *
 * The test passes whenever the round completed: matching quality is judged by
 * the gate, not by Playwright.
 */
import { test } from '@playwright/test';
import { vision } from 'check-cep-vision';
import * as fs from 'node:fs';
import * as path from 'node:path';
import { caseOrder } from './classify.mjs';

// Benchmark-only timing hook (contracts/engine-adapter.md); not public API.
// eslint-disable-next-line @typescript-eslint/no-var-requires
const timing = require('check-cep-vision/engine/timing');

const ROOT = __dirname;   // both test layers merge at the root of /home/pwuser/tests
const OUT_DIR = '/home/pwuser/results/vision-bench';

function requiredEnv(name: string): string {
  const value = process.env[name];
  if (value === undefined || value === '') {
    throw new Error(`vision bench: ${name} is not set (run-bench.sh passes it with --environ)`);
  }
  return value;
}

type Sample = {
  caseId: string; rep: number; measured: boolean; reason: string | null;
  bestCandidate: { x: number; y: number; width: number; height: number; scale: number } | null;
  totalMs: number; captureMs: number;
  error: { kind: 'timeout' | 'crash' | 'unsupported'; message: string } | null;
};

test('vision bench round', async ({ page }) => {
  const engineId = requiredEnv('VISION_BENCH_ENGINE');
  const round = Number(requiredEnv('VISION_BENCH_ROUND'));
  const seed = Number(requiredEnv('VISION_BENCH_SEED'));
  const budgetS = Number(requiredEnv('VISION_BENCH_BUDGET_S'));
  const skipFeatureCases = requiredEnv('VISION_BENCH_SKIP_FEATURE_CASES') === '1';
  test.setTimeout((budgetS - 15) * 1000);

  const manifest = JSON.parse(fs.readFileSync(path.join(ROOT, 'manifest.json'), 'utf8'));
  const { protocol } = JSON.parse(fs.readFileSync(path.join(ROOT, 'gate-protocol.json'), 'utf8'));
  const cases = manifest.cases.filter((c: any) => !(skipFeatureCases && c.feature));
  const byId = new Map<string, any>(cases.map((c: any) => [c.id, c]));
  const order: string[] = caseOrder([...byId.keys()], seed, round);
  const callsPerCase = protocol.warmupPerCase + protocol.measuredPerCasePerRound;

  async function show(c: any) {
    const png = fs.readFileSync(path.join(ROOT, c.screenshot.path)).toString('base64');
    await page.setViewportSize({ width: c.screenshot.width, height: c.screenshot.height });
    await page.setContent(`<!doctype html><html><body style="margin:0;overflow:hidden">`
      + `<img id="shot" style="display:block" src="data:image/png;base64,${png}"></body></html>`);
    await page.locator('#shot').evaluate((img: HTMLImageElement) => img.decode());
  }

  async function call(c: any, rep: number, measured: boolean): Promise<Sample> {
    timing.take();
    let result: any = null;
    let error: Sample['error'] = null;
    const started = performance.now();
    try {
      result = await vision.locateByImage(page, path.join(ROOT, c.template.path), c.options);
    } catch (e: any) {
      const message = String(e && e.message ? e.message : e);
      error = { kind: /unsupported/i.test(message) ? 'unsupported' : 'crash', message };
    }
    const fallbackMs = performance.now() - started;
    const t = timing.take();
    const totalMs = t.totalMs.length ? t.totalMs[t.totalMs.length - 1] : fallbackMs;
    const captureMs = t.captureMs.length ? t.captureMs[t.captureMs.length - 1] : 0;
    if (!error && totalMs > protocol.caseTimeLimitMs) {
      error = { kind: 'timeout', message: `call took ${totalMs.toFixed(0)} ms > ${protocol.caseTimeLimitMs} ms` };
    }
    const b = result && result.bestCandidate;
    return {
      caseId: c.id, rep, measured,
      reason: result ? result.reason : null,
      bestCandidate: b ? { x: b.x, y: b.y, width: b.width, height: b.height, scale: b.scale } : null,
      totalMs, captureMs, error,
    };
  }

  // Cold probe: the first match of this process.
  const probe = byId.get(protocol.coldProbeCase);
  if (!probe) throw new Error(`vision bench: cold probe case ${protocol.coldProbeCase} is not in the corpus`);
  await show(probe);
  const coldSample = await call(probe, 0, false);
  if (coldSample.error && coldSample.error.kind !== 'timeout') {
    throw new Error(`vision bench: cold probe failed: ${coldSample.error.message}`);
  }

  const samples: Sample[] = [];
  let afterFirstRep = 0;
  let afterLastRep = 0;
  for (const id of order) {
    const c = byId.get(id);
    await show(c);
    for (let rep = 0; rep < callsPerCase; rep += 1) {
      const measured = rep >= protocol.warmupPerCase;
      samples.push(await call(c, rep, measured));
      if (measured) {
        afterLastRep = process.memoryUsage().rss;
        if (!afterFirstRep) afterFirstRep = afterLastRep;
      }
    }
  }

  const roundFile = {
    schema: 'cep-vision-round/1',
    engineId, round, seed, caseOrder: order, skipFeatureCases,
    cold: { caseId: probe.id, totalMs: coldSample.totalMs, captureMs: coldSample.captureMs },
    samples,
    rss: { afterFirstRep, afterLastRep, maxRss: process.resourceUsage().maxRSS * 1024 },
  };
  fs.mkdirSync(OUT_DIR, { recursive: true });
  fs.writeFileSync(path.join(OUT_DIR, 'round.json'), JSON.stringify(roundFile));
});
