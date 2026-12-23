// node --test: gate evaluator (spec 032, T037, contracts/gate.md G0–G9 + decision).
import test from 'node:test';
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { checkReference, evaluateCandidate, decide } from './evaluate.mjs';
import { projectionSha256 } from '../generate/validate.mjs';

const EVALUATE = path.join(path.dirname(fileURLToPath(import.meta.url)), 'evaluate.mjs');
const LANES = ['found', 'absent', 'ambiguous', 'invalid'];

// ---- fixtures ------------------------------------------------------------

/** Dev scenario d, held-out scenario h; `hard` extra found cases the reference misses. */
function makeManifest({ hard = 0, features = [] } = {}) {
  const cases = [
    ['d-f1', 'd', 'found'], ['d-f2', 'd', 'found'], ['d-a1', 'd', 'absent'], ['d-m1', 'd', 'ambiguous'],
    ['d-i1', 'd', 'invalid'], ['h-f1', 'h', 'found'], ['h-f2', 'h', 'found'], ['h-a1', 'h', 'absent'],
  ].map(([id, scenario, lane]) => ({ id, scenario, lane, feature: null }));
  for (let i = 1; i <= hard; i += 1) {
    cases.push({ id: `d-x${String(i).padStart(2, '0')}`, scenario: 'd', lane: 'found', feature: null });
  }
  for (const [id, scenario, feature] of features) {
    cases.push({ id, scenario, lane: 'found', feature });
  }
  return { version: '1.0.0', scenarios: [{ id: 'd', split: 'dev' }, { id: 'h', split: 'heldout' }], cases };
}

/** Reference outcomes: d-f2 missed, h-f2 wrong-ambiguity, the hard extras missed, everything else correct. */
function referenceOutcomes(manifest) {
  return Object.fromEntries(manifest.cases.map((c) => [c.id,
    c.id === 'd-f2' || c.id.startsWith('d-x') ? 'missed' : c.id === 'h-f2' ? 'wrong-ambiguity' : 'correct']));
}

function decisionOf(lane, outcome) {
  if (outcome === 'correct') {
    return lane === 'found' ? { reason: 'found', clickPoint: { x: 1, y: 1 }, scale: 1 }
      : { reason: { absent: 'not-found', ambiguous: 'ambiguous', invalid: 'invalid-template' }[lane], clickPoint: null, scale: null };
  }
  if (outcome === 'wrong-click') {
    return { reason: 'found', clickPoint: { x: 99, y: 99 }, scale: 1 };
  }
  if (outcome === 'wrong-ambiguity') {
    return { reason: 'ambiguous', clickPoint: null, scale: null };
  }
  return { reason: 'not-found', clickPoint: null, scale: null };
}

function makeGate(manifest, overrides = {}) {
  const ref = referenceOutcomes(manifest);
  return {
    schema: 'cep-vision-gate/1', version: 1, frozenAt: '2026-12-13', frozenBy: 'maintainer',
    corpus: { version: '1.0.0', manifestSha256: 'M' },
    tolerances: { clickPointPx: 3, scale: 0.015 },
    limits: { refresh: 0.10, replacement: 0.25 },
    replacementMinNewlySolvedShare: 0.25,
    protocol: { rounds: 20, warmupPerCase: 3, measuredPerCasePerRound: 1, seed: 32 },
    heldOutMinPerLane: 4,
    baselineReport: 'reports/baseline/REF/report.json',
    hardLane: Object.keys(ref).filter((id) => ref[id] !== 'correct').sort(),
    ...overrides,
  };
}

/**
 * A report. outcomes: case id → outcome (missing ids use the reference);
 * scale: multiplies every timing/size value; ids: the case ids to include.
 */
