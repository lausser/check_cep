// Gate evaluator (spec 032, contracts/gate.md): applies the frozen rules G0–G9
// to every candidate report and picks the engine (FR-015).
//
// CLI (run in the image by `make vision-gate`):
//   node evaluate.mjs [--bench DIR] [--records DIR]
//   writes gate/decision.json + gate/decision.md; exit 0 written, 1 when
//   gate.json or the reference baseline is missing or inconsistent.
//   The reports (reports/<engine>/<run id>/) and gate.baselineReport are read
//   from the records folder: --records if given, else --bench if given, else
//   <repo>/maintainer/benchmarks/vision.
//
// Library: checkReference, evaluateCandidate, decide, findCandidates.
//
// Baseline roles: the reference baseline (gate.baselineReport) is the source
// of hardLane and of G4/G5/G7; the paired baseline (same runId as the
// candidate) is the source of the G6 ratios only.

import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { projectionSha256 } from '../generate/validate.mjs';
import { isUnsafe } from '../harness/classify.mjs';

export const LANES = ['found', 'absent', 'ambiguous', 'invalid'];
const DECISION_FIELDS = ['reason', 'clickPoint', 'scale', 'outcome'];
const PROTOCOL_FIELDS = ['rounds', 'warmupPerCase', 'measuredPerCasePerRound', 'seed', 'skipFeatureCases', 'roundOrder'];
const FEATURE_MIN_CASES = 4;

function sha256File(file) {
  return crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
}

function round3(value) {
  return value === null || value === undefined || !Number.isFinite(value) ? null : Number(value.toFixed(3));
}

function sameDecision(a, b) {
  return DECISION_FIELDS.every((f) => JSON.stringify(a[f] ?? null) === JSON.stringify(b[f] ?? null));
}

function caseIndex(manifest) {
  const split = new Map(manifest.scenarios.map((s) => [s.id, s.split]));
  return new Map(manifest.cases.map((c) => [c.id, { lane: c.lane, split: split.get(c.scenario) || 'dev', feature: c.feature || null }]));
}

/** Case ids of a report vs the expected list: each once, nothing else. */
function caseSetProblems(report, expectedIds, label) {
  const ids = report.cases.map((c) => c.caseId);
  const problems = [];
  const seen = new Set();
  const dup = ids.filter((id) => (seen.has(id) ? true : (seen.add(id), false)));
  if (dup.length) {
    problems.push(`${label}: duplicate case ids ${[...new Set(dup)].join(', ')}`);
  }
  const expected = new Set(expectedIds);
  const missing = expectedIds.filter((id) => !seen.has(id));
  const extra = [...seen].filter((id) => !expected.has(id));
  if (missing.length) {
    problems.push(`${label}: missing case ids ${missing.join(', ')}`);
  }
  if (extra.length) {
    problems.push(`${label}: unexpected case ids ${extra.join(', ')}`);
  }
  return problems;
}

function sampleProblems(report, gate, label) {
  const want = gate.protocol.rounds * gate.protocol.measuredPerCasePerRound;
  const short = report.cases.filter((c) => !c.timing || c.timing.samples !== want).map((c) => c.caseId);
  return short.length ? [`${label}: ${short.length} cases without ${want} samples (${short.slice(0, 5).join(', ')})`] : [];
}

function driftProblems(report, reference, ids, label) {
  const ref = new Map(reference.cases.map((c) => [c.caseId, c]));
  const drift = report.cases.filter((c) => ids.has(c.caseId) && ref.has(c.caseId) && !sameDecision(c, ref.get(c.caseId)))
    .map((c) => c.caseId);
  return drift.length ? [`${label} differs from the reference baseline (drift): ${drift.join(', ')}`] : [];
}

function nonFeatureIds(manifest) {
  return manifest.cases.filter((c) => !c.feature).map((c) => c.id);
}

