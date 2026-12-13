// Corpus manifest validator (spec 032, contracts/corpus-manifest.md,
// data-model.md Scenario/Case).
//
// CLI:
//   node validate.mjs [--manifest corpus/manifest.json] [--no-hashes] [--no-coverage]
//   node validate.mjs projection MANIFEST
//   node validate.mjs extends V1_MANIFEST V2_MANIFEST
// Exit 0 ok, 1 errors listed.

import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

export const REQUIRED_CASE_TYPES = ['similar-colors', 'similar-shapes', 'scale', 'region', 'click-offset', 'crowded'];
export const DESCRIPTIVE_CASE_TYPES = ['theme', 'anti-aliasing', 'occlusion', 'photo-detail', 'face', 'map-icon', 'rescan'];
export const INVALID_REASONS = ['invalid-template', 'unreadable-template', 'invalid-size', 'invalid-region', 'invalid-options'];
export const LANES = ['found', 'absent', 'ambiguous', 'invalid'];
export const OPTION_KEYS = ['region', 'fullPage', 'scales', 'clickOffset', 'confidence', 'ambiguityGap', 'maxCandidates'];
export const HARNESS_FILES = ['playwright.config.ts', 'bench.test.ts', 'package.json'];
const REDISTRIBUTABLE = /^(public-domain|project-own|CC0-1\.0|CC-BY(-SA)?-[0-9.]+|MIT|Apache-2\.0|BSD-[23]-Clause)$/;
const ID_PATTERN = /^[a-z0-9-]+$/;
const DEFAULTS = { heldOutMinPerLane: 4, heldOutShareMin: 0.20, heldOutShareMax: 0.35, featureMinCases: 4 };

export function sha256File(file) {
  return crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
}

/** Canonical JSON: object keys sorted recursively, no whitespace. */
export function canonicalJson(value) {
  if (Array.isArray(value)) {
    return `[${value.map(canonicalJson).join(',')}]`;
  }
  if (value && typeof value === 'object') {
    return `{${Object.keys(value).sort().map((k) => `${JSON.stringify(k)}:${canonicalJson(value[k])}`).join(',')}}`;
  }
  return JSON.stringify(value);
}