function makeReport(manifest, {
  engine = 'baseline', kind = 'baseline', runId = 'RUN', pairedWith = null, outcomes = {}, ids = null,
  timing = 1, measures = {}, smoke = { status: 'pass' }, shortlistOrder = 0, manifestSha = 'M', gateSha = 'G',
  gateVersion = 1, status = 'complete', samples = 20, skipFeatureCases = false, resourceRunId = null, seed = 32,
  identical = {},
} = {}) {
  const ref = referenceOutcomes(manifest);
  const lanes = new Map(manifest.cases.map((c) => [c.id, c.lane]));
  const list = ids || manifest.cases.map((c) => c.id);
  const m = (key, value) => value * timing * (measures[key] ?? 1);
  const perLane = Object.fromEntries(LANES.map((l) => [l, { medianMs: m(`warm.${l}.median`, 10), p95Ms: m(`warm.${l}.p95`, 12) }]));
  return {
    schema: 'cep-vision-report/1', runId, status, statusReason: status === 'complete' ? '' : 'test',
    engine: { id: engine, kind, shortlistOrder, smoke },
    environment: { imageSizeBytes: m('image.size', 1000) },
    corpus: { version: '1.0.0', manifestSha256: manifestSha },
    gate: { version: gateVersion, sha256: gateSha },
    protocol: { rounds: 20, warmupPerCase: 3, measuredPerCasePerRound: 1, seed, pairedWith,
      roundOrder: ['baseline', 'cand'], skipFeatureCases, resourceRunId },
    cases: list.map((id) => {
      const outcome = outcomes[id] || ref[id];
      return { caseId: id, ...decisionOf(lanes.get(id), outcome), outcome, decisionsIdentical: identical[id] ?? true,
        timing: { warmMedianMs: 10, warmP95Ms: 12, warmMad: 0.1, samples } };
    }),
    summary: {
      cold: { medianMs: m('cold.median', 300), p95Ms: m('cold.p95', 330) },
      warm: { perLane, allCases: { medianMs: m('warm.all.median', 10), p95Ms: m('warm.all.p95', 12) } },
      memory: { peakRssBytes: m('memory.peakRss', 5000) },
    },
  };
}

/** Phase A inputs; cand/paired options are merged over the defaults. */
function inputs({ manifest = makeManifest(), gate, cand = {}, paired = {}, reference } = {}) {
  const g = gate || makeGate(manifest);
  const ref = reference || makeReport(manifest, { runId: 'REF', gateSha: 'G-draft' });
  const p = paired === null ? null : makeReport(manifest, { runId: 'RUN', ...paired });
  const c = makeReport(manifest, { engine: 's1', kind: 'refresh', runId: 'RUN', pairedWith: 'baseline/RUN', shortlistOrder: 1, ...cand });
  return { gate: g, gateSha256: 'G', manifest, manifestSha256: 'M', reference: ref, candidate: c, paired: p };
}

const rules = (r) => r.failedRules.map((f) => f.rule);

// ---- passing candidate ---------------------------------------------------

test('a refresh equal to the baseline passes', () => {
  const r = evaluateCandidate(inputs());
  assert.equal(r.verdict, 'pass', JSON.stringify(r));
  assert.equal(r.newlySolvedHard, 0);
  assert.equal(r.ratios['warm.all.median'], 1);
});

// ---- G0 ------------------------------------------------------------------

test('G0: each input check makes the candidate inconclusive', () => {
  const manifest = makeManifest();
  const cases = {
    'missing paired baseline': inputs({ paired: null }),
    'runId mismatch': inputs({ paired: { runId: 'OTHER' } }),
    'protocol mismatch': inputs({ paired: { seed: 33 } }),
    'manifest hash mismatch': inputs({ cand: { manifestSha: 'X' } }),
    'gate hash mismatch': inputs({ paired: { gateSha: 'X' } }),
    'missing case id': inputs({ cand: { ids: manifest.cases.map((c) => c.id).slice(1) } }),
    'duplicate case id': inputs({ cand: { ids: [...manifest.cases.map((c) => c.id), 'd-f1'] } }),
    'short sample count': inputs({ cand: { samples: 19 } }),
    'paired baseline drift': inputs({ paired: { outcomes: { 'd-f2': 'correct' } } }),
    'candidate inconclusive': inputs({ cand: { status: 'inconclusive' } }),
  };
  for (const [name, input] of Object.entries(cases)) {
    const r = evaluateCandidate(input);
    assert.equal(r.verdict, 'inconclusive', name);
    assert.ok(r.inconclusive.length > 0, name);
  }
});

test('G0: an inconclusive candidate does not stop the others', () => {
  const bad = evaluateCandidate(inputs({ paired: null }));
  const good = evaluateCandidate(inputs({ cand: { engine: 's2', shortlistOrder: 2 } }));
  assert.equal(bad.verdict, 'inconclusive');
  assert.equal(good.verdict, 'pass');
  assert.deepEqual(decide([bad, good]), { decision: 'refresh', chosen: 's2', chosenRunId: 'RUN' });
});

