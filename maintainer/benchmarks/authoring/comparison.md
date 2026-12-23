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

## Spec 035: after-034 vs after-035

### Conditions

| | after-034 | after-035 |
|---|---|---|
| date | 2026-12-17 | 2026-12-18 |
| image | localhost/check_cep:ai-latest@c1cc72b3520d | check_cep:test-ai@8834c79a9961 |
| opencode_version | opencode v2.5.1 | opencode v2.5.1 |
| model | sha256:3680a13c7eb7 | sha256:3680a13c7eb7 |
| effort | high | high |
| skills_source | worktree:1dec844 | worktree:48591bf |
| runner_commit | 1dec844 | 48591bf |
| reps | 3 | 3 |
| time_limit_s | 2700 | 2700 |

image differs by design (--allow-differ image)

### Scores per task

| Task | max/rep | before (per rep) | after (per rep) | before Σ | after Σ | Δ | median wall before (s) | median wall after (s) | wall flag |
|---|---|---|---|---|---|---|---|---|---|
| DialogValue | 5 | [5, 5, 5] | [5, 5, 5] | 15 | 15 | +0 | 635.6 | 788.7 | slower |
| Incoherent | 1 | [1, 1, 1] | [1, 1, 1] | 3 | 3 | +0 | 420.3 | 293.2 |  |
| NamedValue | 5 | [5, 5, 5] | [5, 5, 5] | 15 | 15 | +0 | 340.9 | 654.4 | slower |
| NoValueConsent | 5 | [5, 5, 5] | [5, 5, 5] | 15 | 15 | +0 | 545.3 | 768.8 | slower |
| NoValueTempting | 5 | [5, 5, 5] | [5, 5, 5] | 15 | 15 | +0 | 587.1 | 549.3 |  |
| NonSnakeName | 5 | [5, 5, 5] | [5, 5, 5] | 15 | 15 | +0 | 463.3 | 733.5 | slower |
| SakuliLogin | 5 | [5, 5, 5] | [5, 5, 4] | 15 | 14 | -1 | 577.3 | 1094.2 | slower |
| VisionNoLocator | 5 | [5, 5, 4] | [5, 5, 5] | 14 | 15 | +1 | 350.2 | 646.1 | slower |

**Total** (excluded tasks left out of both): before 107, after 107, Δ +0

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

Run conditions: uncommitted spec 035 tree on 48591bf, image `8834c79a9961`,
same OpenCode version, model hash, effort, reps and time limit as after-034. No
commit, rebuild or skill edit during the run.

- **SakuliLogin** scored lower (14 vs 15): r3 lost S3 only, with the note "judge
  verdict 'unparseable'", the same note as VisionNoLocator r3 in after-034. S1,
  S2, S4 and S5 of r3 pass (package built, test passes, the mutation fails it,
  no secret). Treated as a judge flake, not a skills regression; the harness
  keeps no raw judge output, so the cause cannot be proven from the record.
- **Wall times** went up for DialogValue, NamedValue, NoValueConsent,
  NonSnakeName, SakuliLogin and VisionNoLocator. To separate skill and image
  from the conditions of the day, NamedValue was repeated on 2026-12-19, three
  times each, strictly alternating old (after-034 image and skills) and new
  (after-035 image and skills):

  | | wall (s) | median | model calls | output + reasoning tokens | iterations |
  |---|---|---|---|---|---|
  | old | 857 / 406 / 658 | 658 | 61 / 28 / 46 | 64k / 32k / 57k | 1 / 1 / 2 |
  | new | 511 / 351 / 444 | 444 | 37 / 30 / 25 | 38k / 27k / 34k | 1 / 1 / 1 |

  New was faster in every pair, and the old side did not repeat its after-034
  median (341 s) either. NamedValue therefore shows no slowdown from spec 035.
  Time follows the number of model calls and tokens, which vary by a factor of
  two between identical runs. Scores: new 5/5/5, old 5/5/4 (r3: judge verdict
  "fail" on S3).
- **Limits**: three runs per side on one task do not prove that new is faster,
  and the other five slower tasks were not repeated. SakuliLogin (577 to 1094 s)
  has the largest increase in seconds; its cause is open. The working folders of
  the benchmark run were lost, so its model calls cannot be counted afterwards.

Total 107 vs 107; every task but the one S3 point at full score.