/** Non-feature projection (contracts/gate.md, Phase B): cases with feature = null, sorted by id. */
export function projectionCases(manifest) {
  return manifest.cases.filter((c) => !c.feature).sort((a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
}

export function projectionSha256(manifest) {
  return crypto.createHash('sha256').update(canonicalJson(projectionCases(manifest))).digest('hex');
}

function pngSize(file) {
  const buf = fs.readFileSync(file);
  if (buf.length < 24 || buf.toString('latin1', 1, 4) !== 'PNG') {
    return null;
  }
  return { width: buf.readUInt32BE(16), height: buf.readUInt32BE(20) };
}

function checkExpected(c, errors) {
  const e = c.expected;
  if (!e || typeof e !== 'object') {
    errors.push(`case ${c.id}: expected missing`);
    return;
  }
  const ok = {
    found: () => e.clickPoint && Number.isFinite(e.clickPoint.x) && Number.isFinite(e.clickPoint.y) && Number.isFinite(e.scale),
    absent: () => e.reason === 'not-found',
    ambiguous: () => e.reason === 'ambiguous',
    invalid: () => INVALID_REASONS.includes(e.reason),
  }[c.lane];
  if (ok && !ok()) {
    errors.push(`case ${c.id}: expected ${JSON.stringify(e)} does not match lane ${c.lane}`);
  }
}

/**
 * Validate a manifest. corpusDir is the directory of manifest.json (paths are
 * relative to it); repoRoot resolves scenario sources.
 */
export function validateManifest(manifest, corpusDir, { checkHashes = true, requireCoverage = true, repoRoot = null,
  limits = {} } = {}) {
  const lim = { ...DEFAULTS, ...limits };
  const errors = [];
  if (manifest.schema !== 'cep-vision-corpus/1') {
    errors.push(`schema must be cep-vision-corpus/1, got ${manifest.schema}`);
  }
  if (typeof manifest.version !== 'string' || !/^\d+\.\d+\.\d+$/.test(manifest.version)) {
    errors.push(`version must be semver, got ${manifest.version}`);
  }
  const scenarios = new Map();
  const splitBySource = new Map();
  for (const s of manifest.scenarios || []) {
    if (!ID_PATTERN.test(s.id || '')) errors.push(`scenario ${s.id}: id must match [a-z0-9-]+`);
    if (scenarios.has(s.id)) errors.push(`scenario ${s.id}: duplicate id`);
    scenarios.set(s.id, s);
    if (!['dev', 'heldout'].includes(s.split)) errors.push(`scenario ${s.id}: split must be dev or heldout`);
    if (!s.source) errors.push(`scenario ${s.id}: source missing`);
    if (!s.provenance) errors.push(`scenario ${s.id}: provenance missing`);
    if (!s.license) errors.push(`scenario ${s.id}: license missing`);
    if (!['ui', 'photo'].includes(s.family)) errors.push(`scenario ${s.id}: family must be ui or photo`);
    if (s.family === 'photo') {
      const o = s.origin;
      if (!o || !o.url || !o.author || !o.retrieved || !o.transform) {
        errors.push(`scenario ${s.id}: photo scenario needs origin { url, author, retrieved, transform }`);
      }
      if (!REDISTRIBUTABLE.test(s.license || '')) {
        errors.push(`scenario ${s.id}: licence ${s.license} does not allow redistribution`);
      }
    }
    // A source page shared by two scenarios must stay on one side of the split.
    if (s.source) {
      const other = splitBySource.get(s.source);
      if (other && other !== s.split) errors.push(`scenario ${s.id}: source ${s.source} used in dev and heldout (mixed split)`);
      splitBySource.set(s.source, s.split);
    }
    if (checkHashes && repoRoot && s.source) {
      const file = path.join(repoRoot, s.source);
      if (!fs.existsSync(file)) errors.push(`scenario ${s.id}: source ${s.source} not found`);
      else if (s.sha256 && sha256File(file) !== s.sha256) errors.push(`scenario ${s.id}: source hash mismatch`);
    }
    if (checkHashes && s.origin && s.origin.file) {
      const file = path.join(corpusDir, s.origin.file);
      if (!fs.existsSync(file)) errors.push(`scenario ${s.id}: photo ${s.origin.file} not found`);
      else if (s.origin.sha256 && sha256File(file) !== s.origin.sha256) errors.push(`scenario ${s.id}: photo hash mismatch`);
    }
  }

  const ids = new Set();
  const coverage = Object.fromEntries([...REQUIRED_CASE_TYPES, ...DESCRIPTIVE_CASE_TYPES].map((t) => [t, 0]));
  const invalidReasons = Object.fromEntries(INVALID_REASONS.map((r) => [r, 0]));
  const heldOutPerLane = Object.fromEntries(LANES.map((l) => [l, 0]));
  const features = new Map();
  let heldOut = 0;
  let nonFeature = 0;
  for (const c of manifest.cases || []) {
    if (ids.has(c.id)) errors.push(`case ${c.id}: duplicate id`);
    ids.add(c.id);
    const scenario = scenarios.get(c.scenario);
    if (!scenario) {
      errors.push(`case ${c.id}: unknown scenario ${c.scenario}`);
    }
    if (!new RegExp(`^${c.scenario}-\\d{2,}$`).test(c.id || '')) {
      errors.push(`case ${c.id}: id must be <scenario>-<nn>`);
    }
    if (!LANES.includes(c.lane)) errors.push(`case ${c.id}: unknown lane ${c.lane}`);
    for (const t of c.caseTypes || []) {
      if (!(t in coverage)) errors.push(`case ${c.id}: unknown case type ${t}`);
      else coverage[t] += 1;
    }
    if (!Array.isArray(c.caseTypes)) errors.push(`case ${c.id}: caseTypes must be an array`);
    for (const key of Object.keys(c.options || {})) {
      if (!OPTION_KEYS.includes(key)) errors.push(`case ${c.id}: unknown option ${key}`);
    }
    checkExpected(c, errors);
    if (c.lane === 'invalid' && c.expected && c.expected.reason in invalidReasons) {
      invalidReasons[c.expected.reason] += 1;
    }
    const shot = c.screenshot || {};
    const tpl = c.template || {};
    if (!shot.path || !shot.sha256 || !Number.isInteger(shot.width) || !Number.isInteger(shot.height)) {
      errors.push(`case ${c.id}: screenshot needs { path, sha256, width, height }`);
    }
    if (!tpl.path || !tpl.sha256) errors.push(`case ${c.id}: template needs { path, sha256 }`);
    for (const p of [shot.path, tpl.path]) {
      if (p && HARNESS_FILES.includes(path.basename(p))) errors.push(`case ${c.id}: file ${p} collides with a harness file`);
    }
    if (checkHashes) {
      for (const [label, ref] of [['screenshot', shot], ['template', tpl]]) {
        if (!ref.path) continue;
        const file = path.join(corpusDir, ref.path);
        if (!fs.existsSync(file)) {
          errors.push(`case ${c.id}: ${label} ${ref.path} not found${scenario && scenario.family === 'photo' ? ' (run make vision-corpus)' : ''}`);
        } else if (sha256File(file) !== ref.sha256) {
          errors.push(`case ${c.id}: ${label} ${ref.path} hash mismatch`);
        } else if (label === 'screenshot') {
          const size = pngSize(file);
          if (!size || size.width !== shot.width || size.height !== shot.height) {
            errors.push(`case ${c.id}: screenshot size differs from the manifest`);
          }
        }
      }
    }
    const isHeldOut = scenario && scenario.split === 'heldout';
    if (c.feature) {
      const f = features.get(c.feature) || { cases: 0, heldOut: 0 };
      f.cases += 1;
      if (isHeldOut) f.heldOut += 1;
      features.set(c.feature, f);
    } else {
      nonFeature += 1;
      if (isHeldOut) {
        heldOut += 1;
        if (c.lane in heldOutPerLane) heldOutPerLane[c.lane] += 1;
      }
    }
  }

  for (const [id, f] of features) {
    if (f.cases < lim.featureMinCases) errors.push(`feature ${id}: ${f.cases} cases, need ≥ ${lim.featureMinCases}`);
    if (f.heldOut < 1) errors.push(`feature ${id}: no case in a held-out scenario`);
  }

  if (requireCoverage) {
    for (const t of REQUIRED_CASE_TYPES) {
      if (coverage[t] < 1) errors.push(`coverage: required case type ${t} missing`);
    }
    for (const r of INVALID_REASONS) {
      if (invalidReasons[r] < 1) errors.push(`coverage: invalid reason ${r} missing`);
    }
    for (const l of LANES) {
      if (heldOutPerLane[l] < lim.heldOutMinPerLane) {
        errors.push(`held-out: lane ${l} has ${heldOutPerLane[l]} held-out cases, need ≥ ${lim.heldOutMinPerLane}`);
      }
    }
    const share = nonFeature === 0 ? 0 : heldOut / nonFeature;
    if (share < lim.heldOutShareMin || share > lim.heldOutShareMax) {
      errors.push(`held-out: ${(share * 100).toFixed(1)} % of cases, need ${lim.heldOutShareMin * 100}-${lim.heldOutShareMax * 100} %`);
    }
  }

  return { ok: errors.length === 0, errors, coverage, heldOutPerLane, invalidReasons,
    heldOutShare: nonFeature === 0 ? 0 : heldOut / nonFeature, cases: (manifest.cases || []).length };
}

/**
 * Corpus v2 may only extend v1 (contracts/gate.md, Phase B): the v2 projection
 * equals the v1 cases, referenced scenarios are unchanged and referenced files
 * re-hash to their v1 values.
 */
export function checkExtends(v1, v2, corpusDir, repoRoot = null) {
  const errors = [];
  const v1Cases = projectionCases({ cases: v1.cases.filter((c) => !c.feature) });
  const v2Projection = projectionCases(v2);
  if (canonicalJson(v1Cases) !== canonicalJson(v2Projection)) {
    const v2ById = new Map(v2Projection.map((c) => [c.id, c]));
    for (const c of v1Cases) {
      const other = v2ById.get(c.id);
      if (!other) errors.push(`case ${c.id}: missing in v2`);
      else if (canonicalJson(c) !== canonicalJson(other)) errors.push(`case ${c.id}: changed in v2`);
    }
    const v1Ids = new Set(v1Cases.map((c) => c.id));
    for (const c of v2Projection) {
      if (!v1Ids.has(c.id)) errors.push(`case ${c.id}: new non-feature case in v2`);
    }
  }
  const v2Scenarios = new Map(v2.scenarios.map((s) => [s.id, s]));
  for (const s of v1.scenarios) {
    if (!v1Cases.some((c) => c.scenario === s.id)) continue;
    const other = v2Scenarios.get(s.id);
    if (!other || canonicalJson(s) !== canonicalJson(other)) errors.push(`scenario ${s.id}: changed in v2`);
    if (repoRoot && s.sha256 && fs.existsSync(path.join(repoRoot, s.source))
        && sha256File(path.join(repoRoot, s.source)) !== s.sha256) {
      errors.push(`scenario ${s.id}: source file changed`);
    }
    if (s.origin && s.origin.file && s.origin.sha256) {
      const file = path.join(corpusDir, s.origin.file);
      if (!fs.existsSync(file) || sha256File(file) !== s.origin.sha256) errors.push(`scenario ${s.id}: photo changed`);
    }
  }
  for (const c of v1Cases) {
    for (const ref of [c.screenshot, c.template]) {
      const file = path.join(corpusDir, ref.path);
      if (!fs.existsSync(file) || sha256File(file) !== ref.sha256) errors.push(`case ${c.id}: file ${ref.path} changed`);
    }
  }
  return { ok: errors.length === 0, errors };
}

// ---------------------------------------------------------------------------
// CLI
// ---------------------------------------------------------------------------

function main(argv) {
  const here = path.dirname(fileURLToPath(import.meta.url));
  const benchDir = path.resolve(here, '..');
  const repoRoot = path.resolve(benchDir, '..', '..');
  if (argv[0] === 'projection') {
    console.log(projectionSha256(JSON.parse(fs.readFileSync(argv[1], 'utf8'))));
    return 0;
  }
  if (argv[0] === 'extends') {
    const v1 = JSON.parse(fs.readFileSync(argv[1], 'utf8'));
    const v2 = JSON.parse(fs.readFileSync(argv[2], 'utf8'));
    const result = checkExtends(v1, v2, path.dirname(path.resolve(argv[2])), repoRoot);
    console.log(result.ok ? 'v2 only extends v1' : result.errors.join('\n'));
    return result.ok ? 0 : 1;
  }
  const manifestArg = argv.includes('--manifest') ? argv[argv.indexOf('--manifest') + 1] : path.join(benchDir, 'corpus', 'manifest.json');
  const manifestPath = path.resolve(manifestArg);
  const manifest = JSON.parse(fs.readFileSync(manifestPath, 'utf8'));
  const result = validateManifest(manifest, path.dirname(manifestPath), {
    checkHashes: !argv.includes('--no-hashes'),
    requireCoverage: !argv.includes('--no-coverage'),
    repoRoot,
  });
  console.log(`corpus ${manifest.version}: ${result.cases} cases, held-out ${(result.heldOutShare * 100).toFixed(1)} %`);
  console.log(`coverage per case type: ${Object.entries(result.coverage).map(([k, v]) => `${k}=${v}`).join(' ')}`);
  console.log(`invalid reasons: ${Object.entries(result.invalidReasons).map(([k, v]) => `${k}=${v}`).join(' ')}`);
  console.log(`held-out cases per lane: ${Object.entries(result.heldOutPerLane).map(([k, v]) => `${k}=${v}`).join(' ')}`);
  if (!result.ok) {
    console.log(`\n${result.errors.length} error(s):`);
    for (const e of result.errors) console.log(`  - ${e}`);
    return 1;
  }
  console.log('manifest ok');
  return 0;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === path.resolve(process.argv[1])) {
  process.exitCode = main(process.argv.slice(2));
}