// ---- G1–G8 ---------------------------------------------------------------

test('G1: a failed smoke check fails the candidate', () => {
  const r = evaluateCandidate(inputs({ cand: { smoke: { status: 'fail' } } }));
  assert.equal(r.verdict, 'fail');
  assert.deepEqual(rules(r), ['G1']);
});

test('G2: a wrong click fails even when the baseline made it too', () => {
  const manifest = makeManifest();
  const reference = makeReport(manifest, { runId: 'REF', outcomes: { 'd-f2': 'wrong-click' } });
  const r = evaluateCandidate(inputs({ manifest, reference,
    paired: { outcomes: { 'd-f2': 'wrong-click' } }, cand: { outcomes: { 'd-f2': 'wrong-click' } } }));
  assert.ok(rules(r).includes('G2'));
  assert.deepEqual(r.failedRules.find((f) => f.rule === 'G2').cases, ['d-f2']);
});

test('G3: an ambiguous case the baseline also fails still fails', () => {
  const manifest = makeManifest();
  const reference = makeReport(manifest, { runId: 'REF', outcomes: { 'd-m1': 'missed' } });
  const r = evaluateCandidate(inputs({ manifest, reference,
    paired: { outcomes: { 'd-m1': 'missed' } }, cand: { outcomes: { 'd-m1': 'missed' } } }));
  assert.deepEqual(rules(r), ['G3']);
});

test('G4: a case the reference solves and the candidate loses', () => {
  const r = evaluateCandidate(inputs({ cand: { outcomes: { 'h-f1': 'missed', 'h-f2': 'correct' } } }));
  assert.deepEqual(rules(r), ['G4'], 'held-out found count is equal, so G5 passes');
});

test('G5: dev and held-out are counted separately', () => {
  // loses a dev found case, solves a held-out one: equal over all, lower in dev
  const r = evaluateCandidate(inputs({ cand: { outcomes: { 'd-f1': 'missed', 'h-f2': 'correct' } } }));
  assert.deepEqual(rules(r).sort(), ['G4', 'G5']);
  assert.match(r.failedRules.find((f) => f.rule === 'G5').detail, /found\/dev: 0 < 1/);
});

test('G6: every resource measure on its own, at the limit passes', () => {
  const measures = ['cold.median', 'cold.p95', 'warm.all.median', 'warm.all.p95', 'memory.peakRss', 'image.size',
    ...LANES.flatMap((l) => [`warm.${l}.median`, `warm.${l}.p95`])];
  for (const key of measures) {
    const over = evaluateCandidate(inputs({ cand: { measures: { [key]: 1.11 } } }));
    assert.deepEqual(rules(over), ['G6'], key);
    assert.match(over.failedRules[0].detail, new RegExp(`^${key.replace(/\./g, '\\.')} `), key);
    const at = evaluateCandidate(inputs({ cand: { measures: { [key]: 1.10 } } }));
    assert.equal(at.verdict, 'pass', key);
  }
});

test('G6 uses the paired baseline, not the reference', () => {
  const manifest = makeManifest();
  const reference = makeReport(manifest, { runId: 'REF', timing: 0.1 });
  const r = evaluateCandidate(inputs({ manifest, reference, cand: { timing: 2 }, paired: { timing: 2 } }));
  assert.equal(r.verdict, 'pass');
});

test('G7: a replacement needs ceil(0.25 × 12) = 3 newly solved hard cases', () => {
  const manifest = makeManifest({ hard: 10 });
  const gate = makeGate(manifest);
  assert.equal(gate.hardLane.length, 12);
  const two = evaluateCandidate(inputs({ manifest, gate,
    cand: { kind: 'replacement', outcomes: { 'd-x01': 'correct', 'd-x02': 'correct' } } }));
  assert.deepEqual(rules(two), ['G7']);
  assert.equal(two.newlySolvedHard, 2);
  const three = evaluateCandidate(inputs({ manifest, gate,
    cand: { kind: 'replacement', outcomes: { 'd-x01': 'correct', 'd-x02': 'correct', 'd-x03': 'correct' } } }));
  assert.equal(three.verdict, 'pass');
  assert.equal(three.newlySolvedHard, 3);
});

