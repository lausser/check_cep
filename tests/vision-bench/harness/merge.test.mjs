// node --test: report merger and statistics (spec 032, T015).
import test from 'node:test';
import assert from 'node:assert/strict';
import { median, percentile, mad, madRatio } from './stats.mjs';
import { mergeRounds, renderSummary, renderSafetyFindings, repeatability } from './merge.mjs';

const GATE = {
  version: 1,
  tolerances: { clickPointPx: 3, scale: 0.015 },
  protocol: {
    rounds: 20, warmupPerCase: 1, measuredPerCasePerRound: 1, seed: 32,
    variability: { maxMadRatio: 0.05, minCaseShare: 0.95, coldMaxMadRatio: 0.10 },
  },
  hardLane: ['ui-02'],
};
const MANIFEST = {
  version: '1.0.0',
  scenarios: [{ id: 'ui', split: 'dev' }, { id: 'ho', split: 'heldout' }],
  cases: [
    { id: 'ui-01', scenario: 'ui', lane: 'found', options: {}, expected: { clickPoint: { x: 10, y: 5 }, scale: 1 },
      screenshot: { sha256: 'aa' }, feature: null },
    { id: 'ui-02', scenario: 'ui', lane: 'found', options: {}, expected: { clickPoint: { x: 50, y: 50 }, scale: 1 },
      screenshot: { sha256: 'bb' }, feature: null },
    { id: 'ho-01', scenario: 'ho', lane: 'absent', options: {}, expected: { reason: 'not-found' },
      screenshot: { sha256: 'cc' }, feature: null },
    { id: 'ho-02', scenario: 'ho', lane: 'found', options: {}, expected: { clickPoint: { x: 10, y: 5 }, scale: 1 },
      screenshot: { sha256: 'dd' }, feature: 'masked' },
  ],
};
const ENGINE = { id: 'baseline', package: 'opencv-wasm', version: '4.3.0-10', kind: 'baseline', shortlistOrder: 0 };
const RUN = { runId: '20261215T101500Z', manifestSha256: 'm', gateSha256: 'g', roundOrder: ['baseline'] };
const BOX = { x: 0, y: 0, width: 20, height: 10, scale: 1 };   // centre (10, 5)

// Results per case: ui-01 correct, ui-02 missed (safe), ho-01 wrong-click (unsafe), ho-02 correct.
const RESULTS = {
  'ui-01': { reason: 'found', bestCandidate: BOX },
  'ui-02': { reason: 'not-found', bestCandidate: BOX },
  'ho-01': { reason: 'found', bestCandidate: BOX },
  'ho-02': { reason: 'found', bestCandidate: BOX },
};

function makeRound(round, { matchMs = (caseId, r) => 10 + (r % 3) * 0.1, coldMs = 100 + (round % 3), override = {} } = {}) {
  const samples = [];
  for (const c of MANIFEST.cases) {
    for (let rep = 0; rep < 2; rep += 1) {
      const res = { ...RESULTS[c.id], ...(override[c.id] || {}) };
      samples.push({ caseId: c.id, rep, measured: rep === 1, reason: res.reason, bestCandidate: res.bestCandidate,
        totalMs: matchMs(c.id, round) + 2, captureMs: 2, error: res.error || null });
    }
  }
  return { schema: 'cep-vision-round/1', engineId: 'baseline', round, seed: 32, caseOrder: [], skipFeatureCases: false,
    cold: { caseId: 'ui-01', totalMs: coldMs + 5, captureMs: 5 }, samples,
    rss: { afterFirstRep: 1000, afterLastRep: 1500, maxRss: 2048 * 1024 + round } };
}
const rounds = (n = 20, opts = {}) => Array.from({ length: n }, (_, i) => makeRound(i + 1, opts));

test('statistics: nearest-rank p95 of 20 is the 19th value, median, MAD', () => {
  const v = Array.from({ length: 20 }, (_, i) => i + 1);
  assert.equal(percentile(v, 95), 19);
  assert.equal(median(v), 10.5);
  assert.equal(median([3, 1, 2]), 2);
  assert.equal(mad([1, 2, 3, 4, 100]), 1);
  assert.equal(madRatio([0, 0, 0]), 0, 'zero median, zero MAD → 0');
  assert.equal(madRatio([0, 0, 0, 5, 5]), 0, 'zero median, MAD 0');
  assert.equal(madRatio([-2, -1, 0, 1, 2]), Infinity, 'zero median with MAD > 0 → undefined');
});

