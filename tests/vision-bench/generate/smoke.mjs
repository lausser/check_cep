// Smoke check of one engine build (spec 032, T035, research.md R2).
//
// Runs inside the bench image of the engine, offline (`make vision-smoke
// ENGINE=<id>` uses --network=none). It loads the active adapter exactly as
// check-cep-vision does, finds out how it initialises, runs one
// matchTemplateGray on a committed corpus pair and checks the peak, checks
// the licence files of the package and its dependencies, and writes the
// Engine.smoke record (data-model.md) to
// maintainer/benchmarks/vision/reports/<engine>/smoke.json, which
// run-bench.sh merges into the run copy of engines.json.
//
// Usage: node smoke.mjs <engine-id>      exit 0 pass, 1 fail
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

const BENCH = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const HOME = '/home/pwuser';
const SMOKE_CASE = 'ui-toolbar-01';
const PEAK_TOLERANCE_PX = 1;
const PEAK_MIN_SCORE = 0.9;

const requireFromHome = createRequire(path.join(HOME, 'package.json'));

function licenseFilesOf(packageName, seen = new Set()) {
  if (seen.has(packageName)) {
    return [];
  }
  seen.add(packageName);
  let pkgJson;
  try {
    pkgJson = requireFromHome.resolve(`${packageName}/package.json`);
  } catch {
    return [{ package: packageName, files: [] }];
  }
  const dir = path.dirname(pkgJson);
  const files = fs.readdirSync(dir).filter((f) => /^(licen[cs]e|copying|notice)/i.test(f));
  const deps = Object.keys(JSON.parse(fs.readFileSync(pkgJson, 'utf8')).dependencies || {});
  return [{ package: packageName, files }, ...deps.flatMap((d) => licenseFilesOf(d, seen))];
}

function peakOf(map) {
  let best = -Infinity;
  let at = { x: -1, y: -1 };
  for (let y = 0; y < map.rows; y += 1) {
    for (let x = 0; x < map.cols; x += 1) {
      const v = map.data[y * map.cols + x];
      if (v > best) {
        best = v;
        at = { x, y };
      }
    }
  }
  return { ...at, score: best };
}

async function main() {
  const engineId = process.argv[2];
  const { engines } = JSON.parse(fs.readFileSync(path.join(BENCH, 'engines.json'), 'utf8'));
  const def = engines.find((e) => e.id === engineId);
  if (!def) {
    console.error(`smoke: unknown engine id ${engineId}`);
    return 1;
  }
  const notes = [];
  const smoke = { status: 'fail', matchTemplate: false, init: null, offline: false, licenseFiles: [], notes: '' };

  const interfaces = Object.keys(os.networkInterfaces()).filter((n) => n !== 'lo');
  smoke.offline = interfaces.length === 0;
  if (!smoke.offline) {
    notes.push(`network interfaces present: ${interfaces.join(', ')} (run with --network=none)`);
  }

  const { PNG } = requireFromHome('pngjs');
  const manifest = JSON.parse(fs.readFileSync(path.join(BENCH, 'corpus', 'manifest.json'), 'utf8'));
  const c = manifest.cases.find((x) => x.id === SMOKE_CASE);
  const source = PNG.sync.read(fs.readFileSync(path.join(BENCH, 'corpus', c.screenshot.path)));
  const template = PNG.sync.read(fs.readFileSync(path.join(BENCH, 'corpus', c.template.path)));

  let engine;
  try {
    engine = requireFromHome('check-cep-vision/engine');
  } catch (error) {
    notes.push(`load failed: ${error.message}`);
  }
  if (engine) {
    // Init mode: a build that can match right after require() is sync.
    try {
      engine.matchTemplateGray(source, template).dispose();
      smoke.init = 'sync';
    } catch {
      smoke.init = 'async';
    }
    try {
      await engine.ready();
      const map = engine.matchTemplateGray(source, template);
      let peak;
      try {
        peak = peakOf(map);
      } finally {
        map.dispose();
      }
      const expected = {
        x: c.expected.clickPoint.x - Math.floor(template.width / 2),
        y: c.expected.clickPoint.y - Math.floor(template.height / 2),
      };
      const ok = Math.abs(peak.x - expected.x) <= PEAK_TOLERANCE_PX
        && Math.abs(peak.y - expected.y) <= PEAK_TOLERANCE_PX
        && peak.score >= PEAK_MIN_SCORE;
      smoke.matchTemplate = ok;
      notes.push(`${engine.id}: ${SMOKE_CASE} peak (${peak.x},${peak.y}) score ${peak.score.toFixed(4)}, `
        + `expected (${expected.x},${expected.y})`);
    } catch (error) {
      notes.push(`match failed: ${error.message}`);
    }
  }

  smoke.licenseFiles = licenseFilesOf(def.package);
  const unlicensed = smoke.licenseFiles.filter((l) => l.files.length === 0).map((l) => l.package);
  if (unlicensed.length > 0) {
    notes.push(`no licence file: ${unlicensed.join(', ')}`);
  }

  smoke.status = smoke.matchTemplate && smoke.offline && smoke.init !== null && unlicensed.length === 0
    ? 'pass' : 'fail';
  smoke.notes = notes.join('; ');
  smoke.checkedAt = new Date().toISOString();

  const outDir = path.join(BENCH, '..', '..', 'maintainer', 'benchmarks', 'vision', 'reports', engineId);
  fs.mkdirSync(outDir, { recursive: true });
  fs.writeFileSync(path.join(outDir, 'smoke.json'), `${JSON.stringify(smoke, null, 2)}\n`);
  console.log(`smoke ${engineId}: ${smoke.status} (init ${smoke.init}; ${smoke.notes})`);
  return smoke.status === 'pass' ? 0 : 1;
}

main().then((code) => process.exit(code), (error) => {
  console.error(`smoke: ${error.stack || error}`);
  process.exit(1);
});