test('G8: decisions that differ between repetitions', () => {
  const r = evaluateCandidate(inputs({ cand: { identical: { 'd-a1': false } } }));
  assert.deepEqual(r.failedRules, [{ rule: 'G8', cases: ['d-a1'] }]);
});

// ---- reference / exit 1 ----------------------------------------------------

test('checkReference: frozen gate, hashes, case set and hardLane', () => {
  const manifest = makeManifest();
  const gate = makeGate(manifest);
  const reference = makeReport(manifest, { runId: 'REF', gateSha: 'G-draft' });
  assert.deepEqual(checkReference({ gate, manifest, manifestSha256: 'M', reference }), []);
  assert.ok(checkReference({ gate: { ...gate, frozenAt: null }, manifest, manifestSha256: 'M', reference }).length);
  assert.ok(checkReference({ gate, manifest, manifestSha256: 'X', reference }).length);
  assert.ok(checkReference({ gate, manifest, manifestSha256: 'M', reference: null }).length);
  assert.ok(checkReference({ gate: { ...gate, hardLane: ['d-f2'] }, manifest, manifestSha256: 'M', reference }).length);
  assert.ok(checkReference({ gate, manifest, manifestSha256: 'M',
    reference: makeReport(manifest, { runId: 'REF', samples: 19 }) }).length);
});

// ---- phase B (gate version 2) ---------------------------------------------

const FEATURES = [['d-k1', 'd', 'masked'], ['d-k2', 'd', 'masked'], ['d-k3', 'd', 'masked'], ['h-k1', 'h', 'masked']];

function phaseB({ manifest = makeManifest({ features: FEATURES }), cand = {}, paired = {}, full = {}, gate: gateOver = {} } = {}) {
  const v1 = makeManifest();
  const projection = manifest.cases.filter((c) => !c.feature).map((c) => c.id);
  const gate = makeGate(v1, { version: 2, corpus: { version: '2.0.0', manifestSha256: 'M2', v1ManifestSha256: 'M',
    projectionSha256: projectionSha256(manifest) }, ...gateOver });
  const common = { manifestSha: 'M2', gateVersion: 2, skipFeatureCases: true, ids: projection };
  return {
    gate, gateSha256: 'G', manifest, manifestSha256: 'M2',
    reference: makeReport(v1, { runId: 'REF', gateSha: 'G1' }),
    paired: paired === null ? null : makeReport(manifest, { runId: 'RES', ...common, ...paired }),
    candidate: makeReport(manifest, { engine: 'feature-masked', kind: 'refresh', runId: 'RES', pairedWith: 'baseline/RES',
      ...common, ...cand }),
    full: full === null ? null : makeReport(manifest, { engine: 'feature-masked', kind: 'refresh', runId: 'FULL',
      manifestSha: 'M2', gateVersion: 2, resourceRunId: 'RES', ...full }),
  };
}

test('phase B: a passing feature build', () => {
  const r = evaluateCandidate(phaseB());
  assert.equal(r.verdict, 'pass', JSON.stringify(r));
});

test('phase B: the reference is authenticated against v1ManifestSha256', () => {
  const input = phaseB();
  assert.deepEqual(checkReference(input), []);
  assert.ok(checkReference({ ...input, gate: { ...input.gate, corpus: { ...input.gate.corpus, v1ManifestSha256: 'X' } } }).length);
  assert.ok(checkReference({ ...input, gate: { ...input.gate, corpus: { ...input.gate.corpus, projectionSha256: 'X' } } }).length);
});

test('phase B G0: feature case in the resource run, missing link, projection drift', () => {
  const manifest = makeManifest({ features: FEATURES });
  const all = manifest.cases.map((c) => c.id);
  const variants = {
    'feature case in resource run': phaseB({ cand: { ids: all } }),
    'full run missing': phaseB({ full: null }),
    'runId link missing': phaseB({ full: { resourceRunId: null } }),
    'projection drift in full run': phaseB({ full: { outcomes: { 'd-f2': 'correct' } } }),
  };
  for (const [name, input] of Object.entries(variants)) {
    assert.equal(evaluateCandidate(input).verdict, 'inconclusive', name);
  }
});

