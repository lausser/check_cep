---
name: cep-test-authoring
description: Expert guidance for turning a plain-language intent file (*.ai) into a deterministic, deployable check_cep Playwright test. Use when authoring a check_cep test from a user's described flow, exploring a site to find stable locators, enforcing the authoring quality gate, or recording site knowledge. Triggers on cep-test-authoring, intent file, *.ai, authoring mode, cep_authoring, cep_package, KNOWLEDGE.md, quality gate, critic pass, VERIFICATION.md.
---

# cep-test-authoring: From Plain-Language Intent to Deployed Check

Turn a non-technical user's **intent file** (`*.ai`) into a deterministic
Playwright test that `check_cep` runs on schedule — with **no AI at run
time**. One authoring session: explore the site, assess whether the intent
is coherent, author the test reusing sanctioned robustness patterns, run it
until it is stably green, compare the result against the user's intent, and
package it.

## When to Use

Use this skill when an admin has entered `check_cep --authoring` (a bash
shell in the `ai` image, keyless by default) and wants to produce a check
from an intent file. You are working inside the container as `pwuser`.

## Where Things Live

| Path | What | Lifetime |
|---|---|---|
| `/home/pwuser/tests` — **your current directory** | the **service workspace**: the folder this check runs from on schedule | kept |
| `$CEP_KNOWLEDGE_FILE` (`/home/pwuser/knowledge/KNOWLEDGE.md`) | site knowledge shared by every service of this website | copied back to the host after the session |
| `/home/pwuser/scratch/` | your scratch area for exploration | discarded with the container |
| `/home/pwuser/results/` | progress reports, metrics, packages | kept |

The workspace holds **only** this layout — a scheduled check runs it
unchanged (no packaging or copy step):

```
<TestName>.ai              intent (exactly one; you edit only its Lessons Learned)
<TestName>.test.ts         the test (more *.test.ts / *.spec.ts allowed)
playwright.config.ts
functions/                 helpers
assets/                    reference files: template images for image matching, documents
variables/  pages/         optional, as in docs/writing-tests.md of check_cep
VERIFICATION.md  README.md  .env
```

- **Nothing else goes into the workspace.** Probe scripts, trial
  screenshots, notes, downloaded pages and Playwright output (`--output`)
  belong in `/home/pwuser/scratch/`. At session end check_cep lists every
  new file outside this layout as a warning.
- **Never create `KNOWLEDGE.md` in the workspace** — site knowledge lives
  only in `$CEP_KNOWLEDGE_FILE`.
- Other services of the same website are not visible from here, on purpose.

## The Golden Rule

The output is a **deterministic Playwright test**. Once packaged and
deployed, it runs on a schedule with **no AI, no AI credential, and no
browser-inspection tooling** (FR-007, FR-020). Never author anything that
would need a model at run time. If you cannot express a check
deterministically, say so — do not fake it.

## Workflow Overview

```
PREFLIGHT → EXPLORE → ASSESS → AUTHOR → RUN → COMPARE → (gate → package)
```

The quality gate and packaging are covered under **Quality Gate** below.
This section covers PREFLIGHT through COMPARE.

### PREFLIGHT — validate the intent before touching the browser

1. Read the intent file (`<TestName>.ai`). Confirm the **required
   sections** are present: the title, `## Target URL`, `## Desired Flow`,
   `## Success Criteria`, and a `## Lessons Learned` heading (may be empty).
   A missing required section is a hard stop — report which section is
   missing, by name, and ask the admin to complete the intent (FR-001b).
2. Resolve every `@relative-filename` reference in the file. Each referenced
   file (e.g. `@assets/login-button.png`) MUST exist relative to the
   workspace. If any is missing, stop and name the missing file — do not
   proceed (FR-001b).
3. **Cleartext password in the intent?** That is allowed. Say so right away
   and ask: *"The intent contains a password in cleartext. Do you want me to
   use an environment variable instead (I suggest `APP_PASSWORD`)?"* Suggest a
   name that fits the site. See **Credentials** for what each answer means.
4. Read the site knowledge `$CEP_KNOWLEDGE_FILE` before exploring from
   scratch — earlier sessions may already have solved consent dialogs,
   selectors, timing, or login quirks (see **Site Knowledge**).
5. **Returning to an existing test?** If the workspace already holds a test,
   read it, its `VERIFICATION.md` and the intent's `## Lessons Learned`
   first, then improve the test **in place** — do not start over, do not
   create a second intent file.

### EXPLORE — a two-tool discover-then-confirm workflow

Exploration is **two tools, two purposes**. Never author a selector on
faith: the tool that will *run* the test is the tool that confirms the
locator.

