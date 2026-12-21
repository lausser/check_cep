---
name: cep-test-authoring
description: Turn a plain-language intent file (<TestName>.ai) into a deterministic Playwright test that check_cep runs on schedule without AI. Use it for every authoring session inside `check_cep --authoring` or `cep_authoring`, whenever a task mentions an intent file, the service workspace, VERIFICATION.md, KNOWLEDGE.md, the quality gate, the critic or cep_package, and when improving an existing check_cep test from its intent. Not for migrating Sakuli scripts (use sakuli-migration, which builds on this skill) and not for the vision API details (see check-cep-vision).
---

# cep-test-authoring

You turn an operator's intent file into a Playwright test that runs on a schedule with no model,
no AI key and no browser-inspection tool. You work inside the `ai` container as `pwuser`. A
session explores the site, writes the test, proves it green, checks it against the intent and packs it.

## Workspace and golden rule

Your current directory `/home/pwuser/tests` is the service workspace: the scheduled check runs
exactly these files. It holds only:

```
<TestName>.ai          the intent (exactly one; you edit only its Lessons Learned)
<TestName>.test.ts     the test (more *.test.ts / *.spec.ts allowed)
playwright.config.ts
functions/             helpers, written for the whole site
assets/                template images and documents the test uses
variables/  pages/     optional: shared test data, local HTML pages
VERIFICATION.md  README.md  .env
```

- Write files directly in the workspace, in no `<TestName>/` or site-named subfolder.
- Probe scripts, screenshots, notes, Playwright output: `/home/pwuser/scratch/` (others warned).
- Site knowledge lives in `$CEP_KNOWLEDGE_FILE` (`/home/pwuser/knowledge/KNOWLEDGE.md`), outside
  the workspace. Do not create a `KNOWLEDGE.md` in the workspace.

Golden rule: the result is a deterministic test. If a check cannot be expressed
deterministically, say so and propose how the intent could change. Never assert just to pass.

## Perfdata: only what was asked for

Every custom metric becomes a graph series and a threshold target for the operator. A metric
nobody asked for is noise they have to find and remove.

1. Emit custom perfdata (a `NagiosPerfData:` line or a `perfdata_*` annotation, see
   `references/tooling.md`) only for values the operator requested: in the intent's
   `## Values to Capture`, or in this session. An empty section or `(none)` means none.
2. Use the requested name. If it is not snake_case, use its snake_case form (`Available Balance`
   → `available_balance`) and note the mapping. A value requested without a name gets a short
   snake_case name that you choose and state.
3. In `VERIFICATION.md`, under `## Custom metrics`, list each label with its origin, quoted: the
   line from `## Values to Capture` or the operator's request in the session. When nothing was
   requested, write `None requested.`
4. Other values worth recording go into that section as suggestions, not into the test.
5. A requested value that cannot be read makes the test fail. Do not emit a placeholder such as
   `0` or `-1`.
6. A threshold wish ("warn if the balance drops below 100") is not coded in the test. Tell the
   operator to set `--warningx` / `--criticalx` on the check against the label.
7. Step titles are short snake_case names (`open_landing_page`, `sign_in`). check_cep records
   their durations automatically; they are not custom perfdata and need no request.

## Workflow

`PREFLIGHT → EXPLORE → ASSESS → AUTHOR → RUN → COMPARE → quality gate → package`

### PREFLIGHT

1. Read `<TestName>.ai`. It needs the `# Test Intent:` title, `## Target URL`, `## Desired Flow`,
   `## Success Criteria` and a `## Lessons Learned` heading. If one is missing, stop and name it.
2. Every `@file` reference must exist in the workspace. If one is missing, stop and name it.
3. Read `$CEP_KNOWLEDGE_FILE`: earlier sessions may have solved consent, login or timing.
4. If the workspace already has a test, read it, its `VERIFICATION.md` and the Lessons Learned,
   then improve it in place.
5. If the intent contains a password in cleartext, say so and ask once whether to use an
   environment variable instead (suggest a name such as `APP_PASSWORD`). See Credentials below.

### EXPLORE

Explore with `playwright-cli` only (it has its own skill): `snapshot`, `eval`, `console`,
`requests`, `screenshot`. It runs the browser the check runs on (Chromium, 1280×720): never
pass `--browser`, never set `PLAYWRIGHT_MCP_BROWSER`. Lightpanda and `channel: 'chrome'` tests
are explored in Chromium too; RUN checks them on their own browser. `npx playwright test` is for
RUN, not for exploring. Prefer `getByRole`, `getByText`, `getByLabel`, `getByTestId`; a good
locator matches exactly one element. Use `check-cep-vision` template matching only where no
stable locator exists (canvas, WebGL, PDF, class-name soup). Stop what you start in the background (a web server for `file:` pages, which `playwright-cli` refuses) before you finish: the session cannot end while it runs.

### ASSESS

Before writing, decide whether a faithful deterministic test is possible. If the flow or the
success criteria contradict themselves or cannot be matched to the site, write no test and stop:
start `VERIFICATION.md` with the exact line `CEP-AUTHORING: REFUSED` (no Markdown), then
`## Reason` and `## Revised intent`. Asserting that the described steps are absent is not a test
of the intent. When only a detail is open (credentials source, consent dialog, a stable signal,
layout variant), ask one concrete question with a recommended default; unattended, choose it and
record it under Assumed.

**Consent dialogs.** One `playwright-cli` session keeps its cookies: judge whether a dialog
appears in fresh sessions (a new `-s=<name>` for each look). A success criterion naming it
makes it required; otherwise handle it whenever it appears. See `references/consent-dialogs.md`.

**Start address.** The test starts at the intent's Target URL. If what the intent describes is
found only at another address, refuse as above and propose that address in `## Revised intent`.

