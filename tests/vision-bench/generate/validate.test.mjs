// node --test: manifest validator, projection hash, v2-extends check (spec 032, T013).
import test from 'node:test';
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {
  validateManifest, projectionSha256, checkExtends, REQUIRED_CASE_TYPES, INVALID_REASONS,
} from './validate.mjs';

// A PNG signature plus an IHDR chunk is all the validator reads for the size.
function fakePng(width, height, salt) {
  const buf = Buffer.alloc(40);
  Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]).copy(buf, 0);
  buf.writeUInt32BE(13, 8);
  buf.write('IHDR', 12, 'latin1');
  buf.writeUInt32BE(width, 16);
  buf.writeUInt32BE(height, 20);
  buf.write(String(salt), 30, 'latin1');
  return buf;
}
const sha = (buf) => crypto.createHash('sha256').update(buf).digest('hex');

function writeFile(dir, rel, buf) {
  fs.mkdirSync(path.dirname(path.join(dir, rel)), { recursive: true });
  fs.writeFileSync(path.join(dir, rel), buf);
  return sha(buf);
}

const EXPECTED = {
  found: { clickPoint: { x: 10, y: 10 }, scale: 1 },
  absent: { reason: 'not-found' },
  ambiguous: { reason: 'ambiguous' },
};
const LANE_CYCLE = ['found', 'absent', 'ambiguous', 'invalid'];

/** A complete corpus: 40 dev cases, 16 held-out (4 per lane) → 28.6 % held-out. */
function makeCorpus() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'vbench-'));
  const scenarios = [
    { id: 'ui', split: 'dev', source: 'scenarios/ui.html', provenance: 'project-own page', license: 'project-own', family: 'ui', origin: null },
    { id: 'ho', split: 'heldout', source: 'scenarios/ho.html', provenance: 'project-own page', license: 'project-own', family: 'ui', origin: null },
  ];
  const cases = [];
  let invalidIndex = 0;
  const add = (scenario, n, lane, caseTypes) => {
    const id = `${scenario}-${String(n).padStart(2, '0')}`;
    const shot = `images/${id}.png`;
    const tpl = `templates/${id}.png`;
    const expected = lane === 'invalid' ? { reason: INVALID_REASONS[invalidIndex++ % INVALID_REASONS.length] } : EXPECTED[lane];
    cases.push({
      id, scenario, lane, caseTypes,
      screenshot: { path: shot, sha256: writeFile(dir, shot, fakePng(64, 48, id)), width: 64, height: 48 },
      template: { path: tpl, sha256: writeFile(dir, tpl, fakePng(8, 8, id)) },
      options: {}, expected, feature: null,
    });
  };
  for (let i = 1; i <= 40; i += 1) {
    add('ui', i, LANE_CYCLE[(i - 1) % 4], i <= REQUIRED_CASE_TYPES.length ? [REQUIRED_CASE_TYPES[i - 1]] : []);
  }
  for (let i = 1; i <= 16; i += 1) {
    add('ho', i, LANE_CYCLE[(i - 1) % 4], []);
  }
  return { dir, manifest: { schema: 'cep-vision-corpus/1', version: '1.0.0', frozenAt: null,
    render: { deviceScaleFactor: 1, browser: 'chromium' }, scenarios, cases } };
}

const clone = (x) => JSON.parse(JSON.stringify(x));
const run = (m, dir, opts = {}) => validateManifest(m, dir, { checkHashes: true, requireCoverage: true, ...opts });
function expectError(m, dir, pattern, opts) {
  const r = run(m, dir, opts);
  assert.equal(r.ok, false, `expected an error matching ${pattern}`);
  assert.ok(r.errors.some((e) => pattern.test(e)), `no error matches ${pattern}: ${r.errors.join(' | ')}`);
}

test('the contract example is accepted (no hashes, no coverage)', () => {
  const example = {
    schema: 'cep-vision-corpus/1', version: '1.0.0', frozenAt: null,
    render: { deviceScaleFactor: 1, browser: 'chromium' },
    scenarios: [
      { id: 'login-form', split: 'dev', source: 'tests/fixtures/tc_vision_example_login/pages/login.html',
        provenance: 'project fixture, spec 004', license: 'project-own', family: 'ui', origin: null },
      { id: 'apollo11-crew', split: 'dev', source: 'tests/vision-bench/scenarios/photo-apollo11.html',
        provenance: 'Wikimedia Commons download, resized once', license: 'public-domain', family: 'photo',
        origin: { url: 'https://commons.wikimedia.org/wiki/File:Apollo_11_Crew.jpg', author: 'NASA',
          retrieved: '2026-12-12', transform: 'resize 4200x3300 -> 2560x2011, JPEG q90' } },
    ],
    cases: [{
      id: 'login-form-01', scenario: 'login-form', lane: 'found', caseTypes: ['click-offset'],
      screenshot: { path: 'images/login-form-01.png', sha256: 'x', width: 1280, height: 720 },
      template: { path: 'templates/login-button.png', sha256: 'y' },
      options: { clickOffset: { x: 12, y: 9 } }, expected: { clickPoint: { x: 640, y: 402 }, scale: 1.0 }, feature: null,
    }],
  };
  const r = validateManifest(example, '/nonexistent', { checkHashes: false, requireCoverage: false });
  assert.deepEqual(r.errors, []);
});

