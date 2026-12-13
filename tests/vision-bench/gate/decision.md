# Vision engine decision

Gate version 1, frozen 2026-12-12T22:33:40.720Z by maintainer; corpus 1.0.0.
Reference baseline: `reports/baseline/20261212T202611Z/report.json`.

**Decision: retain**

| Engine | Run | Kind | Verdict | Failed rules | newlySolvedHard | Warm median (ms) |
|---|---|---|---|---|---:|---:|
| s1-4.12 | 20261213T093929Z | refresh | fail | G6 | 0 | 204.684 |
| s1-5.0 | 20261213T114602Z | refresh | fail | G6 | 0 | 193.493 |
| s2-4.13 | 20261213T135113Z | refresh | fail | G6 | 0 | 201.183 |
| s2-5.0 | 20261213T155658Z | refresh | fail | G6 | 0 | 188.592 |

## s1-4.12 (20261213T093929Z): fail

- G6: cold.median 2.216 > 1.10; cold.p95 2.227 > 1.10; warm.invalid.p95 1.210 > 1.10

| Measure | Candidate / paired baseline |
|---|---:|
| cold.median | 2.216 |
| cold.p95 | 2.227 |
| warm.all.median | 1.007 |
| warm.all.p95 | 1.002 |
| warm.found.median | 0.994 |
| warm.found.p95 | 0.978 |
| warm.absent.median | 0.999 |
| warm.absent.p95 | 0.97 |
| warm.ambiguous.median | 1.003 |
| warm.ambiguous.p95 | 0.976 |
| warm.invalid.median | 1.045 |
| warm.invalid.p95 | 1.21 |
| memory.peakRss | 1.08 |
| image.size | 1.007 |

## s1-5.0 (20261213T114602Z): fail

- G6: cold.median 2.247 > 1.10; cold.p95 2.244 > 1.10; memory.peakRss 1.152 > 1.10

| Measure | Candidate / paired baseline |
|---|---:|
| cold.median | 2.247 |
| cold.p95 | 2.244 |
| warm.all.median | 0.939 |
| warm.all.p95 | 0.955 |
| warm.found.median | 0.954 |
| warm.found.p95 | 0.971 |
| warm.absent.median | 0.942 |
| warm.absent.p95 | 0.938 |
| warm.ambiguous.median | 0.96 |
| warm.ambiguous.p95 | 0.945 |
| warm.invalid.median | 1.019 |
| warm.invalid.p95 | 0.828 |
| memory.peakRss | 1.152 |
| image.size | 1.008 |

## s2-4.13 (20261213T135113Z): fail

- G6: cold.median 1.951 > 1.10; cold.p95 2.017 > 1.10

| Measure | Candidate / paired baseline |
|---|---:|
| cold.median | 1.951 |
| cold.p95 | 2.017 |
| warm.all.median | 0.985 |
| warm.all.p95 | 0.98 |
| warm.found.median | 0.985 |
| warm.found.p95 | 0.963 |
| warm.absent.median | 0.979 |
| warm.absent.p95 | 0.96 |
| warm.ambiguous.median | 0.98 |
| warm.ambiguous.p95 | 0.979 |
| warm.invalid.median | 0.991 |
| warm.invalid.p95 | 0.585 |
| memory.peakRss | 1.063 |
| image.size | 1.008 |

## s2-5.0 (20261213T155658Z): fail

- G6: cold.median 2.213 > 1.10; cold.p95 2.074 > 1.10; warm.invalid.p95 1.557 > 1.10; memory.peakRss 1.145 > 1.10

| Measure | Candidate / paired baseline |
|---|---:|
| cold.median | 2.213 |
| cold.p95 | 2.074 |
| warm.all.median | 0.922 |
| warm.all.p95 | 0.93 |
| warm.found.median | 0.93 |
| warm.found.p95 | 0.93 |
| warm.absent.median | 0.944 |
| warm.absent.p95 | 0.94 |
| warm.ambiguous.median | 0.943 |
| warm.ambiguous.p95 | 0.917 |
| warm.invalid.median | 1 |
| warm.invalid.p95 | 1.557 |
| memory.peakRss | 1.145 |
| image.size | 1.008 |
