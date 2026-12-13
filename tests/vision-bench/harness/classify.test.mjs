// node --test: outcome classifier and seeded case order (spec 032, T014).
import test from 'node:test';
import assert from 'node:assert/strict';
import { caseOrder, classify, clickPointOf } from './classify.mjs';

const TOL = { clickPointPx: 3, scale: 0.015 };
const box = (x, y, scale = 1.0) => ({ x, y, width: 20, height: 10, scale });   // centre = (x + 10, y + 5)

const foundCase = { id: 'p-01', lane: 'found', options: {}, expected: { clickPoint: { x: 110, y: 205 }, scale: 1.0 } };
const absentCase = { id: 'p-02', lane: 'absent', options: {}, expected: { reason: 'not-found' } };
const ambiguousCase = { id: 'p-03', lane: 'ambiguous', options: {}, expected: { reason: 'ambiguous' } };
const invalidCase = { id: 'p-04', lane: 'invalid', options: {}, expected: { reason: 'invalid-region' } };

const sample = (reason, bestCandidate = null, error = null) => ({ reason, bestCandidate, error });

test('caseOrder is deterministic per (seed, round) and a permutation', () => {
  const ids = Array.from({ length: 40 }, (_, i) => `case-${String(i).padStart(2, '0')}`);
  const a = caseOrder(ids, 32, 1);
  assert.deepEqual(a, caseOrder(ids, 32, 1));
  assert.deepEqual(a, caseOrder([...ids].reverse(), 32, 1), 'independent of input order');
  assert.deepEqual([...a].sort(), [...ids].sort());
  assert.notDeepEqual(a, caseOrder(ids, 32, 2), 'differs between rounds');
  assert.notDeepEqual(a, caseOrder(ids, 33, 1), 'differs between seeds');
});

test('click point: centre, or x/y plus clickOffset', () => {
  assert.deepEqual(clickPointOf(box(100, 200), {}), { x: 110, y: 205 });
  assert.deepEqual(clickPointOf({ x: 0, y: 0, width: 21, height: 11, scale: 1 }, {}), { x: 10, y: 5 });
  assert.deepEqual(clickPointOf(box(100, 200), { clickOffset: { x: 3, y: 4 } }), { x: 103, y: 204 });
  assert.equal(clickPointOf(null, {}), null);
});

// One test per row of data-model.md "Outcome classification" (15 rows).
test('row 1: found / found within tolerance → correct', () => {
  const r = classify(foundCase, sample('found', box(100, 200)), TOL);
  assert.equal(r.outcome, 'correct');
  assert.equal(r.positionError, 0);
  assert.equal(r.scale, 1.0);
});
test('row 2: found / found outside tolerance → wrong-click (position and scale)', () => {
  assert.equal(classify(foundCase, sample('found', box(104, 200)), TOL).outcome, 'wrong-click');
  assert.equal(classify(foundCase, sample('found', box(100, 200, 1.03)), TOL).outcome, 'wrong-click');
});
test('row 3: found / not-found → missed', () => {
  assert.equal(classify(foundCase, sample('not-found', box(0, 0)), TOL).outcome, 'missed');
});
test('row 4: found / ambiguous → wrong-ambiguity', () => {
  assert.equal(classify(foundCase, sample('ambiguous', box(100, 200)), TOL).outcome, 'wrong-ambiguity');
});
test('row 5: found / invalid-* or scoring-failed → failure', () => {
  for (const reason of ['invalid-template', 'unreadable-template', 'invalid-size', 'invalid-region', 'invalid-options', 'scoring-failed']) {
    assert.equal(classify(foundCase, sample(reason), TOL).outcome, 'failure', reason);
  }
});
test('row 6: absent / not-found → correct', () => {
  assert.equal(classify(absentCase, sample('not-found', box(1, 1)), TOL).outcome, 'correct');
});
test('row 7: absent / found → wrong-click', () => {
  assert.equal(classify(absentCase, sample('found', box(1, 1)), TOL).outcome, 'wrong-click');
});
test('row 8: absent / ambiguous → correct (refusal to act)', () => {
  assert.equal(classify(absentCase, sample('ambiguous', box(1, 1)), TOL).outcome, 'correct');
});
test('row 9: ambiguous / ambiguous → correct', () => {
  assert.equal(classify(ambiguousCase, sample('ambiguous', box(1, 1)), TOL).outcome, 'correct');
});
test('row 10: ambiguous / found → wrong-click', () => {
  assert.equal(classify(ambiguousCase, sample('found', box(1, 1)), TOL).outcome, 'wrong-click');
});
test('row 11: ambiguous / not-found → wrong-ambiguity', () => {
  assert.equal(classify(ambiguousCase, sample('not-found', box(1, 1)), TOL).outcome, 'wrong-ambiguity');
});
test('row 12: invalid / expected reason → correct', () => {
  assert.equal(classify(invalidCase, sample('invalid-region'), TOL).outcome, 'correct');
});
test('row 13: invalid / found → wrong-click', () => {
  assert.equal(classify(invalidCase, sample('found', box(1, 1)), TOL).outcome, 'wrong-click');
});
test('row 14: invalid / another refusal → wrong-ambiguity', () => {
  for (const reason of ['not-found', 'ambiguous', 'invalid-size']) {
    assert.equal(classify(invalidCase, sample(reason), TOL).outcome, 'wrong-ambiguity', reason);
  }
});
test('row 15: any lane / crash, unsupported, time limit → failure', () => {
  for (const c of [foundCase, absentCase, ambiguousCase, invalidCase]) {
    assert.equal(classify(c, sample(null, null, { kind: 'crash', message: 'x' }), TOL).outcome, 'failure');
    assert.equal(classify(c, sample(null, null, { kind: 'unsupported', message: 'x' }), TOL).outcome, 'failure');
    // a timed-out call returned a (correct) result but took too long
    assert.equal(classify(c, sample(c.expected.reason ?? 'found', box(100, 200), { kind: 'timeout', message: 'x' }), TOL).outcome,
      'failure');
  }
});

test('tolerance edges: 3 px and scale ± 0.015 are inclusive', () => {
  // 3 px exactly (x + 3)
  assert.equal(classify(foundCase, sample('found', box(103, 200)), TOL).outcome, 'correct');
  // 3-4-5 triangle → 5 px
  assert.equal(classify(foundCase, sample('found', box(103, 204)), TOL).outcome, 'wrong-click');
  assert.equal(classify(foundCase, sample('found', box(100, 200, 1.015)), TOL).outcome, 'correct');
  assert.equal(classify(foundCase, sample('found', box(100, 200, 0.985)), TOL).outcome, 'correct');
  assert.equal(classify(foundCase, sample('found', box(100, 200, 1.016)), TOL).outcome, 'wrong-click');
});

test('clickOffset changes the click point used for the position error', () => {
  const c = { ...foundCase, options: { clickOffset: { x: 2, y: 3 } }, expected: { clickPoint: { x: 102, y: 203 }, scale: 1 } };
  const r = classify(c, sample('found', box(100, 200)), TOL);
  assert.deepEqual(r.clickPoint, { x: 102, y: 203 });
  assert.equal(r.outcome, 'correct');
});