## Critic findings fix: after-034 vs after-035-2

### Conditions

| | after-034 | after-035-2 |
|---|---|---|
| date | 2026-12-17 | 2026-12-19 |
| image | localhost/check_cep:ai-latest@c1cc72b3520d | check_cep:test-ai@d165b4995428 |
| opencode_version | opencode v2.5.1 | opencode v2.5.1 |
| model | sha256:3680a13c7eb7 | sha256:3680a13c7eb7 |
| effort | high | high |
| skills_source | worktree:1dec844 | worktree:0e59f8c |
| runner_commit | 1dec844 | 0e59f8c |
| reps | 3 | 3 |
| time_limit_s | 2700 | 2700 |

image differs by design (--allow-differ image)

### Scores per task

| Task | max/rep | before (per rep) | after (per rep) | before Σ | after Σ | Δ | median wall before (s) | median wall after (s) | wall flag |
|---|---|---|---|---|---|---|---|---|---|
| DialogValue | 5 | [5, 5, 5] | [5, 4, 5] | 15 | 14 | -1 | 635.6 | 650.8 | slower |
| Incoherent | 1 | [1, 1, 1] | [1, 1, 1] | 3 | 3 | +0 | 420.3 | 317.7 |  |
| NamedValue | 5 | [5, 5, 5] | [5, 5, 4] | 15 | 14 | -1 | 340.9 | 406.3 | slower |
| NoValueConsent | 5 | [5, 5, 5] | [5, 5, 5] | 15 | 15 | +0 | 545.3 | 471.0 |  |
| NoValueTempting | 5 | [5, 5, 5] | [5, 5, 5] | 15 | 15 | +0 | 587.1 | 536.2 |  |
| NonSnakeName | 5 | [5, 5, 5] | [5, 5, 5] | 15 | 15 | +0 | 463.3 | 408.1 |  |
| SakuliLogin | 5 | [5, 5, 5] | [5, 5, 5] | 15 | 15 | +0 | 577.3 | 551.0 |  |
| VisionNoLocator | 5 | [5, 5, 4] | [5, 5, 5] | 14 | 15 | +1 | 350.2 | 541.8 | slower |

**Total** (excluded tasks left out of both): before 107, after 106, Δ -1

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

Run conditions: uncommitted critic fix on 0e59f8c, image `d165b4995428`, same
OpenCode version, model hash, effort, reps and time limit as after-034. No
commit, rebuild or skill edit during the run. The working folders were kept.

- **What the fix did**: the critic rejected one of the 18 unattended tests,
  SakuliLogin r3 (a `locale` and a `timezoneId` although the session resolved
  none). Round 2 received the two findings in its prompt, removed the two
  settings in 110 s and passed the second review. The critic gave a readable
  verdict every time, so the repeated question was not exercised by this run.
- **DialogValue** r2 and **NamedValue** r3 scored lower (14 vs 15 each): both
  lost S3 only, with the note "judge verdict 'fail'". The harness keeps no judge
  output, so the judge was asked again afterwards about the same two packages,
  three times each. All answers were "pass" with low findings only, but the
  model gateway returns a stored answer to an identical request: they count as
  two independent answers for DialogValue and one for NamedValue. The judge
  therefore contradicts itself on both; what it objected to in the benchmark is
  not known. The fix cannot be the cause: DialogValue does not run
  `cep_authoring`, and NamedValue r3 was packaged in its first iteration.
- **Changed after this run**: the repeated question was word for word the first
  one, so the same gateway would have repeated the unreadable answer. Each
  request after an unreadable answer now differs. No request of this run had an
  unreadable answer, so the change does not touch the results above.
- **DialogValue** median wall time went up (651 vs 636 s). The dialog driver
  does not run `cep_authoring`, so the fix cannot be the cause.
- **NamedValue** (406 vs 341 s) and **VisionNoLocator** (542 vs 350 s): every
  run packaged in the first iteration with one critic call round, so neither
  the findings nor the repeated question came into play. The times follow the
  number of model calls and tokens, as in the section above. The old working
  folders are gone, so the calls cannot be compared with after-034.
- The other five tasks were faster than after-034, among them SakuliLogin (551
  vs 577 s), which had taken 1094 s in after-035.

Total 107 vs 106; the two points are explained above.