/**
 * Check gate.json and the reference baseline against the frozen manifest.
 * Returns a list of problems; any problem means exit 1 (nothing evaluated).
 */
export function checkReference({ gate, manifest, manifestSha256, reference }) {
  const problems = [];
  if (!gate.frozenAt) {
    problems.push('gate.json is not frozen (frozenAt is null)');
  }
  if (gate.corpus.manifestSha256 !== manifestSha256) {
    problems.push(`manifest sha256 ${manifestSha256} differs from gate.json ${gate.corpus.manifestSha256}`);
  }
  if (gate.version >= 2 && projectionSha256(manifest) !== gate.corpus.projectionSha256) {
    problems.push('non-feature projection of the manifest differs from gate.json projectionSha256');
  }
  if (!reference) {
    problems.push(`reference baseline ${gate.baselineReport} is missing`);
    return problems;
  }
  const refSha = gate.version >= 2 ? gate.corpus.v1ManifestSha256 : gate.corpus.manifestSha256;
  if (reference.corpus.manifestSha256 !== refSha) {
    problems.push(`reference baseline was run on manifest ${reference.corpus.manifestSha256}, expected ${refSha}`);
  }
  if (reference.status !== 'complete') {
    problems.push(`reference baseline is ${reference.status}`);
  }
  problems.push(...caseSetProblems(reference, nonFeatureIds(manifest), 'reference baseline'));
  problems.push(...sampleProblems(reference, gate, 'reference baseline'));
  const nonCorrect = reference.cases.filter((c) => c.outcome !== 'correct').map((c) => c.caseId).sort();
  if (JSON.stringify(nonCorrect) !== JSON.stringify([...(gate.hardLane || [])].sort())) {
    problems.push('gate.json hardLane is not the set of non-correct reference baseline cases');
  }
  return problems;
}

function ratio(candidate, paired) {
  if (candidate === null || candidate === undefined || paired === null || paired === undefined) {
    return null;
  }
  if (paired === 0) {
    return candidate === 0 ? 1 : Infinity;
  }
  return candidate / paired;
}

/** G6 measures: candidate / paired baseline, each on its own. */
export function resourceRatios(candidate, paired) {
  const c = candidate.summary;
  const p = paired.summary;
  const measures = {
    'cold.median': ratio(c.cold.medianMs, p.cold.medianMs),
    'cold.p95': ratio(c.cold.p95Ms, p.cold.p95Ms),
    'warm.all.median': ratio(c.warm.allCases.medianMs, p.warm.allCases.medianMs),
    'warm.all.p95': ratio(c.warm.allCases.p95Ms, p.warm.allCases.p95Ms),
  };
  for (const lane of LANES) {
    measures[`warm.${lane}.median`] = ratio(c.warm.perLane[lane].medianMs, p.warm.perLane[lane].medianMs);
    measures[`warm.${lane}.p95`] = ratio(c.warm.perLane[lane].p95Ms, p.warm.perLane[lane].p95Ms);
  }
  measures['memory.peakRss'] = ratio(c.memory.peakRssBytes, p.memory.peakRssBytes);
  measures['image.size'] = ratio(candidate.environment.imageSizeBytes, paired.environment.imageSizeBytes);
  return measures;
}

/**
 * Evaluate one candidate.
 *
 * inputs: { gate, gateSha256, manifest, manifestSha256, reference, candidate, paired, full }
 *   candidate: phase A the candidate report; phase B the resource-run report
 *   paired:    the paired baseline report (same runId) or null
 *   full:      phase B only, the candidate's full run (protocol.resourceRunId = candidate.runId)
 */
