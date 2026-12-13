// Report merger (spec 032, contracts/bench-report.md): the round files of one
// engine run → report.json + summary.md (+ safety-findings.md for the baseline).
//
// CLI:
//   node merge.mjs report --manifest M --gate G --engine E.json --environment ENV.json --run RUN.json \
//                         --out DIR ROUND.json...
//   node merge.mjs repeat REPORT1 REPORT2 [--max-ratio-delta 0.10]
//
// Library: mergeRounds, renderSummary, renderSafetyFindings, repeatability.

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { classify, isUnsafe } from './classify.mjs';
import { median, percentile, mad, madRatio } from './stats.mjs';

export const OUTCOMES = ['correct', 'wrong-click', 'missed', 'wrong-ambiguity', 'failure'];
export const LANES = ['found', 'absent', 'ambiguous', 'invalid'];

function emptyCounts() {
  return Object.fromEntries(OUTCOMES.map((o) => [o, 0]));
}

function sameDecision(a, b) {
  return a.reason === b.reason
    && a.outcome === b.outcome
    && a.scale === b.scale
    && JSON.stringify(a.clickPoint) === JSON.stringify(b.clickPoint);
}

function round3(value) {
  return value === null || value === undefined || !Number.isFinite(value) ? null : Number(value.toFixed(3));
}

/**
 * Merge the round files of one engine into one report.
 *
 * run: { runId, manifestSha256, gateSha256, pairedWith, roundOrder, resourceRunId, skipFeatureCases }
 */
