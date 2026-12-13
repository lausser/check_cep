# Round file format `cep-vision-round/1`

One check_cep run of the benchmark harness (`bench.test.ts`) for one engine writes one round file to
`/home/pwuser/results/vision-bench/round.json`. `run-bench.sh` collects the files of all rounds and `merge.mjs` turns
them into one `report.json` per engine.

```ts
interface RoundFile {
  schema: "cep-vision-round/1";
  engineId: string;            // VISION_BENCH_ENGINE
  round: number;               // VISION_BENCH_ROUND, 1-based
  seed: number;                // VISION_BENCH_SEED
  caseOrder: string[];         // caseOrder(ids, seed, round) from classify.mjs
  skipFeatureCases: boolean;   // VISION_BENCH_SKIP_FEATURE_CASES === "1"
  cold: { caseId: string; totalMs: number; captureMs: number };   // first match in the fresh container
  samples: Array<{
    caseId: string;
    rep: number;               // 0-based, warm-up calls first
    measured: boolean;         // false for the warmupPerCase warm-up calls
    reason: string | null;     // MatchResult.reason, null when the call threw
    bestCandidate: { x: number; y: number; width: number; height: number; scale: number } | null;
    totalMs: number;           // time inside locateByImage (timing hook)
    captureMs: number;         // screenshot capture part of totalMs (timing hook)
    error: { kind: "timeout" | "crash" | "unsupported"; message: string } | null;
  }>;
  rss: {                       // bytes (Node's resourceUsage().maxRSS is KiB: × 1024)
    afterFirstRep: number;     // RSS after the first measured call of the round
    afterLastRep: number;      // RSS after the last measured call of the round
    maxRss: number;            // peak RSS of the test worker
  };
}
```

Rules:

- Match time of a sample is `totalMs − captureMs` (contracts/engine-adapter.md, Timing hook).
- A call whose `totalMs` exceeds the protocol's `caseTimeLimitMs` carries `error.kind: "timeout"`; it still has its
  durations and its result.
- A call that throws carries `error.kind: "crash"` (or `"unsupported"` when the engine rejects the input) and
  `reason: null`.
- A round whose file is missing (check_cep status other than OK) makes the merged report `inconclusive`.
