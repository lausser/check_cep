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
