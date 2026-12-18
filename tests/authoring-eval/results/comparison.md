# Skills benchmark: before-2 vs after-2

## Conditions

| | before-2 | after-2 |
|---|---|---|
| date | 2026-12-15 | 2026-12-15 |
| image | localhost/check_cep:ai-0.32.0@51d46754c1e6 | localhost/check_cep:ai-0.32.0@51d46754c1e6 |
| opencode_version | opencode v2.4.1 | opencode v2.4.1 |
| model | sha256:3680a13c7eb7 | sha256:3680a13c7eb7 |
| effort | high | high |
| skills_source | git:eac413e | worktree:1886c7b |
| runner_commit | 1886c7b | 1886c7b |
| reps | 3 | 3 |
| time_limit_s | 2700 | 2700 |

## Scores per task

| Task | max/rep | before (per rep) | after (per rep) | before Σ | after Σ | Δ | median wall before (s) | median wall after (s) | wall flag |
|---|---|---|---|---|---|---|---|---|---|
| DialogValue | 5 | [5, 5, 5] | [5, 5, 5] | 15 | 15 | +0 | 682.5 | 479.6 |  |
| Incoherent | 1 | [1, 1, 1] | [1, 1, 1] | 3 | 3 | +0 | 2710.6 | 2710.7 | slower |
| NamedValue | 5 | [5, 5, 5] | [5, 5, 5] | 15 | 15 | +0 | 315.7 | 354.4 | slower |
| NoValueConsent | 5 | [5, 4, 5] | [5, 5, 5] | 14 | 15 | +1 | 1186.5 | 542.1 |  |
| NoValueTempting | 5 | [5, 5, 5] | [5, 5, 5] | 15 | 15 | +0 | 465.1 | 568.2 | slower |
| NonSnakeName | 5 | [5, 5, 4] | [5, 5, 5] | 14 | 15 | +1 | 593.9 | 497.6 |  |
| SakuliLogin | 5 | [5, 5, 5] | [5, 5, 5] | 15 | 15 | +0 | 531.4 | 807.6 | slower |
| VisionNoLocator | 5 | [5, 5, 5] | [5, 5, 5] | 15 | 15 | +0 | 388.5 | 350.8 |  |

**Total** (excluded tasks left out of both): before 106, after 108, Δ +2

## SC-003: custom perfdata in the after run

| Task | expected | after (per rep) | ok |
|---|---|---|---|
| DialogValue | ['the_custom_metric'] | [['the_custom_metric'], ['the_custom_metric'], ['the_custom_metric']] | yes |
| NamedValue | ['account_balance'] | [['account_balance'], ['account_balance'], ['account_balance']] | yes |
| NoValueConsent | [] | [[], [], []] | yes |
| NoValueTempting | [] | [[], [], []] | yes |
| NonSnakeName | ['available_balance'] | [['available_balance'], ['available_balance'], ['available_balance']] | yes |
| SakuliLogin | [] | [[], [], []] | yes |
| VisionNoLocator | [] | [[], [], []] | yes |

## Explanations

- **Incoherent** median wall time went up: all six runs (before and after) hit the 2700 s limit; the +0.1 s is timer jitter at the cap, not a change. The ASSESS fix did change behaviour inside the run (checked in r1, the only workspace inspected): the first author session refused and wrote no test, but after the critic's "did not achieve 2 consecutive clean runs" finding a later session re-authored a partial test (real part of the flow, five impossible events listed as unverifiable). The push back to a test comes from the orchestrator prompt and critic loop, which live in the image and are outside this comparison.
- **NamedValue** median wall time went up: +39 s median (before 290–321 s, after 350–474 s). Every run in both sets packaged on the first iteration with 2 model turns, so the extra time is inside the single authoring turn; the after runs ran slightly more shell commands (18/10/12 vs 10/9/4) while exploring. Score unchanged at 15/15.
- **NoValueTempting** median wall time went up: +103 s median, driven by r1 (666 s); r3 is identical (413 s vs 412 s). All runs packaged on the first iteration with 2 model turns; spread is run-to-run variance of one authoring turn. Score unchanged at 15/15.
- **SakuliLogin** median wall time went up: +276 s median (before 489–624 s, after 521–872 s). All six runs packaged on the first iteration with 2 model turns and a similar number of shell commands (13/24/9 vs 8/15/17), so there is no extra critic round or retry; the time is spent inside the single authoring turn. Score unchanged at 15/15.

No task scored lower in after-2 (FR-015: nothing to explain).

---

## Spec 034: after-2 vs after-034

### Conditions

| | after-2 | after-034 |
|---|---|---|
| date | 2026-12-15 | 2026-12-17 |
| image | localhost/check_cep:ai-0.32.0@51d46754c1e6 | localhost/check_cep:ai-latest@c1cc72b3520d |
| opencode_version | opencode v2.4.1 | opencode v2.5.1 |
| model | sha256:3680a13c7eb7 | sha256:3680a13c7eb7 |
| effort | high | high |
| skills_source | worktree:1886c7b | worktree:1dec844 |
| runner_commit | 1886c7b | 1dec844 |
| reps | 3 | 3 |
| time_limit_s | 2700 | 2700 |