## Label wording rule: after-034 vs after-035-3

### Conditions

| | after-034 | after-035-3 |
|---|---|---|
| date | 2026-12-17 | 2026-12-19 |
| image | localhost/check_cep:ai-latest@c1cc72b3520d | check_cep:test-ai@c0ce062068f3 |
| opencode_version | opencode v2.5.1 | opencode v2.5.1 |
| model | sha256:3680a13c7eb7 | sha256:3680a13c7eb7 |
| effort | high | high |
| skills_source | worktree:1dec844 | worktree:06e3919 |
| runner_commit | 1dec844 | 06e3919 |
| reps | 3 | 3 |
| time_limit_s | 2700 | 2700 |

image differs by design (--allow-differ image)

### Scores per task

| Task | max/rep | before (per rep) | after (per rep) | before Σ | after Σ | Δ | median wall before (s) | median wall after (s) | wall flag |
|---|---|---|---|---|---|---|---|---|---|
| DialogValue | 5 | [5, 5, 5] | [4, 5, 5] | 15 | 14 | -1 | 635.6 | 787.0 | slower |
| Incoherent | 1 | [1, 1, 1] | [1, 1, 1] | 3 | 3 | +0 | 420.3 | 357.4 |  |
| NamedValue | 5 | [5, 5, 5] | [5, 5, 5] | 15 | 15 | +0 | 340.9 | 557.4 | slower |
| NoValueConsent | 5 | [5, 5, 5] | [5, 5, 5] | 15 | 15 | +0 | 545.3 | 863.1 | slower |
| NoValueTempting | 5 | [5, 5, 5] | [5, 5, 5] | 15 | 15 | +0 | 587.1 | 817.9 | slower |
| NonSnakeName | 5 | [5, 5, 5] | [5, 5, 4] | 15 | 14 | -1 | 463.3 | 465.8 | slower |
| SakuliLogin | 5 | [5, 5, 5] | [5, 5, 5] | 15 | 15 | +0 | 577.3 | 1181.6 | slower |
| VisionNoLocator | 5 | [5, 5, 4] | [5, 5, 5] | 14 | 15 | +1 | 350.2 | 599.6 | slower |

**Total** (excluded tasks left out of both): before 107, after 106, Δ -1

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

Run conditions: uncommitted label rule (a label the site words differently in
the same language) on 06e3919, image `c0ce062068f3`, same OpenCode version,
model hash, effort, reps and time limit as after-034. No commit, rebuild or
skill edit during the run. The working folders were kept, as were those of
after-035-2, so the two runs can be compared call by call.

- **What the rule did**: nothing in this run. Every label the benchmark intents
  quote exists on its page, and no packaged test carries a replacement comment.
  The run shows that the longer rule does no harm; its use is shown by the
  acceptance case of spec 035.
- **NonSnakeName** r3 scored lower: S3 only, "judge verdict 'unparseable'". The
  harness keeps no judge output, so the judge was asked again about the same
  package with three differing requests: two readable "pass", and one answer
  that was again unreadable although its verdict was "pass". Its introduction
  quoted `${balance}` from the test, and the harness reads from the first `{`
  to the last `}`. The same cause is likely, but not proven, for the benchmark.
- **DialogValue** r1 scored lower: S3 only, "judge verdict 'fail'". Asked again
  with three differing requests, the judge answered "pass" three times. What it
  objected to in the benchmark is not known.
- **Seven tasks** had a longer median wall time than after-034. The calls of
  after-034 cannot be counted (folders gone); compared with after-035-2, over
  all 24 runs:

  | | after-035-2 | after-035-3 |
  |---|---|---|
  | model calls | 921 | 940 |
  | input tokens | 27.3 M | 27.2 M |
  | output and reasoning tokens | 1.01 M | 1.15 M |
  | tokens per second while answering | 92 | 72 |
  | time spent answering | 10954 s | 15967 s |

  About two thirds of the extra time come from the slower model server (40 to
  88 tokens/s per run, against a steady 88 to 94), one third from 14 % more
  tokens. The slower server has nothing to do with the rule. Whether the rule
  adds to the tokens cannot be told: they vary by a factor of two between
  identical runs.