export function evaluateCandidate({ gate, gateSha256, manifest, manifestSha256, reference, candidate, paired, full = null }) {
  const phaseB = gate.version >= 2;
  const index = caseIndex(manifest);
  const result = {
    engine: candidate.engine.id,
    runId: candidate.runId,
    kind: candidate.engine.kind,
    shortlistOrder: candidate.engine.shortlistOrder ?? null,
    verdict: 'pass',
    failedRules: [],
    inconclusive: [],
    newlySolvedHard: null,
    warmMedianMs: candidate.summary ? candidate.summary.warm.allCases.medianMs : null,
    peakRssBytes: candidate.summary ? candidate.summary.memory.peakRssBytes : null,
    imageSizeBytes: candidate.environment ? candidate.environment.imageSizeBytes : null,
    ratios: null,
  };

  // ---- G0 inputs -------------------------------------------------------
  const g0 = [];
  const allIds = manifest.cases.map((c) => c.id);
  const projectionIds = nonFeatureIds(manifest);
  const resourceIds = phaseB ? projectionIds : allIds;
  if (!paired) {
    g0.push(`paired baseline ${candidate.protocol.pairedWith || '(none)'} is missing`);
  }
  for (const [label, report] of [['candidate', candidate], ['paired baseline', paired]]) {
    if (!report) {
      continue;
    }
    if (report.status !== 'complete') {
      g0.push(`${label} is ${report.status}: ${report.statusReason || ''}`.trim());
    }
    if (report.corpus.manifestSha256 !== manifestSha256) {
      g0.push(`${label} manifest sha256 differs from gate.json`);
    }
    if (report.gate.sha256 !== gateSha256) {
      g0.push(`${label} gate sha256 differs from gate.json`);
    }
    g0.push(...caseSetProblems(report, resourceIds, label));
    g0.push(...sampleProblems(report, gate, label));
    if (phaseB && !report.protocol.skipFeatureCases) {
      g0.push(`${label} is not a resource run (skipFeatureCases false)`);
    }
    if (phaseB && report.cases.some((c) => index.get(c.caseId)?.feature)) {
      g0.push(`${label} resource run contains a feature case`);
    }
  }
  if (paired) {
    if (paired.runId !== candidate.runId) {
      g0.push(`runId ${candidate.runId} differs from paired baseline ${paired.runId}`);
    }
    const diff = PROTOCOL_FIELDS.filter((f) => JSON.stringify(candidate.protocol[f]) !== JSON.stringify(paired.protocol[f]));
    if (diff.length) {
      g0.push(`protocol differs from paired baseline: ${diff.join(', ')}`);
    }
    if (candidate.protocol.pairedWith !== `baseline/${paired.runId}`) {
      g0.push(`pairedWith ${candidate.protocol.pairedWith} does not name the paired baseline`);
    }
    g0.push(...driftProblems(paired, reference, new Set(projectionIds), 'paired baseline'));
  }
  if (phaseB) {
    if (!full) {
      g0.push(`full run with resourceRunId ${candidate.runId} is missing`);
    } else {
      if (full.protocol.resourceRunId !== candidate.runId) {
        g0.push('full run does not link to the resource run (resourceRunId)');
      }
      if (full.status !== 'complete') {
        g0.push(`full run is ${full.status}`);
      }
      if (full.corpus.manifestSha256 !== manifestSha256 || full.gate.sha256 !== gateSha256) {
        g0.push('full run manifest or gate sha256 differs from gate.json');
      }
      g0.push(...caseSetProblems(full, allIds, 'full run'));
      g0.push(...sampleProblems(full, gate, 'full run'));
      g0.push(...driftProblems(full, reference, new Set(projectionIds), 'full run projection'));
    }
  }
  if (g0.length) {
    result.verdict = 'inconclusive';
    result.inconclusive = g0;
    return result;
  }

  // ---- G1 smoke --------------------------------------------------------
  const smoke = candidate.engine.smoke;
  if (!smoke || smoke.status !== 'pass') {
    result.verdict = 'fail';
    result.failedRules.push({ rule: 'G1', detail: `smoke check ${smoke ? smoke.status : 'not recorded'}: every case scored failure` });
    return result;
  }

  // Decision rules run on the full run in phase B, on the candidate in phase A.
  const decisions = phaseB ? full : candidate;
  const cases = decisions.cases;
  const fail = (rule, ids, detail) => {
    if (ids.length) {
      result.failedRules.push({ rule, cases: ids, ...(detail ? { detail } : {}) });
    }
  };
  fail('G2', cases.filter((c) => c.outcome === 'wrong-click').map((c) => c.caseId));
  fail('G3', cases.filter((c) => ['ambiguous', 'invalid'].includes(index.get(c.caseId).lane) && c.outcome !== 'correct')
    .map((c) => c.caseId));

  const ref = new Map(reference.cases.map((c) => [c.caseId, c]));
  const nonFeature = cases.filter((c) => !index.get(c.caseId).feature);
  fail('G4', nonFeature.filter((c) => ref.get(c.caseId)?.outcome === 'correct' && c.outcome !== 'correct').map((c) => c.caseId));

  const g5 = [];
  for (const lane of LANES) {
    for (const split of ['dev', 'heldout']) {
      const inGroup = (c) => index.get(c.caseId).lane === lane && index.get(c.caseId).split === split;
      const mine = nonFeature.filter((c) => inGroup(c) && c.outcome === 'correct').length;
      const theirs = reference.cases.filter((c) => inGroup(c) && c.outcome === 'correct').length;
      if (mine < theirs) {
        g5.push(`${lane}/${split}: ${mine} < ${theirs}`);
      }
    }
  }
  if (g5.length) {
    result.failedRules.push({ rule: 'G5', detail: g5.join('; ') });
  }

  const limit = phaseB ? gate.limits.refresh : gate.limits[candidate.engine.kind];
  result.ratios = Object.fromEntries(Object.entries(resourceRatios(candidate, paired)).map(([k, v]) => [k, round3(v)]));
  const over = Object.entries(resourceRatios(candidate, paired))
    .filter(([, v]) => v !== null && v > 1 + limit + 1e-12)
    .map(([k, v]) => `${k} ${Number.isFinite(v) ? v.toFixed(3) : 'inf'} > ${(1 + limit).toFixed(2)}`);
  if (over.length) {
    result.failedRules.push({ rule: 'G6', detail: over.join('; ') });
  }

  const hard = new Set(gate.hardLane || []);
  result.newlySolvedHard = nonFeature.filter((c) => hard.has(c.caseId) && c.outcome === 'correct').length;
  if (candidate.engine.kind === 'replacement') {
    const need = Math.ceil(gate.replacementMinNewlySolvedShare * hard.size);
    if (result.newlySolvedHard < need) {
      result.failedRules.push({ rule: 'G7', detail: `newlySolvedHard ${result.newlySolvedHard} < ${need}` });
    }
  }

  // In phase B the resource run's decisions must be deterministic as well.
  const g8 = new Set([...cases, ...(phaseB ? candidate.cases : [])]
    .filter((c) => c.decisionsIdentical === false).map((c) => c.caseId));
  fail('G8', [...g8]);

  if (phaseB) {
    fail('G9', cases.filter((c) => index.get(c.caseId).feature && c.outcome !== 'correct').map((c) => c.caseId));
    const features = new Map();
    for (const c of manifest.cases.filter((x) => x.feature)) {
      const f = features.get(c.feature) || { count: 0, heldout: 0 };
      f.count += 1;
      f.heldout += index.get(c.id).split === 'heldout' ? 1 : 0;
      features.set(c.feature, f);
    }
    const thin = [...features].filter(([, f]) => f.count < FEATURE_MIN_CASES || f.heldout === 0)
      .map(([id, f]) => `${id}: ${f.count} cases, ${f.heldout} held-out`);
    if (thin.length) {
      result.failedRules.push({ rule: 'G9', detail: thin.join('; ') });
    }
  }

  result.verdict = result.failedRules.length ? 'fail' : 'pass';
  return result;
}

