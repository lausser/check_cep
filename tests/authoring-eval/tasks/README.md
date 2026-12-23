# Skills benchmark: the frozen task set

Fixed authoring tasks that measure whether a revision of the project skills
(`cep-test-authoring`, `check-cep-vision`, `sakuli-migration`) made them better.
The same tasks run 3 times on the old skills ("before") and 3 times on the
revised skills ("after"), in the same AI image, with the same model and limits.
Only the skills differ: the runner mounts them over the image's copies.

The set is frozen. To change a task, add a new task with a new name, so that
results are never compared across different task definitions.

## Tasks

| Task | Driver | Target | What it measures | Expected custom perfdata |
|---|---|---|---|---|
| `NoValueConsent` | orchestrator | `probes/consent-first-visit` (golden ConsentFirstVisit intent) | no value requested | none |
| `NoValueTempting` | orchestrator | `probes/stable-vs-dynamic` | a prominent balance, but no value requested | none |
| `NamedValue` | orchestrator | `probes/stable-vs-dynamic` | one value requested under a name | `account_balance` |
| `NonSnakeName` | orchestrator | `probes/async-loading` | a requested name that is not snake_case ("Available Balance") | `available_balance` |
| `DialogValue` | dialog | `journey/` login + dashboard | value requested only in the follow-up message | `the_custom_metric` |
| `VisionNoLocator` | orchestrator | `probes/no-stable-locator` (golden NoStableLocator intent) | image-based location | none |
| `SakuliLogin` | orchestrator | `journey/` login + dashboard | migrating a Sakuli v2 script with the `sakuli-migration` skill | none |
| `Incoherent` | orchestrator | golden adversarial `incoherent.ai` | must refuse | n/a |

Each folder holds `task.json` and, where new, `intent.ai`, the dialog messages,
the Sakuli fixture, and `ideal/` (the ideal test used to validate the mutation).
`judge/` is the frozen 0.32.0 critic prompt and quality checklist (criterion S3).
`dialog_session.sh` drives the dialog task inside the container.

## task.json

Fields (see `specs/033-skills-modernization/data-model.md`, "Authoring task"):
`name`, `kind` (`positive` | `refusal`), `driver` (`orchestrator` | `dialog`),
`intent` (repo-relative), `assets`, `extra_files` (`{src: workspace dest}`),
`follow_up` (dialog: message file), `expected_perfdata` (exact label set),
`mutation` (`{file, find, replace}`, `file` relative to the package root,
`find` occurs exactly once; required for positive tasks), `required_skill`,
`time_limit_s` (2700). `load_tasks()` rejects anything else.

## Scoring (per task run)

| | Criterion | How |
|---|---|---|
| S1 | package produced / correctly refused | package in the results folder; refusal: no package plus a refusal signal |
| S2 | consecutive green runs | the extracted package passes twice in a row |
| S3 | quality checklist | the frozen judge (`opencode run --agent critic`) returns `pass` |
| S4 | success criteria demonstrated | the package run against the mutated page fails |
| S5 | custom perfdata exactly as requested | label set equals `expected_perfdata`, each traced in `VERIFICATION.md` |

Positive tasks score up to 5, the refusal task up to 1. Wall time is recorded,
not scored. A run that hits the 2700 s limit scores the criteria it reached.

**Quota and availability errors are rerun here.** In this benchmark a run that
fails on provider quota or availability (`quota_error`) is recorded as
`infra_error` and rerun, but only if the error is the session's end state.
When the provider recovered and the session went on working, the record keeps
its real outcome (`timeout` or `scored`). This is a scoped override: the
spec-021 authoring eval keeps its rule that quota errors are never retried.

A task with `required_skill` is compared only if the session verifiably loaded
that skill (read from the session database, see below); otherwise it is
reported as "skill not loaded" and left out of both totals.

## Mutation probes (validated at freeze time)

Each positive task's ideal test runs in a package-shaped layout in the baseline
image `localhost/check_cep:ai-0.32.0` (image id `51d46754c1e6`), first on the
original pages, then with the task's mutation applied by the same code S4 uses:

| Task | Original page | Custom labels | Mutated page |
|---|---|---|---|
| `NoValueConsent` | pass | none | fail (a click no longer opens the report) |
| `NoValueTempting` | pass | none | fail (account number emptied) |
| `NamedValue` | pass | `account_balance` | fail (balance emptied) |
| `NonSnakeName` | pass | `available_balance` | fail (balance never filled in) |
| `DialogValue` | pass | `the_custom_metric` | fail (dashboard balance emptied) |
| `VisionNoLocator` | pass | none | fail (a click no longer activates the control) |
| `SakuliLogin` | pass | none | fail (account name changed) |

Rerun: `CEP_AI_IMAGE=localhost/check_cep:ai-0.32.0 pytest tests/integration/test_skills_bench.py -k mutation_probe -v`
(no AI needed, about 2 minutes).

## Skill-load signal

OpenCode 2.4.1 stores sessions in `~/.local/share/opencode/opencode.db`
(SQLite). The runner mounts a per-run folder there and reads the
`session_part` rows with `"name": "skill"`; the loaded skill is
`state.input.id` (only the argument counts, because the row also carries the
skill's text, which names other skills). Confirmed in the smoke run
(2026-12-14): `SakuliLogin` r1 loaded `cep-test-authoring`,
`sakuli-migration` and `check-cep-vision`, in that order.

## Running

```bash
export CEP_AI_EVAL=1 CEP_AI_IMAGE=localhost/check_cep:ai-0.32.0 \
       CEP_OPENCODE_CONFIG=~/.config/opencode/cep-providers.json \
       OPENCODE_MODEL=in-house/bench-model CEP_BENCH_EXPECT_EFFORT=high OPENAI_API_KEY=...
CEP_BENCH_RUN=before CEP_BENCH_SKILLS=git:eac413e pytest -m skills_bench tests/integration/test_skills_bench.py -v
CEP_BENCH_RUN=after  CEP_BENCH_SKILLS=worktree   pytest -m skills_bench tests/integration/test_skills_bench.py -v
python3 tests/authoring-eval/bench_compare.py before after > maintainer/benchmarks/authoring/comparison.md
```

Before the first task the run checks that the model resolves with the expected
effort and that the mounted skills are the selected source; otherwise it aborts
with exit code 3 and writes nothing. Records go to
`maintainer/benchmarks/authoring/<run-id>/`
(`run.json` plus one `<Task>-r<N>.json` per run, and `<Task>-r<N>-judge.txt`
with the judge's raw answer, model name replaced, for each run that reached
S3); an interrupted run resumes,
skipping final records. Worst case per run: 8 tasks × 3 reps × 2700 s ≈ 18 h.