export function mergeRounds(rounds, manifest, gate, engine, environment, run) {
  const protocol = gate.protocol;
  const tolerances = gate.tolerances;
  const variability = protocol.variability;
  const skipFeatureCases = Boolean(run.skipFeatureCases);
  const scenarios = new Map(manifest.scenarios.map((s) => [s.id, s]));
  const caseDefs = manifest.cases.filter((c) => !(skipFeatureCases && c.feature));
  const expectedSamples = protocol.rounds * protocol.measuredPerCasePerRound;
  const problems = [];

  for (const r of rounds) {
    if (r.schema !== 'cep-vision-round/1') {
      throw new Error(`round ${r.round}: unexpected schema ${r.schema}`);
    }
    if (r.engineId !== engine.id) {
      throw new Error(`round ${r.round} belongs to engine ${r.engineId}, not ${engine.id}`);
    }
  }
  if (rounds.length < protocol.rounds) {
    problems.push(`missing rounds: ${rounds.length} of ${protocol.rounds}`);
  }

  const byCase = new Map(caseDefs.map((c) => [c.id, []]));
  for (const r of [...rounds].sort((a, b) => a.round - b.round)) {
    for (const s of r.samples) {
      if (byCase.has(s.caseId)) {
        byCase.get(s.caseId).push(s);
      }
    }
  }

  const cases = [];
  const zeroMedianCases = [];
  const shortCases = [];
  for (const def of caseDefs) {
    const samples = byCase.get(def.id);
    const decisions = samples.map((s) => ({ ...classify(def, s, tolerances), reason: s.reason, error: s.error }));
    const measured = samples.filter((s) => s.measured);
    const firstError = samples.find((s) => s.error);
    const reference = decisions.find((d, i) => samples[i].measured) || decisions[0] || null;
    const matchMs = measured.map((s) => s.totalMs - s.captureMs);
    if (measured.length < expectedSamples) {
      shortCases.push(`${def.id} (${measured.length})`);
    }
    const ratio = madRatio(matchMs);
    if (ratio === Infinity) {
      zeroMedianCases.push(def.id);
    }
    cases.push({
      caseId: def.id,
      reason: reference ? reference.reason : null,
      clickPoint: reference ? reference.clickPoint : null,
      scale: reference ? reference.scale : null,
      positionError: reference ? round3(reference.positionError) : null,
      outcome: firstError ? 'failure' : (reference ? reference.outcome : 'failure'),
      decisionsIdentical: decisions.length > 0 && decisions.every((d) => sameDecision(d, decisions[0])),
      timing: {
        warmMedianMs: round3(median(matchMs)),
        warmP95Ms: round3(percentile(matchMs, 95)),
        warmMad: round3(mad(matchMs)),
        samples: measured.length,
      },
      error: firstError ? firstError.error : null,
      captureMedianMs: round3(median(measured.map((s) => s.captureMs))),
      debugSha256: null,
      _madRatio: ratio,
      _lane: def.lane,
      _split: scenarios.get(def.scenario) ? scenarios.get(def.scenario).split : 'dev',
    });
  }
  if (shortCases.length > 0) {
    const shown = shortCases.slice(0, 5).join(', ');
    const more = shortCases.length > 5 ? `, … ${shortCases.length - 5} more` : '';
    problems.push(`${shortCases.length} cases with fewer than ${expectedSamples} samples: ${shown}${more}`);
  }
  if (zeroMedianCases.length > 0) {
    problems.push(`zero median with MAD > 0: ${zeroMedianCases.join(', ')}`);
  }

  // per-lane outcome counts, dev and held-out separately
  const lanes = {};
  for (const lane of LANES) {
    lanes[lane] = { dev: emptyCounts(), heldout: emptyCounts() };
  }
  for (const c of cases) {
    lanes[c._lane][c._split][c.outcome] += 1;
  }

  // warm timing: median over the lane's cases of the per-case values
  const perLane = {};
  for (const lane of LANES) {
    const laneCases = cases.filter((c) => c._lane === lane && c.timing.samples > 0);
    perLane[lane] = {
      medianMs: round3(median(laneCases.map((c) => c.timing.warmMedianMs))),
      p95Ms: round3(median(laneCases.map((c) => c.timing.warmP95Ms))),
    };
  }
  const timed = cases.filter((c) => c.timing.samples > 0);
  const finiteRatios = timed.map((c) => c._madRatio).filter((r) => Number.isFinite(r));
  const allCases = {
    medianMs: round3(median(timed.map((c) => c.timing.warmMedianMs))),
    p95Ms: round3(median(timed.map((c) => c.timing.warmP95Ms))),
    madRatio: round3(median(finiteRatios)),
  };
  // A case is stable when MAD ≤ max(maxMadRatio × median, minMadMs): the absolute
  // floor keeps sub-millisecond calls (refusals) from failing on timer jitter.
  const minMadMs = variability.minMadMs || 0;
  const within = timed.filter((c) => c._madRatio !== null && Number.isFinite(c._madRatio)
    && c.timing.warmMad <= Math.max(variability.maxMadRatio * c.timing.warmMedianMs, minMadMs) + 1e-9).length;
  const casesWithinThreshold = cases.length === 0 ? 0 : within / cases.length;
  if (casesWithinThreshold < variability.minCaseShare) {
    problems.push(`warm variability: ${(casesWithinThreshold * 100).toFixed(1)} % of cases within `
      + `MAD ≤ max(${variability.maxMadRatio} × median, ${minMadMs} ms), need ${variability.minCaseShare * 100} %`);
  }

  const coldMs = rounds.map((r) => r.cold.totalMs - r.cold.captureMs);
  const coldRatio = madRatio(coldMs);
  if (coldRatio === null || coldRatio > variability.coldMaxMadRatio) {
    problems.push(`cold variability: MAD/median ${coldRatio === Infinity ? 'undefined (zero median)' : round3(coldRatio)} `
      + `> ${variability.coldMaxMadRatio}`);
  }

  const peakRssBytes = rounds.length ? Math.max(...rounds.map((r) => r.rss.maxRss)) : 0;
  const rssGrowthBytes = rounds.length ? Math.max(...rounds.map((r) => r.rss.afterLastRep - r.rss.afterFirstRep)) : 0;

  const hardIds = new Set(gate.hardLane || []);
  const safetyFindings = cases.filter((c) => isUnsafe(c._lane, c.outcome)).map((c) => c.caseId);

  const report = {
    schema: 'cep-vision-report/1',
    runId: run.runId,
    status: problems.length === 0 ? 'complete' : 'inconclusive',
    statusReason: problems.join('; '),
    engine,
    environment,
    corpus: { version: manifest.version, manifestSha256: run.manifestSha256 },
    gate: { version: gate.version, sha256: run.gateSha256 },
    protocol: {
      rounds: protocol.rounds,
      warmupPerCase: protocol.warmupPerCase,
      measuredPerCasePerRound: protocol.measuredPerCasePerRound,
      seed: protocol.seed,
      pairedWith: run.pairedWith || null,
      roundOrder: run.roundOrder || [],
      skipFeatureCases,
      resourceRunId: run.resourceRunId || null,
    },
    cases: cases.map(({ _madRatio, _lane, _split, ...rest }) => rest),
    summary: {
      lanes,
      hardLane: {
        size: hardIds.size,
        correct: cases.filter((c) => hardIds.has(c.caseId) && c.outcome === 'correct').length,
      },
      cold: {
        medianMs: round3(median(coldMs)),
        p95Ms: round3(percentile(coldMs, 95)),
        madRatio: round3(coldRatio),
        samples: coldMs.length,
      },
      warm: { perLane, allCases },
      memory: { peakRssBytes, rssGrowthBytes },
      variability: {
        casesWithinThreshold: round3(casesWithinThreshold),
        threshold: variability.maxMadRatio,
        minMadMs,
        coldMadRatio: round3(coldRatio),
        coldThreshold: variability.coldMaxMadRatio,
      },
      safetyFindings,
    },
  };
  return report;
}

