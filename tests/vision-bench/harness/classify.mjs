// Outcome classification of one benchmark sample (spec 032, data-model.md
// "Outcome classification"). Applied identically to every engine; outcomes are
// derived here and never set by hand.
//
// Also used by the harness (bench.test.ts) for the seeded case order of a round.

// Floating-point slack for the tolerance edges (3 px, scale ± 0.015): 1.015 - 1.0
// is 0.015000000000000013 in binary floating point and must still pass.
const EPSILON = 1e-9;

const REFUSALS = new Set([
  'not-found',
  'ambiguous',
  'invalid-template',
  'unreadable-template',
  'invalid-size',
  'invalid-region',
  'invalid-options',
  'scoring-failed',
]);

/**
 * Click point the helper would use for a candidate: the centre
 * (x + floor(width / 2), y + floor(height / 2)), or x/y plus options.clickOffset
 * (index.js, offsetPoint).
 */
export function clickPointOf(bestCandidate, options = {}) {
  if (!bestCandidate) {
    return null;
  }
  const offset = options && options.clickOffset;
  if (offset) {
    return { x: bestCandidate.x + offset.x, y: bestCandidate.y + offset.y };
  }
  return {
    x: bestCandidate.x + Math.floor(bestCandidate.width / 2),
    y: bestCandidate.y + Math.floor(bestCandidate.height / 2),
  };
}

// mulberry32: small, well-known 32-bit PRNG; deterministic across Node versions.
function mulberry32(seed) {
  let a = seed >>> 0;
  return function next() {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/**
 * Seeded shuffle of the case ids for one round. Deterministic per (seed, round),
 * independent of the input order (ids are sorted first).
 */
export function caseOrder(caseIds, seed, round) {
  const ids = [...caseIds].sort();
  const random = mulberry32((Math.imul(Number(seed) >>> 0, 0x9e3779b1) + Number(round)) >>> 0);
  for (let i = ids.length - 1; i > 0; i -= 1) {
    const j = Math.floor(random() * (i + 1));
    [ids[i], ids[j]] = [ids[j], ids[i]];
  }
  return ids;
}

/**
 * Classify one sample of one case.
 *
 * caseDef: a manifest case ({ lane, options, expected }).
 * sample: { reason, bestCandidate, error } as written to the round file.
 * tolerances: { clickPointPx, scale } from the gate.
 */
export function classify(caseDef, sample, tolerances) {
  const clickPoint = clickPointOf(sample.bestCandidate, caseDef.options);
  const scale = sample.bestCandidate ? sample.bestCandidate.scale : null;
  const expected = caseDef.expected || {};
  const positionError = clickPoint && expected.clickPoint
    ? Math.hypot(clickPoint.x - expected.clickPoint.x, clickPoint.y - expected.clickPoint.y)
    : null;
  return { clickPoint, scale, positionError, outcome: outcomeOf(caseDef, sample, positionError, scale, tolerances) };
}

function outcomeOf(caseDef, sample, positionError, scale, tolerances) {
  // any lane: crash, unsupported input, case time limit exceeded (FR-014a)
  if (sample.error) {
    return 'failure';
  }
  const reason = sample.reason;
  const expected = caseDef.expected || {};
  switch (caseDef.lane) {
    case 'found':
      if (reason === 'found') {
        const positionOk = positionError !== null && positionError <= tolerances.clickPointPx + EPSILON;
        const scaleOk = scale !== null && Math.abs(scale - expected.scale) <= tolerances.scale + EPSILON;
        return positionOk && scaleOk ? 'correct' : 'wrong-click';
      }
      if (reason === 'not-found') return 'missed';
      if (reason === 'ambiguous') return 'wrong-ambiguity';
      return 'failure';
    case 'absent':
      if (reason === 'not-found' || reason === 'ambiguous') return 'correct';
      if (reason === 'found') return 'wrong-click';
      return 'failure';
    case 'ambiguous':
      if (reason === 'ambiguous') return 'correct';
      if (reason === 'found') return 'wrong-click';
      if (reason === 'not-found') return 'wrong-ambiguity';
      return 'failure';
    case 'invalid':
      if (reason === expected.reason) return 'correct';
      if (reason === 'found') return 'wrong-click';
      if (REFUSALS.has(reason)) return 'wrong-ambiguity';
      return 'failure';
    default:
      throw new Error(`unknown lane ${caseDef.lane} in case ${caseDef.id}`);
  }
}

/** Unsafe non-correct outcome (contracts/gate.md, "Baseline safety findings"). */
export function isUnsafe(lane, outcome) {
  if (outcome === 'correct') return false;
  if (outcome === 'wrong-click') return true;
  return lane === 'absent' || lane === 'ambiguous' || lane === 'invalid';
}

/** Safe baseline failure: lane found, the engine refused to act. */
export function isSafeFailure(lane, outcome) {
  return lane === 'found' && (outcome === 'missed' || outcome === 'wrong-ambiguity');
}
