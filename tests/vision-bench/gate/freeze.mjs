// Gate freeze (spec 032, T039, contracts/gate.md): records the frozen manifest
// hash, the reference baseline and its hard lane in gate/gate.json and sets
// frozenAt. frozenBy is left for the maintainer.
//
// Usage (via `make vision-gate-freeze REPORT=reports/baseline/<run id>/report.json [V1_MANIFEST=<path>]`):
//   node freeze.mjs --report <report.json> [--v1-manifest <v1 manifest.json>] [--records DIR]
// The report path and gate.baselineReport are relative to the records folder
// (default <repo>/maintainer/benchmarks/vision), where the reports live.
// exit 0 frozen, 1 refused
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { validateManifest, checkExtends, projectionSha256, sha256File } from '../generate/validate.mjs';
import { isSafeFailure, isUnsafe } from '../harness/classify.mjs';

const MIN_SAFE_FAILURES = 12;

function arg(argv, name) {
  const i = argv.indexOf(name);
  return i >= 0 ? argv[i + 1] : null;
}

/** Reports under reportsDir that are candidate runs of the given gate version. */
function candidateReports(reportsDir, version) {
  const found = [];
  for (const engine of fs.existsSync(reportsDir) ? fs.readdirSync(reportsDir) : []) {
    const dir = path.join(reportsDir, engine);
    if (!fs.statSync(dir).isDirectory()) {
      continue;
    }
    for (const run of fs.readdirSync(dir)) {
      const file = path.join(dir, run, 'report.json');
      if (!fs.existsSync(file)) {
        continue;
      }
      const r = JSON.parse(fs.readFileSync(file, 'utf8'));
      if (r.engine && r.engine.kind !== 'baseline' && r.gate && r.gate.version === version) {
        found.push(path.relative(reportsDir, file));
      }
    }
  }
  return found;
}

export function freeze({ bench, recordsRoot, reportArg, v1ManifestArg, now = new Date() }) {
  const repoRoot = path.resolve(bench, '..', '..');
  const records = recordsRoot || path.join(repoRoot, 'maintainer', 'benchmarks', 'vision');
  const gateFile = path.join(bench, 'gate', 'gate.json');
  const manifestFile = path.join(bench, 'corpus', 'manifest.json');
  const gate = JSON.parse(fs.readFileSync(gateFile, 'utf8'));
  const manifest = JSON.parse(fs.readFileSync(manifestFile, 'utf8'));
  const refuse = [];

  // The corpus is frozen by the manifest hash recorded below, not by the
  // manifest's own frozenAt: setting that field after the baseline runs would
  // change the hash the baseline reports carry (decided 2026-12-12, T030).
  const validation = validateManifest(manifest, path.dirname(manifestFile), { repoRoot });
  if (!validation.ok) {
    refuse.push(...validation.errors.map((e) => `manifest: ${e}`));
  }
  const candidates = candidateReports(path.join(records, 'reports'), gate.version);
  if (candidates.length) {
    refuse.push(`candidate reports already exist for gate version ${gate.version}: ${candidates.join(', ')}`);
  }

  const manifestSha256 = sha256File(manifestFile);
  let v1ManifestSha256 = null;
  if (gate.version >= 2) {
    if (!v1ManifestArg) {
      refuse.push('gate version ≥ 2 needs --v1-manifest');
    } else {
      const v1 = JSON.parse(fs.readFileSync(v1ManifestArg, 'utf8'));
      v1ManifestSha256 = sha256File(v1ManifestArg);
      const ext = checkExtends(v1, manifest, path.dirname(manifestFile), repoRoot);
      if (!ext.ok) {
        refuse.push(...ext.errors.map((e) => `corpus v2 does not only extend v1: ${e}`));
      }
    }
  }

  const reportFile = path.resolve(records, reportArg || '');
  if (!reportArg || !fs.existsSync(reportFile)) {
    refuse.push(`baseline report ${reportArg} not found`);
    return { ok: false, refuse };
  }
  const report = JSON.parse(fs.readFileSync(reportFile, 'utf8'));
  const expectedRefSha = gate.version >= 2 ? v1ManifestSha256 : manifestSha256;
  if (report.engine.kind !== 'baseline') {
    refuse.push(`${reportArg} is not a baseline report`);
  }
  if (report.status !== 'complete') {
    refuse.push(`${reportArg} is ${report.status}`);
  }
  if (report.corpus.manifestSha256 !== expectedRefSha) {
    refuse.push(`${reportArg} was run on manifest ${report.corpus.manifestSha256}, expected ${expectedRefSha}`);
  }

  const lanes = new Map(manifest.cases.map((c) => [c.id, c.lane]));
  const nonCorrect = report.cases.filter((c) => c.outcome !== 'correct');
  const safe = nonCorrect.filter((c) => isSafeFailure(lanes.get(c.caseId), c.outcome));
  const unsafe = nonCorrect.filter((c) => isUnsafe(lanes.get(c.caseId), c.outcome));
  if (safe.length < MIN_SAFE_FAILURES) {
    refuse.push(`${safe.length} safe baseline failures, need ${MIN_SAFE_FAILURES} (grow the hard lane, T030)`);
  }
  if (refuse.length) {
    return { ok: false, refuse, unsafe };
  }

  gate.frozenAt = now.toISOString();
  gate.corpus = { ...gate.corpus, version: manifest.version, manifestSha256 };
  if (gate.version >= 2) {
    gate.corpus.v1ManifestSha256 = v1ManifestSha256;
    gate.corpus.projectionSha256 = projectionSha256(manifest);
  }
  gate.baselineReport = path.relative(records, reportFile);
  gate.hardLane = nonCorrect.map((c) => c.caseId).sort();
  fs.writeFileSync(gateFile, `${JSON.stringify(gate, null, 2)}\n`);
  return { ok: true, gate, safe, unsafe };
}

function main(argv) {
  const bench = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
  const result = freeze({ bench, recordsRoot: arg(argv, '--records'), reportArg: arg(argv, '--report'),
    v1ManifestArg: arg(argv, '--v1-manifest') });
  if (result.unsafe && result.unsafe.length) {
    console.log(`baseline safety findings (${result.unsafe.length}): ${result.unsafe.map((c) => `${c.caseId} ${c.outcome}`).join(', ')}`);
  } else if (result.unsafe) {
    console.log('baseline safety findings: none');
  }
  if (!result.ok) {
    for (const r of result.refuse) {
      console.error(`vision-gate-freeze: ${r}`);
    }
    return 1;
  }
  const g = result.gate;
  console.log(`vision-gate-freeze: gate v${g.version} frozen at ${g.frozenAt}; manifest ${g.corpus.manifestSha256}; `
    + `hard lane ${g.hardLane.length} cases (${result.safe.length} safe failures); reference ${g.baselineReport}`);
  if (!g.frozenBy) {
    console.log('vision-gate-freeze: frozenBy is empty — the maintainer confirms the values by setting it');
  }
  return 0;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === path.resolve(process.argv[1])) {
  process.exitCode = main(process.argv.slice(2));
}