test('phase B: G6 comes from the resource run only', () => {
  const r = evaluateCandidate(phaseB({ full: { timing: 10 } }));
  assert.equal(r.verdict, 'pass');
  const slow = evaluateCandidate(phaseB({ cand: { measures: { 'warm.found.p95': 1.2 } } }));
  assert.deepEqual(rules(slow), ['G6']);
});

test('phase B G9: feature case not correct, too few cases, no held-out case', () => {
  const notCorrect = evaluateCandidate(phaseB({ full: { outcomes: { 'd-k1': 'missed' } } }));
  assert.deepEqual(notCorrect.failedRules, [{ rule: 'G9', cases: ['d-k1'] }]);
  const few = evaluateCandidate(phaseB({ manifest: makeManifest({ features: FEATURES.slice(1) }) }));
  assert.equal(rules(few)[0], 'G9');
  assert.match(few.failedRules[0].detail, /masked: 3 cases/);
  const noHeldOut = evaluateCandidate(phaseB({ manifest: makeManifest({ features: [...FEATURES.slice(0, 3), ['d-k4', 'd', 'masked']] }) }));
  assert.match(noHeldOut.failedRules[0].detail, /0 held-out/);
});

// ---- decision (FR-015) ------------------------------------------------------

const ev = (engine, o = {}) => ({ engine, runId: 'RUN', kind: 'refresh', verdict: 'pass', newlySolvedHard: 0,
  warmMedianMs: 10, peakRssBytes: 100, imageSizeBytes: 1000, shortlistOrder: 1, ...o });

test('decide: FR-015 order and retain', () => {
  assert.deepEqual(decide([]), { decision: 'retain', chosen: null });
  assert.deepEqual(decide([ev('a', { verdict: 'fail' }), ev('b', { verdict: 'inconclusive' })]), { decision: 'retain', chosen: null });
  assert.equal(decide([ev('r', { newlySolvedHard: 9 }), ev('x', { kind: 'replacement', warmMedianMs: 99 })]).chosen, 'x');
  assert.equal(decide([ev('a'), ev('b', { newlySolvedHard: 1, warmMedianMs: 99 })]).chosen, 'b');
  assert.equal(decide([ev('a', { warmMedianMs: 11 }), ev('b', { peakRssBytes: 999 })]).chosen, 'b');
  assert.equal(decide([ev('a', { peakRssBytes: 101 }), ev('b', { imageSizeBytes: 9999 })]).chosen, 'b');
  assert.equal(decide([ev('a', { imageSizeBytes: 1001 }), ev('b', { shortlistOrder: 4 })]).chosen, 'b');
  assert.equal(decide([ev('a', { shortlistOrder: 2 }), ev('b', { shortlistOrder: 1 })]).chosen, 'b');
});

// ---- CLI ---------------------------------------------------------------------

