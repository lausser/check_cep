# Vision bench report: s2-5.0 (20261213T155658Z)

**Status**: complete

**Engine**: @opencvjs/node 5.0.0-release.2 (kind refresh); corpus 1.0.0, gate version 1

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
| cold (20 samples) | 617.177 | 638.749 | 0.018 |
| warm, all cases | 188.592 | 202.595 | 0.017 |
| warm, found | 185.143 | 198.786 | |
| warm, absent | 365.519 | 383.216 | |
| warm, ambiguous | 331.828 | 341.147 | |
| warm, invalid | 0.951 | 2.199 | |

Warm variability: 0.991 of cases within MAD/median ≤ 0.05; cold MAD/median 0.018 (≤ 0.1).

## Memory

Peak RSS 421638144 bytes; RSS growth over a round 128909312 bytes.

## Image size

4552142255 bytes

## Environment

- cpuModel: `Intel(R) Core(TM) i5-6400 CPU @ 2.70GHz`
- kernel: `7.3.6-300.fc45.x86_64`
- podman: `6.2.1`
- imageDigest: `c72e64097bb6413ecb366d6a7695f71ffaa7474c751c921ee5966f33026601ae`
- imageSizeBytes: `4552142255`
- node: `v26.13.1`
- playwright: `1.65.1`
- cepVersion: `0.31.0`
- commit: `36e35b5bbd0a122afaa28fb2812a19617291a495-dirty`
- command: `python3 /home/lausser/git/check_cep/src/check_cep --image check_cep:bench-s2-5.0 --host-name vision-bench --service-description s2-5.0 --probe-location bench --test-artifact /home/lausser/git/check_cep/tests/vision-bench/harness --test-artifact /home/lausser/git/check_cep/tests/vision-bench/corpus --result-dir /home/lausser/git/check_cep/tests/vision-bench/reports/s2-5.0/20261213T155658Z/rounds/r01/%t --timeout 2465 --environ VISION_BENCH_ENGINE=s2-5.0 --environ VISION_BENCH_ROUND=1 --environ VISION_BENCH_SEED=32 --environ VISION_BENCH_BUDGET_S=2465 --environ VISION_BENCH_SKIP_FEATURE_CASES=0`
