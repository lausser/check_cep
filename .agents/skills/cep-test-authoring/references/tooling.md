# Authoring tools and files

Reference for the two image tools, the intent file, the files a session
writes, and how a test's values become performance data. The rules for using
them are in `SKILL.md`; this file says exactly what the tools do.

## cep_authoring — unattended authoring loop

```bash
cep_authoring [OPTIONS] <intent-file.ai>
```

Runs one session without a person: per iteration PREFLIGHT → AUTHOR → RUN
(consecutive clean runs) → CRITIC → GATE; a passed GATE packages the test, a
failed one starts the next iteration with the critic's findings.

| Option | Default | Meaning |
|---|---|---|
| `-n N`, `--max-iterations N` | 5 | hard iteration cap |
| `-r N`, `--clean-runs N` | 2 | consecutive clean `npx playwright test` runs required |
| `--dry-run` | off | PREFLIGHT only: validate and report, run nothing |
| `-h`, `--help` | | usage, exit 2 |

Exit codes (shell codes, not monitoring states):

| Code | Meaning |
|---|---|
| 0 | package produced |
| 1 | no package: the iteration cap was reached |
| 2 | PREFLIGHT or usage error, or the workspace is not writable |
| 3 | refused: an author session wrote the line `CEP-AUTHORING: REFUSED` into `VERIFICATION.md` and exited 0; no RUN, critic or package follows. A refusal line from an earlier attempt is removed before each session |
| 3 | interrupted (formerly 130) |

PREFLIGHT fails (exit 2) when the intent lacks one of `# Test Intent:`,
`## Target URL`, `## Desired Flow`, `## Success Criteria`,
`## Lessons Learned`; when an `@file` it references does not exist in the
workspace; when a `google/*` model has no `GEMINI_API_KEY`; or when an
explicitly set `OPENCODE_MODEL` does not resolve (`cep_model check`).

The GATE passes when the clean runs succeeded, the critic's verdict is
`pass`, and `VERIFICATION.md` exists. It does not read the quality checklist;
a session walks the checklist itself.

Files it writes, `<TestName>` being the intent's file name without `.ai`:

| File | Content |
|---|---|
| `$CEP_RESULTS_DIR/<TestName>-metrics.json` | `iterations_used`, `model_turns`, `wall_seconds`, `outcome` (`packaged`, `cap_reached`, `preflight_fail`, `workspace_unwritable`, `refused`), `model`, `effort` |
| `$CEP_RESULTS_DIR/<TestName>-progress.md` | progress report when the cap is reached or a session refused |
| `$CEP_RESULTS_DIR/<TestName>-<YYYYMMDD>.tar.gz` | the package (via `cep_package`) |

`CEP_RESULTS_DIR` defaults to `/home/pwuser/results`. Playwright output goes to
`/home/pwuser/scratch/`. With `HEADED=1` (set by `check_cep --headed` or
`--vnc`) the verification runs are visible, paced by `CEP_SLOW_MO`.

## cep_package — build the deployable archive

```bash
cep_package [<dir>]        # <dir> defaults to the current directory
```

Packs the service workspace into
`$CEP_RESULTS_DIR/<TestName>-<YYYYMMDD>.tar.gz`: a top folder `<TestName>/`
with the whole workspace (dotfiles included) and a `KNOWLEDGE.md` snapshot
of `$CEP_KNOWLEDGE_FILE`. The test name comes from the single `*.ai` file.

It stops with exit 2 when the workspace has no intent file or several, no
`*.test.ts|js` / `*.spec.ts|js`, no `playwright.config.ts`, or no
`VERIFICATION.md`. It warns, and still packages (exit 0), when it finds what
looks like a cleartext secret outside `.env`.

## The intent file

One `<TestName>.ai` per workspace. Template: `references/intent-template.ai`.

| Section | Required | Content |
|---|---|---|
| `# Test Intent: <TestName>` | yes | title; `Site:`, `Requested by:`, `Date:` below it are informational |
| `## Target URL` | yes | where the test starts |
| `## Desired Flow` | yes | the manual session, step by step |
| `## Element Hints` | no | labels, layouts, `@assets/<file>.png` screenshots |
| `## Values to Capture` | no | values to record as performance data |
| `## Success Criteria` | yes | what must be true; never edited by a session |
| `## Lessons Learned` | yes (may be empty) | below the "DO NOT ALTER" marker; sessions add dated bullets |

Everything above the "DO NOT ALTER THE LINES ABOVE" marker is the author's.
`@name` references resolve relative to the workspace.

## Files a session keeps

| File | Rule |
|---|---|
| `VERIFICATION.md` | six sections: Verified, Assumed, Could not verify, Deviations, Human inspection advisory, Custom metrics (each custom label with its quoted origin, see the perfdata rule in `SKILL.md`); a cleartext password adds a line starting with `WARNING: CLEARTEXT PASSWORD` (the orchestrator repeats it) |
| `$CEP_KNOWLEDGE_FILE` | `/home/pwuser/knowledge/KNOWLEDGE.md`, outside the workspace, shared by all services of the site; site-general findings only, never credentials |
| `README.md` | optional notes about this one test |

## Performance data

check_cep reads three kinds of values from a run (since 0.31.0 every label
it generates is lowercase snake_case):

| Source | Label | Unit |
|---|---|---|
| each `test.step()` | the step title in snake_case (`sign_in`) | ms |
| the test, the whole run | `test_duration`, `run_duration` | ms |
| a stdout line `NagiosPerfData: '<label>'=<number><unit>` | `<label>` as written | optional: lowercase letters or `%` |
| an annotation `{ type: 'perfdata_<name>', description: '<number><unit>' }` | `<name>` in snake_case | optional, as above |

The number is non-negative (`4250.00`, not `-3` or `1,234`). Example from
`examples/MultiPageJourney/` (the sample app's dashboard):

```ts
const balanceText = (await page.locator('#account-balance').textContent()) ?? '';
const balance = toNumber(balanceText); // "€ 4,250.00" → "4250.00"
console.log(`NagiosPerfData: 'available_balance'=${balance}`);
```

Thresholds are not part of the test: the operator sets them on the check with
`--warningx` / `--criticalx` against these labels.