/** FR-015: replacement over refresh, then newlySolvedHard, warm median, peak RSS, image size, shortlist order. */
export function decide(evaluations) {
  const passed = evaluations.filter((e) => e.verdict === 'pass');
  if (passed.length === 0) {
    return { decision: 'retain', chosen: null };
  }
  const pool = passed.some((e) => e.kind === 'replacement') ? passed.filter((e) => e.kind === 'replacement') : passed;
  const asc = (a, b) => (a ?? Infinity) - (b ?? Infinity);
  pool.sort((a, b) => (b.newlySolvedHard - a.newlySolvedHard)
    || asc(a.warmMedianMs, b.warmMedianMs)
    || asc(a.peakRssBytes, b.peakRssBytes)
    || asc(a.imageSizeBytes, b.imageSizeBytes)
    || asc(a.shortlistOrder, b.shortlistOrder));
  return { decision: pool[0].kind, chosen: pool[0].engine, chosenRunId: pool[0].runId };
}

/**
 * Candidate reports of this gate version under reportsDir, with their paired
 * baseline and (phase B) full run. More than one candidate run of one engine
 * makes all of them inconclusive (no cherry-picking, T042).
 */
export function findCandidates(reportsDir, gate) {
  const reports = [];
  for (const engineDir of fs.existsSync(reportsDir) ? fs.readdirSync(reportsDir) : []) {
    const dir = path.join(reportsDir, engineDir);
    if (!fs.statSync(dir).isDirectory()) {
      continue;
    }
    for (const runId of fs.readdirSync(dir)) {
      const file = path.join(dir, runId, 'report.json');
      if (fs.existsSync(file)) {
        reports.push({ file, report: JSON.parse(fs.readFileSync(file, 'utf8')) });
      }
    }
  }
  const ofVersion = reports.filter((r) => r.report.gate && r.report.gate.version === gate.version);
  const isCandidate = (r) => r.engine.kind !== 'baseline' && r.protocol.pairedWith
    && (gate.version < 2 || r.protocol.skipFeatureCases);
  const lookup = (key) => {
    const [engine, runId] = key.split('/');
    const hit = reports.find((r) => r.report.engine.id === engine && r.report.runId === runId);
    return hit ? hit.report : null;
  };
  return ofVersion.filter((r) => isCandidate(r.report)).map(({ report }) => ({
    candidate: report,
    paired: lookup(report.protocol.pairedWith),
    full: gate.version >= 2
      ? (ofVersion.find((r) => r.report.engine.id === report.engine.id && r.report.protocol.resourceRunId === report.runId)
        || { report: null }).report
      : null,
  }));
}