test('20 rounds merge into a complete report', () => {
  const r = mergeRounds(rounds(), MANIFEST, GATE, ENGINE, { imageSizeBytes: 1 }, RUN);
  assert.equal(r.schema, 'cep-vision-report/1');
  assert.equal(r.status, 'complete', r.statusReason);
  const byId = Object.fromEntries(r.cases.map((c) => [c.caseId, c]));
  assert.equal(byId['ui-01'].outcome, 'correct');
  assert.equal(byId['ui-02'].outcome, 'missed');
  assert.equal(byId['ho-01'].outcome, 'wrong-click');
  assert.equal(byId['ui-01'].timing.samples, 20);
  assert.equal(byId['ui-01'].timing.warmMedianMs, 10.1);
  assert.equal(byId['ui-01'].captureMedianMs, 2);
  assert.ok(byId['ui-01'].decisionsIdentical);
  assert.equal(r.summary.lanes.found.dev.correct, 1);
  assert.equal(r.summary.lanes.found.dev.missed, 1);
  assert.equal(r.summary.lanes.absent.heldout['wrong-click'], 1);
  assert.equal(r.summary.lanes.found.heldout.correct, 1);
  assert.deepEqual(r.summary.hardLane, { size: 1, correct: 0 });
  assert.equal(r.summary.cold.samples, 20);
  assert.equal(r.summary.cold.medianMs, 101);
  assert.equal(r.summary.warm.perLane.found.medianMs, 10.1);
  assert.equal(r.summary.memory.peakRssBytes, 2048 * 1024 + 20, 'maxRss is stored as bytes');
  assert.equal(r.summary.memory.rssGrowthBytes, 500);
  assert.deepEqual(r.summary.safetyFindings, ['ho-01'], 'exactly the unsafe outcomes');
});

test('per-lane warm value is the median over the lane cases', () => {
  const r = mergeRounds(rounds(20, { matchMs: (id) => ({ 'ui-01': 10, 'ui-02': 20, 'ho-01': 5, 'ho-02': 40 })[id] }),
    MANIFEST, GATE, ENGINE, {}, RUN);
  assert.equal(r.summary.warm.perLane.found.medianMs, 20, 'median of 10, 20, 40');
  assert.equal(r.summary.warm.perLane.absent.medianMs, 5);
  assert.equal(r.summary.warm.allCases.medianMs, 15);
});

test('decisionsIdentical is false when one repetition differs', () => {
  const rs = rounds();
  rs[7] = makeRound(8, { override: { 'ui-01': { bestCandidate: { ...BOX, x: 1 } } } });
  const r = mergeRounds(rs, MANIFEST, GATE, ENGINE, {}, RUN);
  assert.equal(r.cases.find((c) => c.caseId === 'ui-01').decisionsIdentical, false);
  assert.equal(r.cases.find((c) => c.caseId === 'ui-02').decisionsIdentical, true);
});

test('inconclusive: a missing round', () => {
  const r = mergeRounds(rounds(19), MANIFEST, GATE, ENGINE, {}, RUN);
  assert.equal(r.status, 'inconclusive');
  assert.match(r.statusReason, /missing rounds: 19 of 20/);
});

test('inconclusive: fewer than 95 % of cases within the warm threshold', () => {
  const noisy = (id, round) => (id === 'ui-01' ? (round % 2 ? 10 : 20) : 10);
  const r = mergeRounds(rounds(20, { matchMs: noisy }), MANIFEST, GATE, ENGINE, {}, RUN);
  assert.equal(r.status, 'inconclusive');
  assert.match(r.statusReason, /warm variability/);
  assert.equal(r.summary.variability.casesWithinThreshold, 0.75);
});

test('minMadMs: jitter below the absolute floor counts as stable', () => {
  // ui-01 takes ~1 ms with ±0.2 ms jitter: 20 % relative, but MAD 0.2 ≤ floor 0.5 ms
  const jitter = (id, round) => (id === 'ui-01' ? (round % 2 ? 1.0 : 1.4) : 10);
  const withFloor = { ...GATE, protocol: { ...GATE.protocol, variability: { ...GATE.protocol.variability, minMadMs: 0.5 } } };
  const r = mergeRounds(rounds(20, { matchMs: jitter }), MANIFEST, withFloor, ENGINE, {}, RUN);
  assert.equal(r.summary.variability.casesWithinThreshold, 1);
  const without = mergeRounds(rounds(20, { matchMs: jitter }), MANIFEST, GATE, ENGINE, {}, RUN);
  assert.equal(without.summary.variability.casesWithinThreshold, 0.75);
});

test('inconclusive: cold MAD/median above 10 %', () => {
  const r = mergeRounds(rounds(20, { coldMs: undefined }).map((rd, i) => ({ ...rd, cold: { ...rd.cold, totalMs: (i % 2 ? 100 : 200) + 5 } })),
    MANIFEST, GATE, ENGINE, {}, RUN);
  assert.equal(r.status, 'inconclusive');
  assert.match(r.statusReason, /cold variability/);
});

