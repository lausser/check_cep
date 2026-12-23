# Vision engine benchmark

Measures how well an image-matching engine behind `vision.locateByImage` finds, refuses and clicks, and what it costs
in time, memory and image size. The current engine (`opencv-wasm`) is the baseline; candidates are other OpenCV
builds for Node.js (`engines.json`). A frozen gate (`gate/gate.json`) decides mechanically whether a candidate may
replace the baseline: **retain** or **refresh**.

Everything runs inside the `check_cep:test` image or a bench image built from it. Matching is offline
(`--network=none`); only `make bench-image` for a candidate downloads its npm package.

## Run

Order matters: the corpus and the gate are frozen before the first candidate is measured, so no rule can be fitted to
a candidate's results.

```bash
make test-image                              # check_cep:test
make vision-corpus                           # once per clone: renders the photo screenshots (not committed)
make vision-corpus-check                     # manifest, hashes, lanes, coverage, held-out share
make bench-image ENGINE=baseline
make vision-smoke ENGINE=baseline            # offline load + one match; writes maintainer/benchmarks/vision/reports/baseline/smoke.json
make vision-bench ENGINE=baseline            # run 1 (~70 min for 20 rounds)
make vision-bench ENGINE=baseline            # run 2: must repeat run 1 (decisions identical, medians ± 10 %)
node tests/vision-bench/harness/merge.mjs repeat <run1>/report.json <run2>/report.json
make vision-gate-freeze REPORT=reports/baseline/<run 1>/report.json
#   the maintainer reads reports/baseline/<run 1>/safety-findings.md and sets "frozenBy" in gate/gate.json
for e in s1-4.12 s1-5.0 s2-4.13 s2-5.0; do
  make bench-image ENGINE=$e && make vision-smoke ENGINE=$e && make vision-bench ENGINE=$e BASELINE=baseline
done
make vision-gate                             # gate/decision.md + gate/decision.json
```

`make vision-bench ENGINE=<id> BASELINE=baseline` runs both engines in one invocation, in seeded random order per
round, so they share the machine state; the candidate report names its paired baseline in `protocol.pairedWith`.
Each round is one real `check_cep` run (`src/check_cep`, the same path a monitoring check takes).

Exit codes of `run-bench.sh` are 0 complete, 2 inconclusive (too few rounds, too much timing noise) and 3 run error.
Through `make`, any non-zero code becomes make's own exit 2; the script's code is shown as `Error <n>`. An
inconclusive candidate run is kept, not re-run until it looks better: two candidate runs of one engine for the same
gate version make both inconclusive.

Use a quiet machine. A run is inconclusive when fewer than 95 % of the cases have a match-time MAD/median of 5 % or
less, or the cold probe has more than 10 %.

## Add cases

Cases are generated, not hand-made:

1. Add or change a scenario page under `scenarios/` (self-contained HTML, no external resources) or a photo under
   `corpus/photos/` (public domain or CC0, recorded in `corpus/photos/SOURCES.md`).
2. Describe the case in `generate/recipe.mjs` (`CASES`): lane, case types, which render (`shot`), the template
   (a selector, a photo rectangle or a special defect) and, for found cases, what the click must hit. A scale case
   lists its true scale in `options.scales`.
3. Bump `CORPUS_VERSION` in `generate/recipe.mjs` if a frozen corpus changes. A frozen manifest (`frozenAt` set) is only
   verified, never rewritten; a new corpus version needs a new gate version and new baseline runs.
4. `make vision-corpus` renders, measures the expected click points in the DOM, crops the templates and writes
   `corpus/manifest.json`; it refuses a target outside the search region or a scale the options cannot reach.
5. `make vision-corpus-check` must pass: every required case type, every lane, held-out share 20–35 % and at least
   four held-out cases per lane. A scenario is either development or held-out, never both.

Phase B feature cases (gate version 2) set `feature` on the case; corpus v2 may only add cases to v1
(`node generate/validate.mjs extends v1.json corpus/manifest.json`).

## Read a report

The reports live in the maintainer folder, `maintainer/benchmarks/vision/reports/<engine>/<run id>/`. Each holds
`report.json` (all numbers), `summary.md` (for people) and, for the baseline, `safety-findings.md`. Report paths such
as `REPORT=reports/baseline/<run 1>/report.json` and `baselineReport` in `gate/gate.json` are relative to
`maintainer/benchmarks/vision/`. The per-round output and debug images (`rounds/`, `debug/`) stay local and are
ignored.

- **Status**: `complete` or `inconclusive` with the reason. An inconclusive report decides nothing.
- **Lanes**: `found` (the template is there once), `absent` (not there), `ambiguous` (there more than once) and
  `invalid` (a defective template or option). Each counts `correct`, `wrong-click`, `missed`, `wrong-ambiguity` and
  `failure`, development and held-out separately.
- **Safe and unsafe failures**: a `found` case that is `missed` or `wrong-ambiguity` is safe, the check fails
  visibly. A `wrong-click`, or any non-`correct` refusal lane, is unsafe: the test would click somewhere else. Unsafe
  baseline cases are listed as safety findings; a candidate that repeats one fails the gate (G2/G3).
- **Hard lane**: every case the baseline does not solve. A candidate's `newlySolvedHard` counts how many it solves.
- **Timing**: match time only (screenshot capture excluded but reported). Warm values are the median over the cases
  of each case's median and p95 over 20 rounds; cold is the first call of each round.
- **Determinism**: `decisionsIdentical` must hold for every case.

## Gate

`gate/gate.json` holds the tolerances (3 px, scale ± 0.015), the resource limits (refresh +10 %), the protocol and,
once frozen, the manifest hash, the reference baseline and the hard lane. Rules G0–G9 and the decision order are in
`gate/evaluate.mjs`; a verdict can be recomputed by hand from the two reports. The gate is frozen first because a
gate written after the results could be bent to favour one engine.