function fmt(value, unit = '') {
  return value === null || value === undefined ? 'n/a' : `${value}${unit}`;
}

/** Human-readable summary, in the order contracts/bench-report.md lists. */
export function renderSummary(report, manifest) {
  const lines = [];
  const laneOf = new Map((manifest ? manifest.cases : []).map((c) => [c.id, c.lane]));
  const s = report.summary;
  lines.push(`# Vision bench report: ${report.engine.id} (${report.runId})`, '');
  lines.push(`**Status**: ${report.status}${report.statusReason ? ` (${report.statusReason})` : ''}`, '');
  lines.push(`**Engine**: ${report.engine.package} ${report.engine.version} (kind ${report.engine.kind}); `
    + `corpus ${report.corpus.version}, gate version ${report.gate.version}`, '');
  lines.push('## Outcomes per lane', '');
  lines.push(`| Lane | Split | ${OUTCOMES.join(' | ')} |`);
  lines.push(`|---|---|${OUTCOMES.map(() => '---:').join('|')}|`);
  for (const lane of LANES) {
    for (const split of ['dev', 'heldout']) {
      const counts = s.lanes[lane][split];
      lines.push(`| ${lane} | ${split} | ${OUTCOMES.map((o) => counts[o]).join(' | ')} |`);
    }
  }
  lines.push('', `Hard lane: ${s.hardLane.correct} of ${s.hardLane.size} correct.`, '');
  lines.push('## Non-correct cases', '');
  const bad = report.cases.filter((c) => c.outcome !== 'correct');
  if (bad.length === 0) {
    lines.push('None.');
  } else {
    lines.push('| Case | Lane | Outcome | Reason | Position error (px) | Unsafe |');
    lines.push('|---|---|---|---|---:|---|');
    for (const c of bad) {
      const unsafe = s.safetyFindings.includes(c.caseId) ? '**unsafe**' : '';
      lines.push(`| ${c.caseId} | ${laneOf.get(c.caseId) || ''} | ${c.outcome} | ${c.reason ?? c.error?.kind ?? ''} `
        + `| ${fmt(c.positionError)} | ${unsafe} |`);
    }
  }
  lines.push('', '## Timing (match time, capture excluded)', '');
  lines.push('| Measure | Median (ms) | p95 (ms) | MAD/median |');
  lines.push('|---|---:|---:|---:|');
  lines.push(`| cold (${s.cold.samples} samples) | ${fmt(s.cold.medianMs)} | ${fmt(s.cold.p95Ms)} | ${fmt(s.cold.madRatio)} |`);
  lines.push(`| warm, all cases | ${fmt(s.warm.allCases.medianMs)} | ${fmt(s.warm.allCases.p95Ms)} | ${fmt(s.warm.allCases.madRatio)} |`);
  for (const lane of LANES) {
    lines.push(`| warm, ${lane} | ${fmt(s.warm.perLane[lane].medianMs)} | ${fmt(s.warm.perLane[lane].p95Ms)} | |`);
  }
  lines.push('', `Warm variability: ${fmt(s.variability.casesWithinThreshold)} of cases within MAD/median ≤ `
    + `${s.variability.threshold}; cold MAD/median ${fmt(s.variability.coldMadRatio)} (≤ ${s.variability.coldThreshold}).`);
  lines.push('', '## Memory', '');
  lines.push(`Peak RSS ${s.memory.peakRssBytes} bytes; RSS growth over a round ${s.memory.rssGrowthBytes} bytes.`);
  lines.push('', '## Image size', '');
  lines.push(`${fmt(report.environment.imageSizeBytes, ' bytes')}`);
  lines.push('', '## Environment', '');
  for (const [key, value] of Object.entries(report.environment)) {
    lines.push(`- ${key}: \`${value}\``);
  }
  lines.push('');
  return lines.join('\n');
}