test('inconclusive: zero median with MAD > 0; complete: zero median with zero MAD', () => {
  // match time = total − capture can go below zero; 8 × −1, 4 × 0, 8 × +1 → median 0, MAD 1
  const zeroWithMad = (id, round) => (id === 'ui-01' ? (round <= 8 ? -1 : round <= 12 ? 0 : 1) : 10);
  const r1 = mergeRounds(rounds(20, { matchMs: zeroWithMad }), MANIFEST, GATE, ENGINE, {}, RUN);
  assert.equal(r1.status, 'inconclusive');
  assert.match(r1.statusReason, /zero median/);
  const allZero = (id) => (id === 'ui-01' ? 0 : 10);
  const r2 = mergeRounds(rounds(20, { matchMs: allZero }), MANIFEST, GATE, ENGINE, {}, RUN);
  assert.equal(r2.status, 'complete', r2.statusReason);
});

test('a timeout case is a failure and keeps its completed durations', () => {
  const rs = rounds();
  rs[3] = makeRound(4, { override: { 'ui-01': { error: { kind: 'timeout', message: 'over 5000 ms' } } } });
  const r = mergeRounds(rs, MANIFEST, GATE, ENGINE, {}, RUN);
  const c = r.cases.find((x) => x.caseId === 'ui-01');
  assert.equal(c.outcome, 'failure');
  assert.equal(c.error.kind, 'timeout');
  assert.equal(c.timing.samples, 20);
  assert.equal(r.status, 'complete', 'a failure case does not make the run inconclusive');
});

test('skipFeatureCases drops feature cases from the report', () => {
  const r = mergeRounds(rounds(), MANIFEST, GATE, ENGINE, {}, { ...RUN, skipFeatureCases: true });
  assert.deepEqual(r.cases.map((c) => c.caseId).sort(), ['ho-01', 'ui-01', 'ui-02']);
  assert.equal(r.protocol.skipFeatureCases, true);
});

test('paired reports share runId and carry pairedWith', () => {
  const run = { ...RUN, pairedWith: `baseline/${RUN.runId}` };
  const base = mergeRounds(rounds(), MANIFEST, GATE, ENGINE, {}, RUN);
  const cand = mergeRounds(rounds().map((rd) => ({ ...rd, engineId: 's1-5.0' })), MANIFEST, GATE,
    { ...ENGINE, id: 's1-5.0', kind: 'refresh' }, {}, run);
  assert.equal(base.runId, cand.runId);
  assert.equal(cand.protocol.pairedWith, 'baseline/20261215T101500Z');
  assert.equal(base.protocol.pairedWith, null);
});

test('rounds of another engine are rejected', () => {
  assert.throws(() => mergeRounds(rounds().map((rd) => ({ ...rd, engineId: 'x' })), MANIFEST, GATE, ENGINE, {}, RUN));
});

test('repeatability flags warm or cold medians more than 10 % apart', () => {
  const a = mergeRounds(rounds(), MANIFEST, GATE, ENGINE, {}, RUN);
  const same = mergeRounds(rounds(), MANIFEST, GATE, ENGINE, {}, RUN);
  assert.equal(repeatability(a, same, 0.10).ok, true);
  const slowWarm = mergeRounds(rounds(20, { matchMs: () => 12 }), MANIFEST, GATE, ENGINE, {}, RUN);
  assert.equal(repeatability(a, slowWarm, 0.10).ok, false);
  const slowCold = mergeRounds(rounds(20, { coldMs: 120 }), MANIFEST, GATE, ENGINE, {}, RUN);
  const rep = repeatability(a, slowCold, 0.10);
  assert.equal(rep.ok, false);
  assert.match(rep.errors.join(), /cold median/);
});

test('summary and safety findings render', () => {
  const r = mergeRounds(rounds(), MANIFEST, GATE, ENGINE, { cpuModel: 'x', imageSizeBytes: 1 }, RUN);
  const md = renderSummary(r, MANIFEST);
  for (const heading of ['**Status**', '## Outcomes per lane', '## Non-correct cases', '## Timing', '## Memory', '## Image size', '## Environment']) {
    assert.ok(md.indexOf(heading) >= 0, heading);
  }
  assert.ok(md.indexOf('## Outcomes per lane') < md.indexOf('## Timing'));
  assert.match(md, /ho-01 .*\*\*unsafe\*\*/);
  assert.match(renderSafetyFindings(r, MANIFEST), /\| ho-01 \| absent \| wrong-click \|/);
});