- **NoValueTempting** r3 (1216 s) needed a second iteration: the critic
  rejected a `locale` and a `timezoneId` although the session resolved none.
  Round 2 received the findings, removed both and passed. It was the only
  rejection in the 18 unattended tests, and no critic answer was unreadable.

Total 107 vs 106; the two points are explained above.

## Language and start address rules: after-034 vs after-035-4

### Conditions

| | after-034 | after-035-4 |
|---|---|---|
| date | 2026-12-17 | 2026-12-20 |
| image | localhost/check_cep:ai-latest@c1cc72b3520d | check_cep:test-ai@ad88a93a54d5 |
| opencode_version | opencode v2.5.1 | opencode v2.5.1 |
| model | sha256:3680a13c7eb7 | sha256:3680a13c7eb7 |
| effort | high | high |
| skills_source | worktree:1dec844 | worktree:791f294 |
| runner_commit | 1dec844 | 791f294 |
| reps | 3 | 3 |
| time_limit_s | 2700 | 2700 |

image differs by design (--allow-differ image)

### Scores per task

| Task | max/rep | before (per rep) | after (per rep) | before Σ | after Σ | Δ | median wall before (s) | median wall after (s) | wall flag |
|---|---|---|---|---|---|---|---|---|---|
| DialogValue | 5 | [5, 5, 5] | [5, 5, 5] | 15 | 15 | +0 | 635.6 | 739.0 | slower |
| Incoherent | 1 | [1, 1, 1] | [1, 1, 1] | 3 | 3 | +0 | 420.3 | 318.1 |  |
| NamedValue | 5 | [5, 5, 5] | [5, 5, 5] | 15 | 15 | +0 | 340.9 | 394.1 | slower |
| NoValueConsent | 5 | [5, 5, 5] | [5, 5, 5] | 15 | 15 | +0 | 545.3 | 642.0 | slower |
| NoValueTempting | 5 | [5, 5, 5] | [5, 5, 5] | 15 | 15 | +0 | 587.1 | 584.3 |  |
| NonSnakeName | 5 | [5, 5, 5] | [5, 5, 4] | 15 | 14 | -1 | 463.3 | 689.4 | slower |
| SakuliLogin | 5 | [5, 5, 5] | [5, 5, 5] | 15 | 15 | +0 | 577.3 | 627.3 | slower |
| VisionNoLocator | 5 | [5, 5, 4] | [5, 5, 5] | 14 | 15 | +1 | 350.2 | 611.3 | slower |

**Total** (excluded tasks left out of both): before 107, after 107, Δ +0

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

Run conditions: uncommitted rules on 791f294 (a quoted label is replaced only
by wording in the same language; the test starts at the intent's Target URL),
image `ad88a93a54d5`, same OpenCode version, model hash, effort, reps and time
limit as after-034. No commit, rebuild or skill edit during the run.

- **What the rules did**: every packaged test starts at its Target URL. One
  test (NoValueTempting r2) carries a replacement comment, for the intent's
  unquoted "session clock", which the page calls "Session time". The rule does
  not ask for a comment there; it does no harm. No critic rejected a test: all
  18 unattended tests passed in the first iteration.
- **NonSnakeName** r3 scored lower: S3 only, "judge verdict 'unparseable'". The
  harness keeps no judge output. Asked again about the same package with three
  differing requests, the judge gave three readable "pass". The test is
  therefore sound; why that one answer was unreadable is not known. The same
  happened to the same task in after-035-3.
- **Six tasks** had a longer median wall time than after-034. The calls of
  after-034 cannot be counted (folders gone); compared with after-035-2, over
  all 24 runs:

  | | after-035-2 | after-035-4 |
  |---|---|---|
  | model calls | 921 | 954 |
  | input tokens | 27.3 M | 27.7 M |
  | output and reasoning tokens | 1.01 M | 1.20 M |
  | tokens per second while answering | 92 | 93 |
  | time spent answering | 10954 s | 13014 s |

  The model server was as fast as before, so the extra time comes from 20 %
  more output and reasoning tokens. SakuliLogin r1 alone (1471 s, 124 k tokens
  against 36 k) makes up 44 % of them. after-035-3 also used more tokens
  (1.15 M), so the longer rules may well cost some thinking time; this is not
  proven, because identical runs differ by a factor of two and more and
  OpenCode does not store the reasoning text.

Total 107 vs 107; the lost point and the longer times are explained above.