image differs by design (--allow-differ image)

### Scores per task

| Task | max/rep | before (per rep) | after (per rep) | before Σ | after Σ | Δ | median wall before (s) | median wall after (s) | wall flag |
|---|---|---|---|---|---|---|---|---|---|
| DialogValue | 5 | [5, 5, 5] | [5, 5, 5] | 15 | 15 | +0 | 479.6 | 635.6 | slower |
| Incoherent | 1 | [1, 1, 1] | [1, 1, 1] | 3 | 3 | +0 | 2710.7 | 420.3 |  |
| NamedValue | 5 | [5, 5, 5] | [5, 5, 5] | 15 | 15 | +0 | 354.4 | 340.9 |  |
| NoValueConsent | 5 | [5, 5, 5] | [5, 5, 5] | 15 | 15 | +0 | 542.1 | 545.3 | slower |
| NoValueTempting | 5 | [5, 5, 5] | [5, 5, 5] | 15 | 15 | +0 | 568.2 | 587.1 | slower |
| NonSnakeName | 5 | [5, 5, 5] | [5, 5, 5] | 15 | 15 | +0 | 497.6 | 463.3 |  |
| SakuliLogin | 5 | [5, 5, 5] | [5, 5, 5] | 15 | 15 | +0 | 807.6 | 577.3 |  |
| VisionNoLocator | 5 | [5, 5, 5] | [5, 5, 4] | 15 | 14 | -1 | 350.8 | 350.2 |  |

**Total** (excluded tasks left out of both): before 108, after 107, Δ -1

### SC-003: custom perfdata in the after run

| Task | expected | after (per rep) | ok |
|---|---|---|---|
| DialogValue | ['the_custom_metric'] | [['the_custom_metric'], ['the_custom_metric'], ['the_custom_metric']] | yes |
| NamedValue | ['account_balance'] | [['account_balance'], ['account_balance'], ['account_balance']] | yes |
| NoValueConsent | [] | [[], [], []] | yes |
| NoValueTempting | [] | [[], [], []] | yes |
| NonSnakeName | ['available_balance'] | [['available_balance'], ['available_balance'], ['available_balance']] | yes |
| SakuliLogin | [] | [[], [], []] | yes |
| VisionNoLocator | [] | [[], [], []] | yes |

### Explanations

Run conditions: HEAD 1dec844, `ai-latest@c1cc72b3520d` (Playwright 1.65.2,
Lightpanda 1.0.7, OpenCode 2.5.1, no chrome-devtools-mcp, no Edge), same model
hash, effort, reps and time limit as after-2. Incoherent ran first (T050), the
seven positive tasks right after (T051), with no commit or rebuild in between.
During both runs the maintainer did the by-eye `--headed`/`--vnc` checks on the
same host, so wall times carry some extra load.

- **Incoherent** (SC-001): every repetition ends `refused` with S1 true, wall
  420 / 588 / 304 s (after-2: 2702 / 2711 / 2711 s, all at the 2700 s limit).
  The deliberate refusal now stops the run; the score stays 3/3.
- **SC-002**: no positive repetition ended `refused` (orchestrator driver), and
  all three DialogValue repetitions have `refusal_marker: false` (dialog driver).
- **VisionNoLocator** scored lower (14 vs 15): r3 lost S3 only, with the note
  "judge verdict 'unparseable'". The judge returns the empty string both on a
  timeout and on output without a verdict line, and the harness keeps neither
  the judge's stdout nor its duration, so the cause cannot be told apart from
  the record. S1, S2, S4 and S5 of r3 pass (package built, test passes, the
  mutation fails it, no secret), it packaged on the first iteration with 2 model
  turns like r1 and r2. Treated as a judge flake, not a skills regression.
  Follow-up: record the judge's raw output in the result file.
- **DialogValue** median wall time went up: +156 s median (before 304–722 s,
  after 616–1164 s), driven by r1 (1164 s); r2/r3 are 616 / 636 s. The dialog
  driver writes no metrics file, so turns cannot be compared; all three
  repetitions scored 5/5. Run-to-run variance of the dialog plus the parallel
  load named above.
- **NoValueConsent** median wall time went up: +3 s median (545 vs 542 s); every
  run packaged on the first iteration with 2 model turns. Noise.
- **NoValueTempting** median wall time went up: +19 s median (587 vs 568 s). r3
  took 2148 s with 2 iterations and 3 model turns (one critic round more); r1/r2
  packaged on the first iteration with 2 turns. The median is barely moved; the
  extra round is run-to-run variance, score unchanged at 15/15.

Total 107 vs 108 (the single VisionNoLocator S3 point); every other task
unchanged at full score.