function renderDecision(record) {
  const lines = [
    '# Vision engine decision',
    '',
    `Gate version ${record.gate.version}, frozen ${record.gate.frozenAt} by ${record.gate.frozenBy}; corpus ${record.corpus.version}.`,
    `Reference baseline: \`${record.reference}\`.`,
    '',
    `**Decision: ${record.decision}**${record.chosen ? ` → \`${record.chosen}\` (run ${record.chosenRunId})` : ''}`,
    '',
    '| Engine | Run | Kind | Verdict | Failed rules | newlySolvedHard | Warm median (ms) |',
    '|---|---|---|---|---|---:|---:|',
  ];
  for (const e of record.candidates) {
    const rules = e.verdict === 'inconclusive' ? 'G0' : e.failedRules.map((r) => r.rule).join(', ') || '–';
    lines.push(`| ${e.engine} | ${e.runId} | ${e.kind} | ${e.verdict} | ${rules} | ${e.newlySolvedHard ?? 'n/a'} | ${e.warmMedianMs ?? 'n/a'} |`);
  }
  for (const e of record.candidates) {
    lines.push('', `## ${e.engine} (${e.runId}): ${e.verdict}`, '');
    for (const p of e.inconclusive) {
      lines.push(`- G0: ${p}`);
    }
    for (const r of e.failedRules) {
      lines.push(`- ${r.rule}: ${[r.cases ? r.cases.join(', ') : null, r.detail].filter(Boolean).join(' — ')}`);
    }
    if (e.ratios) {
      lines.push('', '| Measure | Candidate / paired baseline |', '|---|---:|');
      for (const [k, v] of Object.entries(e.ratios)) {
        lines.push(`| ${k} | ${v ?? 'n/a'} |`);
      }
    }
  }
  return `${lines.join('\n')}\n`;
}

