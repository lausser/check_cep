# Maintainer folder

Benchmark records and reports, audits and evaluation notes of the
maintainer. Nothing in here is needed to build the images or to run the
tests; you can skip this folder.

It is tracked so that every clone has the earlier benchmark runs: they are
the baseline a new run is compared with.

| Path | Content | Written by |
|---|---|---|
| `benchmarks/authoring/<run-id>/` | skills benchmark runs (`run.json`, `<Task>-r<N>.json`, judge output) | `tests/integration/test_skills_bench.py` |
| `benchmarks/authoring/comparison.md` | comparison of two runs | `tests/authoring-eval/bench_compare.py` |
| `benchmarks/vision/reports/<engine>/<run-id>/` | vision benchmark reports (`report.json`, `summary.md`, `safety-findings.md`) | `make vision-bench` |
| `benchmarks/vision/reports/<engine>/smoke.json` | engine smoke check | `make vision-smoke` |
| `audits/` | audits, e.g. the skills audit | maintainer |
| `notes/` | evaluation notes and development history | maintainer |

Report paths in `tests/vision-bench/gate/gate.json` and `decision.md`
(`reports/baseline/<run id>/report.json`) are relative to
`benchmarks/vision/`. The per-round output and debug images of a vision run
(`rounds/`, `debug/`) stay local and are ignored.