test('a complete corpus passes, descriptive tags are not required', () => {
  const { dir, manifest } = makeCorpus();
  const r = run(manifest, dir);
  assert.deepEqual(r.errors, []);
  assert.equal(r.coverage.theme, 0);
  assert.deepEqual(r.heldOutPerLane, { found: 4, absent: 4, ambiguous: 4, invalid: 4 });
});

test('bad id pattern', () => {
  const { dir, manifest } = makeCorpus();
  const m = clone(manifest);
  m.scenarios[0].id = 'UI_bad';
  expectError(m, dir, /id must match/);
  const m2 = clone(manifest);
  m2.cases[0].id = 'ui-1';
  expectError(m2, dir, /<scenario>-<nn>/);
});

test('mixed split: one source page in dev and held-out', () => {
  const { dir, manifest } = makeCorpus();
  const m = clone(manifest);
  m.scenarios[1].source = m.scenarios[0].source;
  expectError(m, dir, /mixed split/);
});

test('missing origin on a photo scenario', () => {
  const { dir, manifest } = makeCorpus();
  const m = clone(manifest);
  Object.assign(m.scenarios[0], { family: 'photo', license: 'public-domain', origin: null });
  expectError(m, dir, /origin/);
});

test('hash mismatch', () => {
  const { dir, manifest } = makeCorpus();
  const m = clone(manifest);
  m.cases[3].template.sha256 = '0'.repeat(64);
  expectError(m, dir, /hash mismatch/);
});

test('expected not matching lane', () => {
  const { dir, manifest } = makeCorpus();
  const m = clone(manifest);
  m.cases[1].expected = { reason: 'ambiguous' };   // an absent case
  expectError(m, dir, /does not match lane/);
});

test('unknown option key', () => {
  const { dir, manifest } = makeCorpus();
  const m = clone(manifest);
  m.cases[0].options = { timeoutMs: 500 };
  expectError(m, dir, /unknown option timeoutMs/);
});

test('a missing required case type', () => {
  const { dir, manifest } = makeCorpus();
  const m = clone(manifest);
  for (const c of m.cases) c.caseTypes = c.caseTypes.filter((t) => t !== 'crowded');
  expectError(m, dir, /required case type crowded missing/);
});

test('a missing invalid reason', () => {
  const { dir, manifest } = makeCorpus();
  const m = clone(manifest);
  for (const c of m.cases) if (c.expected.reason === 'invalid-options') c.expected.reason = 'invalid-size';
  expectError(m, dir, /invalid reason invalid-options missing/);
});

test('held-out share outside 20-35 %', () => {
  const { dir, manifest } = makeCorpus();
  const m = clone(manifest);
  m.cases = m.cases.filter((c) => c.scenario === 'ho' || Number(c.id.slice(3)) <= 12);   // 16 of 28 held out
  expectError(m, dir, /held-out: .* % of cases/);
});

test('fewer than 4 held-out cases in a lane', () => {
  const { dir, manifest } = makeCorpus();
  const m = clone(manifest);
  m.cases = m.cases.filter((c) => c.id !== 'ho-16');   // last held-out invalid case
  expectError(m, dir, /lane invalid has 3 held-out cases/);
});

test('a file name colliding with a harness file', () => {
  const { dir, manifest } = makeCorpus();
  const m = clone(manifest);
  m.cases[0].template.path = 'templates/package.json';
  expectError(m, dir, /collides with a harness file/, { checkHashes: false });
});

test('a feature with fewer than 4 cases or no held-out case', () => {
  const { dir, manifest } = makeCorpus();
  const m = clone(manifest);
  for (const id of ['ui-01', 'ui-02', 'ui-03']) m.cases.find((c) => c.id === id).feature = 'masked';
  expectError(m, dir, /feature masked: 3 cases/, { requireCoverage: false });
  expectError(m, dir, /feature masked: no case in a held-out scenario/, { requireCoverage: false });
});

test('projectionSha256 ignores feature cases and case order', () => {
  const { manifest } = makeCorpus();
  const withFeature = clone(manifest);
  withFeature.cases.push({ ...clone(manifest.cases[0]), id: 'ui-99', feature: 'masked' });
  const reordered = clone(manifest);
  reordered.cases.reverse();
  assert.equal(projectionSha256(withFeature), projectionSha256(manifest));
  assert.equal(projectionSha256(reordered), projectionSha256(manifest));
  const changed = clone(manifest);
  changed.cases[0].options = { confidence: 0.8 };
  assert.notEqual(projectionSha256(changed), projectionSha256(manifest));
});

test('checkExtends accepts pure additions and rejects changed cases, scenarios or files', () => {
  const { dir, manifest: v1 } = makeCorpus();
  const v2 = clone(v1);
  v2.version = '2.0.0';
  v2.cases.push({ ...clone(v1.cases[0]), id: 'ui-99', feature: 'masked' });
  assert.deepEqual(checkExtends(v1, v2, dir).errors, []);

  const changedCase = clone(v2);
  changedCase.cases[0].expected = { clickPoint: { x: 11, y: 10 }, scale: 1 };
  assert.match(checkExtends(v1, changedCase, dir).errors.join(), /case ui-01: changed/);

  const changedScenario = clone(v2);
  changedScenario.scenarios[0].provenance = 'edited';
  assert.match(checkExtends(v1, changedScenario, dir).errors.join(), /scenario ui: changed/);

  fs.writeFileSync(path.join(dir, v1.cases[2].template.path), fakePng(8, 8, 'tampered'));
  assert.match(checkExtends(v1, v2, dir).errors.join(), /file templates\/ui-03.png changed/);
});
