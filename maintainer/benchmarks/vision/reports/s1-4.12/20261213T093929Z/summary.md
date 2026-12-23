# Vision bench report: s1-4.12 (20261213T093929Z)

**Status**: complete

**Engine**: @techstark/opencv-js 4.12.0-release.1 (kind refresh); corpus 1.0.0, gate version 1

## Outcomes per lane

| Lane | Split | correct | wrong-click | missed | wrong-ambiguity | failure |
|---|---|---:|---:|---:|---:|---:|
| found | dev | 45 | 0 | 8 | 4 | 0 |
| found | heldout | 21 | 0 | 3 | 0 | 0 |
| absent | dev | 9 | 0 | 0 | 0 | 0 |
| absent | heldout | 5 | 0 | 0 | 0 | 0 |
| ambiguous | dev | 7 | 0 | 0 | 0 | 0 |
| ambiguous | heldout | 6 | 0 | 0 | 0 | 0 |
| invalid | dev | 5 | 0 | 0 | 0 | 0 |
| invalid | heldout | 4 | 0 | 0 | 0 | 0 |

Hard lane: 0 of 15 correct.

## Non-correct cases

| Case | Lane | Outcome | Reason | Position error (px) | Unsafe |
|---|---|---|---|---:|---|
| ui-toolbar-09 | found | missed | not-found | 1.414 |  |
| ui-toolbar-10 | found | missed | not-found | 1 |  |
| ui-toolbar-11 | found | missed | not-found | 1 |  |
| ui-toolbar-12 | found | missed | not-found | 1 |  |
| ui-toolbar-13 | found | missed | not-found | 19 |  |
| ui-toolbar-15 | found | missed | not-found | 0 |  |
| ui-toolbar-22 | found | missed | not-found | 42.438 |  |
| ui-grid-01 | found | wrong-ambiguity | ambiguous | 0 |  |
| ui-grid-04 | found | wrong-ambiguity | ambiguous | 1 |  |
| ui-grid-05 | found | missed | not-found | 221.515 |  |
| ui-grid-07 | found | wrong-ambiguity | ambiguous | 0 |  |
| ui-grid-08 | found | wrong-ambiguity | ambiguous | 0 |  |
| ui-dashboard-09 | found | missed | not-found | 530.34 |  |
| ui-dashboard-11 | found | missed | not-found | 0 |  |
| ui-dashboard-17 | found | missed | not-found | 371.819 |  |

## Timing (match time, capture excluded)

| Measure | Median (ms) | p95 (ms) | MAD/median |
|---|---:|---:|---:|
| cold (20 samples) | 610.95 | 643.465 | 0.018 |
| warm, all cases | 204.684 | 217.827 | 0.016 |
| warm, found | 199.58 | 210.098 | |
| warm, absent | 388.449 | 399.38 | |
| warm, ambiguous | 352.006 | 366.837 | |
| warm, invalid | 0.958 | 1.278 | |

Warm variability: 1 of cases within MAD/median ≤ 0.05; cold MAD/median 0.018 (≤ 0.1).

## Memory

Peak RSS 397869056 bytes; RSS growth over a round 113328128 bytes.

## Image size

4546694576 bytes

## Environment

- cpuModel: `Intel(R) Core(TM) i5-6400 CPU @ 2.70GHz`
- kernel: `7.3.6-300.fc45.x86_64`
- podman: `6.2.1`
- imageDigest: `036793939f479040103a04ff1922fad7918befa72a46c450c52d3a958ca5f9fc`
- imageSizeBytes: `4546694576`
- node: `v26.13.1`
- playwright: `1.65.1`
- cepVersion: `0.31.0`
- commit: `36e35b5bbd0a122afaa28fb2812a19617291a495-dirty`
- command: `python3 /home/lausser/git/check_cep/src/check_cep --image check_cep:bench-s1-4.12 --host-name vision-bench --service-description s1-4.12 --probe-location bench --test-artifact /home/lausser/git/check_cep/tests/vision-bench/harness --test-artifact /home/lausser/git/check_cep/tests/vision-bench/corpus --result-dir /home/lausser/git/check_cep/tests/vision-bench/reports/s1-4.12/20261213T093929Z/rounds/r01/%t --timeout 2465 --environ VISION_BENCH_ENGINE=s1-4.12 --environ VISION_BENCH_ROUND=1 --environ VISION_BENCH_SEED=32 --environ VISION_BENCH_BUDGET_S=2465 --environ VISION_BENCH_SKIP_FEATURE_CASES=0`