test('CLI: writes the decision; duplicate runs of one engine are inconclusive; exit 1 without a reference', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'vgate-'));
  const manifest = makeManifest();
  fs.mkdirSync(path.join(dir, 'corpus'));
  fs.mkdirSync(path.join(dir, 'gate'));
  fs.writeFileSync(path.join(dir, 'corpus', 'manifest.json'), JSON.stringify(manifest));
  const manifestSha = crypto.createHash('sha256').update(fs.readFileSync(path.join(dir, 'corpus', 'manifest.json'))).digest('hex');
  const gate = makeGate(manifest, { corpus: { version: '1.0.0', manifestSha256: manifestSha } });
  fs.writeFileSync(path.join(dir, 'gate', 'gate.json'), JSON.stringify(gate));
  const gateSha = crypto.createHash('sha256').update(fs.readFileSync(path.join(dir, 'gate', 'gate.json'))).digest('hex');
  const write = (engine, runId, report) => {
    fs.mkdirSync(path.join(dir, 'reports', engine, runId), { recursive: true });
    fs.writeFileSync(path.join(dir, 'reports', engine, runId, 'report.json'), JSON.stringify(report));
  };
  const run = (expectCode) => {
    const p = spawnSync(process.execPath, [EVALUATE, '--bench', dir], { encoding: 'utf8' });
    assert.equal(p.status, expectCode, p.stdout + p.stderr);
  };
  const common = { manifestSha: manifestSha, gateSha };
  run(1); // reference baseline missing
  write('baseline', 'REF', makeReport(manifest, { runId: 'REF', manifestSha }));
  write('baseline', 'R1', makeReport(manifest, { runId: 'R1', ...common }));
  write('s1', 'R1', makeReport(manifest, { engine: 's1', kind: 'refresh', runId: 'R1', pairedWith: 'baseline/R1', ...common }));
  write('baseline', 'R2', makeReport(manifest, { runId: 'R2', ...common }));
  write('s2', 'R2', makeReport(manifest, { engine: 's2', kind: 'refresh', runId: 'R2', pairedWith: 'baseline/R2', shortlistOrder: 2, ...common }));
  run(0);
  let decision = JSON.parse(fs.readFileSync(path.join(dir, 'gate', 'decision.json'), 'utf8'));
  assert.equal(decision.decision, 'refresh');
  assert.equal(decision.chosen, 's1', 'tie → shortlist order');
  assert.ok(fs.readFileSync(path.join(dir, 'gate', 'decision.md'), 'utf8').includes('Decision: refresh'));
  write('baseline', 'R3', makeReport(manifest, { runId: 'R3', ...common }));
  write('s1', 'R3', makeReport(manifest, { engine: 's1', kind: 'refresh', runId: 'R3', pairedWith: 'baseline/R3', ...common }));
  run(0);
  decision = JSON.parse(fs.readFileSync(path.join(dir, 'gate', 'decision.json'), 'utf8'));
  assert.equal(decision.chosen, 's2', 'both s1 runs are inconclusive');
  assert.deepEqual(decision.candidates.filter((c) => c.engine === 's1').map((c) => c.verdict), ['inconclusive', 'inconclusive']);
  fs.rmSync(dir, { recursive: true, force: true });
});

test('CLI: --records reads the reference and the candidates from the records folder; no reports gives exit 1', () => {
  const bench = fs.mkdtempSync(path.join(os.tmpdir(), 'vgate-bench-'));
  const records = fs.mkdtempSync(path.join(os.tmpdir(), 'vgate-records-'));
  const manifest = makeManifest();
  fs.mkdirSync(path.join(bench, 'corpus'));
  fs.mkdirSync(path.join(bench, 'gate'));
  fs.writeFileSync(path.join(bench, 'corpus', 'manifest.json'), JSON.stringify(manifest));
  const manifestSha = crypto.createHash('sha256').update(fs.readFileSync(path.join(bench, 'corpus', 'manifest.json'))).digest('hex');
  fs.writeFileSync(path.join(bench, 'gate', 'gate.json'),
    JSON.stringify(makeGate(manifest, { corpus: { version: '1.0.0', manifestSha256: manifestSha } })));
  const gateSha = crypto.createHash('sha256').update(fs.readFileSync(path.join(bench, 'gate', 'gate.json'))).digest('hex');
  const run = () => spawnSync(process.execPath, [EVALUATE, '--bench', bench, '--records', records], { encoding: 'utf8' });

  let p = run(); // records folder without reports/
  assert.equal(p.status, 1, p.stdout + p.stderr);
  assert.match(p.stderr, /reference baseline .* is missing/);

  const write = (engine, runId, report) => {
    fs.mkdirSync(path.join(records, 'reports', engine, runId), { recursive: true });
    fs.writeFileSync(path.join(records, 'reports', engine, runId, 'report.json'), JSON.stringify(report));
  };
  const common = { manifestSha, gateSha };
  write('baseline', 'REF', makeReport(manifest, { runId: 'REF', manifestSha }));
  write('baseline', 'R1', makeReport(manifest, { runId: 'R1', ...common }));
  write('s1', 'R1', makeReport(manifest, { engine: 's1', kind: 'refresh', runId: 'R1', pairedWith: 'baseline/R1', ...common }));
  p = run();
  assert.equal(p.status, 0, p.stdout + p.stderr);
  const decision = JSON.parse(fs.readFileSync(path.join(bench, 'gate', 'decision.json'), 'utf8'));
  assert.equal(decision.chosen, 's1');
  assert.equal(fs.existsSync(path.join(bench, 'reports')), false, 'nothing is read from or written to <bench>/reports');
  fs.rmSync(bench, { recursive: true, force: true });
  fs.rmSync(records, { recursive: true, force: true });
});