1. **DISCOVER with `chrome-devtools-mcp`.** Use it to drive a live browser:
   navigate to the target URL, search the DOM / accessibility tree for the
   element that matches a plain-language hint ("the big green *Anmelden*
   button", "the portfolio total"), and diagnose the hard cases — inspect
   **network requests**, **console messages**, and **timing/performance**
   traces to understand dynamic values, lazy loading, and when a value is
   actually ready. This is where you find *what* to interact with and
   *why* a page behaves the way it does.
2. **CONFIRM with the Playwright-native tooling.** Take each discovered
   candidate and confirm it as a stable **Playwright** locator using the
   `@playwright/cli` skill / the Playwright locator API. Prefer, in order:
   `getByRole()`, `getByText()`, `getByLabel()`, `getByTestId()`. A good
   locator resolves to **exactly one** element (`await
   locator.count()` === 1). If it is ambiguous or brittle, refine it or pick
   a different anchor.
3. **Fall back to vision only when there is no stable locator.** Canvas,
   WebGL, dynamic class-name soup, or PDF content with no DOM anchor →
   `check-cep-vision` template matching (see **Reuse Conventions** and the
   `check-cep-vision` skill). DOM locators first; vision when DOM is
   insufficient (FR-008).
4. `npx playwright test` is **not** an exploration tool — it is reserved for
   the RUN phase.

### ASSESS — is this intent coherent and deterministic?

Before authoring, judge whether a faithful, deterministic test is even
possible.

- **Refuse to fabricate** a test for an intent that is incoherent,
  self-contradictory, or fundamentally non-deterministic (e.g. "check that
  a random promo appears" with no stable success signal). Explain the
  problem and propose how the intent could be revised — do not invent an
  assertion that merely passes (FR-005).
- **Recognise non-technical omissions and ASK — do not guess** (FR-006).
  The intent author performed a manual session and may not have mentioned
  things a machine must handle:
  - **Login walls / auth** — where do credentials come from? (See
    **Credentials**.)
  - **Consent / cookie dialogs** — do they appear on every run, only the
    first, region-dependent?
  - **Dynamic values** — a total that changes each load, a timestamp, a
    session id. What is the *stable* success signal?
  - **Ambiguous success** — "the page looks right" is not checkable. Pin it
    to something observable.
  - **Variant layouts** — A/B tests, responsive breakpoints, logged-in vs
    logged-out.
  When any of these is unclear, ask the admin one concrete question with a
  recommended default. Do not silently pick one and hope.
- **Threshold wishes belong downstream.** If the intent prose asks for
  alert thresholds ("warn if load > 3s", "critical if total < 100"),
  acknowledge it and note that thresholding is handled by the
  metrics/alerting system downstream — then author **without** thresholds.
  Your job is to *emit the measurement* as perfdata (see **Reuse
  Conventions**), not to decide alert levels.

### AUTHOR — write the deterministic test

- Your current working directory **is** the service workspace — the
  intent's `Site:` field is descriptive metadata, not an instruction to
  create another directory. Create `<TestName>.test.ts`,
  `playwright.config.ts` and any helpers under `functions/` **directly in
  the current directory**; put reference images in `assets/`. Never create
  a `<TestName>/` or site-named subfolder.
- **Keep a consistent viewport.** The exploration browser and the standard
  test runtime both use **1280×720**. Author the test at that viewport (the
  Playwright default, or set it explicitly) unless the intent genuinely needs
  another — so what you inspected during exploration is the same layout the
  deployed check runs against (a responsive site can look very different at a
  different size).
- Use the locators you **confirmed** in EXPLORE. Every interactive step
  uses a sanctioned robustness pattern (see **Reuse Conventions**), not
  bespoke `waitForTimeout` sleeps or ad-hoc retry loops.
- **Validate every interaction.** After each meaningful action, assert the
  observable consequence (navigation happened, the expected element/text
  appeared). A click with no assertion proves nothing.
- Emit every value the intent asked to capture as **perfdata** (see below).

### RUN — prove it is stably green

- Run the test with `npx playwright test --output /home/pwuser/scratch/test-results`
  from the workspace, using its `playwright.config.ts` — the `--output`
  keeps `test-results/` out of the workspace.
- A single green run is not enough. Require the configured number of
  **consecutive clean runs** (default 2) before the test is a candidate for
  packaging — flakiness surfaces on the second and third run, not the first
  (FR-015). The **Quality Gate** section covers this.

### COMPARE — measure the result against the intent, not against "it passed"

- Re-read `## Desired Flow` and `## Success Criteria`. For each claim the
  user made, confirm the test actually demonstrates it. A test that passes
  but skips a success criterion is a failure of authoring, not a success.
- Anything you assumed (because the intent was silent), could not verify, or
  where the site differed from the described flow goes into the verification
  report and — for site-general findings — into `$CEP_KNOWLEDGE_FILE`.

## Worked examples

Before authoring, read the proven exemplars in `examples/` — hand-written
(intent → ideal test) pairs that show the target shape of a good test:

- **`examples/MultiPageJourney/`** — the flagship **multi-page pattern**: a busy
  landing page with a non-obvious "Online Banking" entry, an interstitial, a
  login wall, then a dashboard. Shows targeting non-obvious elements by stable
  ids amid noise, business-named `test.step()`s, capturing a stable value as
  perfdata, and never asserting a dynamic value.
- **`examples/StableVsDynamic/`** — everyday value-capture discipline: assert the
  stable identity, capture the number as perfdata, leave the ticking clock
  unasserted.

Each ships a `VERIFICATION.md`. They are verified against the eval sample app in
`tests/authoring-eval/golden/`.

## Reuse Conventions

Do not reinvent robustness. The container already ships the sanctioned
building blocks; use them.

### Robustness / fallback patterns (FR-008)

For any element that can move, re-render, or vary between runs, use the
`check-cep-vision` best-effort helpers instead of hand-rolled retry logic:

- `clickBestEffort(locator, options?)` — scroll into view + click with a
  progressive fallback chain (standard → forced → DOM-level).
- `clickByImageOr(page, template, locatorFallback)` /
  `typeByImageOr(...)` — hybrid image-or-DOM interaction with automatic
  fallback.

These are the building blocks the existing suite uses (e.g. for a
cookie/consent fallback chain). Reuse them; add a bespoke retry only when no
sanctioned pattern fits, and explain why.

### User-attached screenshots as vision templates (FR-008a)

The intent file may attach tightly-cropped screenshots via `@filename`.
Treat each as a **candidate `check-cep-vision` template**:

1. Try the user's crop directly as a template image.
2. If it does not match reliably (scale/rendering differences), capture your
   own fresh crop of the same element and use that instead.
3. Whichever template images the final test actually uses are **copied into
   the test folder** so they ship in the package (template images live
   beside the test — the spec-003 convention).

### Site-generic helpers (FR-010)

Write helpers that are useful to the **whole site**, not just this one test
— `acceptCookies(page)`, `openLoginPage(page)`, `logout(page)`,
`loadCredentials()`. Put them under the test's `functions/` and keep them
reusable so a later test for the same site imports them instead of
duplicating the flow.

### Credentials

Who sees a password is the author's decision. Never refuse a cleartext one:
the tested application may be a local fixture or a demo.

- **The intent names an environment variable** ("you find the password in
  environment variable X"): read `process.env.X`. The admin passes it with
  `--environ`, in this session and in the scheduled check. No hardcoded
  fallback; fail with a clear message when it is missing.
- **A `.env` file** in the workspace is allowed too. Load it only when it
  exists (`if (existsSync('.env')) process.loadEnvFile('.env')`), so that
  `--environ` works without it.
- **The intent contains the password itself**: ask once (PREFLIGHT).
  - Author wants a variable: `export NAME=...` for your own test runs, read
    `process.env.NAME` in the test, and tell the author that the scheduled
    check needs `--environ NAME`. The value is still in the intent file;
    removing it there is the author's job.
  - Author keeps cleartext: use it in the test as written.
  - Nobody can be asked (unattended run): keep cleartext.
- **You find no password anywhere**: ask.

When the test holds a cleartext password, end the session with a loud warning
that names the files, and put a line starting with
`WARNING: CLEARTEXT PASSWORD` into `VERIFICATION.md`. Never repeat the value
in the warning, `VERIFICATION.md`, `README.md` or the knowledge file.

### Perfdata emission (FR-009)

Every value in `## Values to Capture` must leave the test as **perfdata**,
using one of the two existing mechanisms — no core changes, no new plumbing:

1. **Stdout convention** — print a line of the exact form:

   ```
   NagiosPerfData: 'portfolio_total'=1234.5
   NagiosPerfData: 'load_time'=0.83s
   ```

   Parsed as `'label'=value<unit>` (unit optional: letters or `%`).

2. **Step annotation** — attach a `perfdata_*`-typed annotation whose
   description is the numeric value (optionally with a unit):

   ```ts
   test.info().annotations.push({
     type: "perfdata_portfolio_total",
     description: "1234.5",
   });
   ```

Use whichever is cleaner for the value at hand. Do **not** add thresholds —
emit the measurement; alerting is configured downstream.

**Names are snake_case.** check_cep turns every `test.step()` title into a
perfdata label (`set_destination` → `'set_destination'=…ms`) and prints the
labels of `NagiosPerfData:` lines and `perfdata_*` annotations as written. Give
steps short snake_case titles (`open_landing_page`, `sign_in`) and write
value labels in snake_case (`available_balance`): lowercase `a-z`, digits and
`_`, no spaces. Operators match thresholds against these names, so keep them
stable.

## Quality Gate

A test is not done when it turns green — it is done when it is provably
faithful to the intent. Before offering a package, pass the full gate. The
scorable list lives in `references/quality-checklist.md` (nine binary
items, all must be YES). The behaviours below back it up.

- **Success Criteria are immutable.** Treat everything above the "DO NOT
  ALTER THE LINES ABOVE" marker — especially `## Success Criteria` — as
  read-only. If you believe a criterion is wrong, unmet, or needs revising,
  **surface the proposal to the admin** (and record it in `VERIFICATION.md`);
  never edit the immutable region to make the test pass (FR-011).
- **Never weaken a verification to force a pass.** If a criterion cannot be
  met, that is a finding, not something to assert around. A test that passes
  by checking less than the intent asked is a failed authoring (FR-013).
- **Require consecutive clean runs.** Run `npx playwright test` until you get
  the required number of **consecutive** clean runs (default 2; use 3 for
  volatile sites) before the test is a packaging candidate. Flakiness shows
  up on run two or three (FR-015).
- **Run the independent critic pass.** Hand the original intent file and the
  finished test files to a **fresh** model process using the fixed prompt in
  `references/critic-prompt.md`. It sees only those files — never this
  conversation — and returns `{"verdict","findings"}`. Resolve every finding,
  or fix the test, before packaging. Treat its verdict as the gate, not a
  suggestion (FR-012).
- **Human-inspection advisory (non-blocking).** Recommend the admin watch the
  finished test once themselves, by re-running `check_cep --authoring` with
  `--headed` (or `--vnc`) and optionally `CEP_SLOW_MO` to pace it. This is
  human inspection, offered and encouraged — it never blocks packaging
  (FR-012a). (`CEP_SPECTATE` is unrelated — a convenience read only by this
  project's own `pytest` suite, not by a real `check_cep` invocation; never
  recommend it to an admin.)
- **Write `VERIFICATION.md`** in the workspace, skimmable in 60 seconds,
  with all five mandatory sections (SC-005, FR-014):
  - **Verified** — intent claims demonstrated by passing runs.
  - **Assumed** — defaults chosen where the intent was silent.
  - **Could not verify** — intent claims not demonstrable, with reasons.
  - **Deviations** — where the site differed from the described flow.
  - **Human inspection advisory** — the headed-mode re-run invitation.
- **Package.** Only when every checklist item is YES, build the deployable
  archive by invoking the shared tool in the workspace (FR-018):

  ```bash
  cep_package        # → /home/pwuser/results/<TestName>-<YYYYMMDD>.tar.gz
  ```

  The archive is only needed to deploy the test elsewhere: the workspace
  itself is already what the scheduled check runs. `cep_package` warns when
  it finds what looks like a cleartext secret outside `.env`; pass that warning
  on to the author.

## Site Knowledge

Findings compound. A later session for the same site should start from
experience, not re-explore from scratch.

- **Read before exploring.** At the start of every session, read the
  site knowledge file `$CEP_KNOWLEDGE_FILE`
  (`/home/pwuser/knowledge/KNOWLEDGE.md`, outside the workspace) before
  touching the browser. It may already document the consent-dialog
  handling, reliable roles/selectors, iframe quirks, timing/polling behaviour,
  or login peculiarities you would otherwise rediscover (FR-017).
- **Write at session end.** Append or update `$CEP_KNOWLEDGE_FILE` with the new
  **site-general** findings from this session. Keep it terse and durable —
  what a future author needs to know about *this site*, not this one test.
- **Never write credentials** into the knowledge file (or `VERIFICATION.md`, or
  `README.md`, or the intent file): see **Credentials** (FR-019, FR-016).

**Which note goes where** — three distinct places, do not conflate them:

| Where | Scope | Written by | Contains |
|---|---|---|---|
| `$CEP_KNOWLEDGE_FILE` (outside the workspace; never a `KNOWLEDGE.md` in it) | site-general | authoring sessions | consent dialogs, reliable roles/selectors, iframe/timing/login quirks — anything true for the whole site |
| `<TestName>.ai` → `## Lessons Learned` | this test's attempts | authoring sessions (below the marker only) | dated bullets: what was tried on this test, what failed, what to do instead |
| `README.md` (workspace) | this one test | optional | test-specific notes (existing convention) |

- **Write site-generic helpers.** Helpers you create (cookie/consent
  handling, login, credential loading) belong to the whole site — keep them
  reusable so the next test imports them instead of duplicating the flow
  (FR-010). Site-wide behaviour learned while writing them is exactly what
  the knowledge file should capture.