/** Baseline safety findings (contracts/gate.md): case, outcome, wrong point, screenshot hash. */
export function renderSafetyFindings(report, manifest) {
  const defs = new Map(manifest.cases.map((c) => [c.id, c]));
  const lines = [`# Baseline safety findings (${report.runId})`, ''];
  const findings = report.cases.filter((c) => report.summary.safetyFindings.includes(c.caseId));
  if (findings.length === 0) {
    lines.push('None: the baseline made no wrong click and refused every absent, ambiguous and invalid case.', '');
    return lines.join('\n');
  }
  lines.push('Information for the maintainer before the gate is frozen. These cases stay in the corpus; G2/G3 apply',
    'unchanged, so a refresh that repeats one fails.', '');
  lines.push('| Case | Lane | Outcome | Reason | Point | Screenshot sha256 |');
  lines.push('|---|---|---|---|---|---|');
  for (const c of findings) {
    const def = defs.get(c.caseId);
    const point = c.clickPoint ? `(${c.clickPoint.x}, ${c.clickPoint.y})` : '';
    lines.push(`| ${c.caseId} | ${def.lane} | ${c.outcome} | ${c.reason ?? ''} | ${point} | ${def.screenshot.sha256} |`);
  }
  lines.push('');
  return lines.join('\n');
}

/**
 * Repeatability of two baseline reports (contracts/gate.md): identical decisions
 * per case, all-cases warm median and cold median of run 2 within ± maxRatioDelta
 * of run 1.
 */
export function repeatability(first, second, maxRatioDelta) {
  const errors = [];
  const secondCases = new Map(second.cases.map((c) => [c.caseId, c]));
  for (const c of first.cases) {
    const other = secondCases.get(c.caseId);
    if (!other || !sameDecision(c, other)) {
      errors.push(`case ${c.caseId}: decision differs`);
    }
  }
  if (first.cases.length !== second.cases.length) {
    errors.push('case sets differ');
  }
  const warmDelta = Math.abs(second.summary.warm.allCases.medianMs / first.summary.warm.allCases.medianMs - 1);
  const coldDelta = Math.abs(second.summary.cold.medianMs / first.summary.cold.medianMs - 1);
  if (!(warmDelta <= maxRatioDelta)) {
    errors.push(`warm median differs by ${(warmDelta * 100).toFixed(1)} %`);
  }
  if (!(coldDelta <= maxRatioDelta)) {
    errors.push(`cold median differs by ${(coldDelta * 100).toFixed(1)} %`);
  }
  return { ok: errors.length === 0, errors, warmDelta, coldDelta };
}

// ---------------------------------------------------------------------------
// CLI
// ---------------------------------------------------------------------------

function readJson(file) {
  return JSON.parse(fs.readFileSync(file, 'utf8'));
}

function parseArgs(argv) {
  const opts = {};
  const positional = [];
  for (let i = 0; i < argv.length; i += 1) {
    if (argv[i].startsWith('--')) {
      opts[argv[i].slice(2)] = argv[i + 1];
      i += 1;
    } else {
      positional.push(argv[i]);
    }
  }
  return { opts, positional };
}

function main(argv) {
  const [command, ...rest] = argv;
  const { opts, positional } = parseArgs(rest);
  if (command === 'report') {
    const manifest = readJson(opts.manifest);
    const gate = readJson(opts.gate);
    const engine = readJson(opts.engine);
    const environment = readJson(opts.environment);
    const run = readJson(opts.run);
    const rounds = positional.map(readJson);
    const report = mergeRounds(rounds, manifest, gate, engine, environment, run);
    fs.mkdirSync(opts.out, { recursive: true });
    fs.writeFileSync(path.join(opts.out, 'report.json'), `${JSON.stringify(report, null, 2)}\n`);
    fs.writeFileSync(path.join(opts.out, 'summary.md'), renderSummary(report, manifest));
    if (engine.kind === 'baseline') {
      fs.writeFileSync(path.join(opts.out, 'safety-findings.md'), renderSafetyFindings(report, manifest));
    }
    console.log(`${engine.id}: ${report.status}${report.statusReason ? ` (${report.statusReason})` : ''}`);
    return report.status === 'complete' ? 0 : 2;
  }
  if (command === 'repeat') {
    const result = repeatability(readJson(positional[0]), readJson(positional[1]), Number(opts['max-ratio-delta'] ?? 0.10));
    console.log(result.ok ? 'repeatable' : `not repeatable:\n  ${result.errors.join('\n  ')}`);
    console.log(`warm delta ${(result.warmDelta * 100).toFixed(1)} %, cold delta ${(result.coldDelta * 100).toFixed(1)} %`);
    return result.ok ? 0 : 1;
  }
  console.error('usage: merge.mjs report … | merge.mjs repeat REPORT1 REPORT2');
  return 64;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === path.resolve(process.argv[1])) {
  process.exitCode = main(process.argv.slice(2));
}