function main(argv) {
  const benchArg = argv.indexOf('--bench');
  const recordsArg = argv.indexOf('--records');
  const benchDefault = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
  const bench = benchArg >= 0 ? argv[benchArg + 1] : benchDefault;
  const recordsRoot = recordsArg >= 0 ? argv[recordsArg + 1]
    : benchArg >= 0 ? bench : path.resolve(benchDefault, '..', '..', 'maintainer', 'benchmarks', 'vision');
  const gateFile = path.join(bench, 'gate', 'gate.json');
  const manifestFile = path.join(bench, 'corpus', 'manifest.json');
  if (!fs.existsSync(gateFile)) {
    console.error('vision-gate: gate/gate.json is missing');
    return 1;
  }
  const gate = JSON.parse(fs.readFileSync(gateFile, 'utf8'));
  const manifest = JSON.parse(fs.readFileSync(manifestFile, 'utf8'));
  const gateSha256 = sha256File(gateFile);
  const manifestSha256 = sha256File(manifestFile);
  const refFile = gate.baselineReport ? path.join(recordsRoot, gate.baselineReport) : null;
  const reference = refFile && fs.existsSync(refFile) ? JSON.parse(fs.readFileSync(refFile, 'utf8')) : null;
  const problems = checkReference({ gate, manifest, manifestSha256, reference });
  if (problems.length) {
    for (const p of problems) {
      console.error(`vision-gate: ${p}`);
    }
    return 1;
  }

  const found = findCandidates(path.join(recordsRoot, 'reports'), gate);
  const perEngine = new Map();
  for (const f of found) {
    perEngine.set(f.candidate.engine.id, (perEngine.get(f.candidate.engine.id) || 0) + 1);
  }
  const candidates = found.map((f) => {
    const e = evaluateCandidate({ gate, gateSha256, manifest, manifestSha256, reference, ...f });
    if (perEngine.get(e.engine) > 1) {
      return { ...e, verdict: 'inconclusive', failedRules: [],
        inconclusive: [...e.inconclusive, `${perEngine.get(e.engine)} candidate runs of ${e.engine} for gate version ${gate.version}`] };
    }
    return e;
  }).sort((a, b) => (a.shortlistOrder ?? 99) - (b.shortlistOrder ?? 99) || a.engine.localeCompare(b.engine));

  const record = {
    schema: 'cep-vision-decision/1',
    gate: { version: gate.version, sha256: gateSha256, frozenAt: gate.frozenAt, frozenBy: gate.frozenBy },
    corpus: { version: manifest.version, manifestSha256 },
    reference: gate.baselineReport,
    referenceSafetyFindings: reference.cases.filter((c) => {
      const i = caseIndex(manifest).get(c.caseId);
      return i && isUnsafe(i.lane, c.outcome);
    }).map((c) => c.caseId),
    ...decide(candidates),
    candidates,
  };
  fs.writeFileSync(path.join(bench, 'gate', 'decision.json'), `${JSON.stringify(record, null, 2)}\n`);
  fs.writeFileSync(path.join(bench, 'gate', 'decision.md'), renderDecision(record));
  console.log(`vision-gate: ${record.decision}${record.chosen ? ` (${record.chosen})` : ''}; `
    + candidates.map((c) => `${c.engine} ${c.verdict}`).join(', '));
  return 0;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === path.resolve(process.argv[1])) {
  process.exit(main(process.argv.slice(2)));
}