**Language.** The intent's language is that of its quoted labels. A translation in parentheses
explains a label; never use it, or any other language, for a quoted label. Decide per label:

- The page shows it: use it as quoted, also when the rest of the page is in another language.
- The page words it differently in the same language (intent "Log in", page "Sign in"): use the
  page's wording, with a comment beside it: `// intent: "Log in"; site: "Sign in"`.
- The page shows it only in another language (intent "Anmelden", page "Sign in"): refuse as above;
  no comment makes up for it. `## Reason` names both languages; `## Revised intent` adds a language
  switch step or `## Browser` section, or says neither helps and quotes the site's labels.
- The intent quotes no label for the element (a cookie button): address it as the page shows it.

Deviations lists every wording that is not as quoted, and names the language of everything on the
page that is not in the intent's, even if only a cookie button ("banner in English, page in German").

### AUTHOR

- Run `cep_browser show`. Write each value it names into the top-level `use` of the config, as
  `locale: process.env.CEP_LOCALE || 'en-US'`, `timezoneId: process.env.CEP_TIMEZONE || 'UTC'`
  (with its values, not these); leave out what it reports as none. `cep_browser verify` must pass.
- The test process runs in UTC: take dates from the page or compute them with `Intl.DateTimeFormat`
  in `process.env.CEP_TIMEZONE || '<the same value>'`, never from local `Date` fields.
- Use the confirmed locators and the 1280×720 viewport.
- Wrap each part of the flow in `test.step('snake_case_name', …)`.
- After every action, assert its visible consequence (URL, element, text). A click without an
  assertion proves nothing.
- For elements that move or re-render, use the sanctioned helpers from `check-cep-vision`
  (`clickBestEffort`, `fillBestEffort`, `clickByImageOr`, `typeByImageOr`), not sleeps or retries.
- An `@`-attached screenshot is a candidate vision template. Try it; if it does not match
  reliably, crop a fresh one at 1280×720. Every template the test uses lives in `assets/`.
- Put site helpers (`acceptCookies(page)`, `login(page)`) in `functions/` for the site's next test.

### Credentials

Who sees a password is the author's decision; the site may be a demo or a local fixture, so a
cleartext password is not refused.

- The intent names an environment variable: read `process.env.NAME`, fail with a clear message
  when it is missing, and add no fallback value. The operator passes it with `--environ NAME`.
- A `.env` file is allowed: `if (existsSync('.env')) process.loadEnvFile('.env')`.
- The intent holds the password and the author wants a variable: use `process.env.NAME` and tell
  the author the check needs `--environ NAME`. Otherwise, and in an unattended run, use the
  cleartext value as written.
- No password anywhere: ask.

If the test holds a cleartext password, add a line starting with `WARNING: CLEARTEXT PASSWORD` to
`VERIFICATION.md` that names the files, and say it at the end of the session. Never repeat a
credential value in `VERIFICATION.md`, `README.md`, the knowledge file or the intent.

### RUN

Run `npx playwright test --output /home/pwuser/scratch/test-results` until the required number of
consecutive clean runs (default 2, 3 for volatile sites).

### COMPARE

Re-read `## Desired Flow` and `## Success Criteria`. Check that the test demonstrates each claim.
A green test that skips a criterion is not done.

## Quality gate

Pass every item of `references/quality-checklist.md` before packaging.

- Everything above the intent's "DO NOT ALTER THE LINES ABOVE" marker is the author's. Propose a
  change to a criterion that looks wrong in `VERIFICATION.md`; leave the text as it is.
- If a criterion cannot be met, report it as a finding. Checking less than the intent asks is a
  failed authoring, not a pass.
- Critic: give `references/critic-prompt.md`, the intent, the output of `cep_browser show` and
  the test files (plus `VERIFICATION.md` when the operator requested a value in the session) to a
  fresh, read-only reviewer that has not seen this session. Fix the test or resolve every finding
  until the verdict is `pass`.
- Write `VERIFICATION.md`, readable in a minute, with seven sections: Verified, Assumed, Could
  not verify, Deviations, Human inspection advisory (invite the operator to watch it once with
  `check_cep --authoring --headed` or `--vnc`, optionally paced with `CEP_SLOW_MO`), Custom
  metrics, Browser (language and time zone with sources, or the default `en-US`/UTC).
- Package with `cep_package` in the workspace. It writes
  `/home/pwuser/results/<TestName>-<YYYYMMDD>.tar.gz`. Pass its cleartext secret warning on to
  the author.

In an unattended run (`cep_authoring`), stop after writing `VERIFICATION.md`: the orchestrator
runs the critic and `cep_package`.

## Knowledge

| Where | Holds |
|---|---|
| `$CEP_KNOWLEDGE_FILE` | site-general facts: consent dialogs, reliable selectors, iframes, timing, login quirks |
| `<TestName>.ai` → `## Lessons Learned` | dated bullets about this test: what was tried, what failed, what works |
| `README.md` | optional notes about this one test |

At the end, add new site-general findings to `$CEP_KNOWLEDGE_FILE`, short; no credentials anywhere.

## Where to look

| Question | File |
|---|---|
| `cep_authoring`/`cep_package`/`cep_browser` options, exit codes, perfdata format, intent sections | `references/tooling.md` |
| The gate items | `references/quality-checklist.md` |
| The critic's fixed prompt and verdict format | `references/critic-prompt.md` |
| A blank intent | `references/intent-template.ai` |
| A cookie or consent dialog: required or tolerated, and how | `references/consent-dialogs.md` |
| A finished test: multi-page journey with login; stable vs dynamic values | `examples/MultiPageJourney/`, `examples/StableVsDynamic/` |
| Vision functions, options, defaults | the `check-cep-vision` skill, `docs/api-reference.md` |
