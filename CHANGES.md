# Changes

Each section corresponds to a completed specification (spec). Specs are
the unit of release — when a spec is finished and merged, it becomes
available in the next container image build.

From 0.23.0 on, each release has a versioned heading
(`## X.Y.Z — YYYY-MM-DD — …`); see RELEASING.md.

---

## 0.36.0 — 2026-12-23 — Spec 036 — Repository Cleanup

A clone shows what users and contributors need. The maintainer's benchmark
records, reports and audits are gathered in one folder, `maintainer/`, that
nothing needs to build the images or run the tests. The plugin, the images and
their output do not change.

### Changed

- **Maintainer folder**: the skills benchmark records and `comparison.md`
  (were `tests/authoring-eval/results/`) are in `maintainer/benchmarks/authoring/`,
  the vision benchmark reports (were `tests/vision-bench/reports/`) in
  `maintainer/benchmarks/vision/reports/`, and the skills audit (was
  `tests/authoring-eval/skills-audit/`) in `maintainer/audits/skills-audit/`.
  Files are unchanged; earlier chapters below name the old paths.
- **Benchmark tools** read and write there: the skills benchmark,
  `bench_compare.py`, `run-bench.sh`, `make vision-smoke`, `make vision-gate`
  and `make vision-gate-freeze`. Report paths such as
  `reports/baseline/<run id>/report.json` in `gate.json` are relative to
  `maintainer/benchmarks/vision/`; `gate.json` is unchanged, so earlier reports
  still match its hash. `evaluate.mjs` and `freeze.mjs` take `--records <dir>`.

### Fixed

- **`.gitignore`**: the rule for the private top-level `etc/` also matched
  `omd-demo/etc/`, so six tracked demo files were tracked against an ignore
  rule. It is anchored to `/etc/` now.
- **Vision corpus in a fresh clone**: three lab scenarios render HTML pages
  from `playground/check-cep-vision-lab/fixtures/`, which were never
  committed, so `make vision-corpus` and `make vision-corpus-check` failed in
  every clone. These three files are tracked now, at the path the corpus
  manifest records; the manifest and the gate are unchanged. The vision
  benchmark README lists `make vision-corpus` before the check.
- **Layered-checks parity test in a fresh clone**: it compared with a
  baseline under the never-committed `specs/` folder and was skipped in every
  clone. The baseline is in `tests/integration/baselines/layered-parity/` now,
  and the test no longer skips.
- A link to the report viewer guide in the 0.26.0 chapter pointed to the old
  file name.

---

## 0.35.1 — 2026-12-21 — Cookie dialogs that appear only sometimes

An authored test no longer skips a cookie dialog that its intent requires, and it
handles one the intent tolerates however late it appears. In an acceptance
session the AI saw a shop's dialog only once, because its exploration browser had
kept the consent cookie, and wrote a test that went on without it.

### Changed

- **Authoring skill**: the AI checks a consent dialog in fresh browser sessions
  (a new session name each time) and counts how often it appeared. A success
  criterion that names the dialog makes it required; otherwise the test accepts
  it whenever it appears
  (`page.addLocatorHandler`) and records `consent_dialog: shown` or `not shown`.
  A required dialog that was missing is reported under Deviations with a
  proposed wording, never made optional (`references/consent-dialogs.md`).
- **Critic**: new point 10 fails a test that skips a required dialog, or that
  tolerates one with a single look after loading or without recording it.
  Quality checklist item 13 says the same.
- **Intent template and docs**: how to write a dialog the site may not always
  show: *"If a cookie dialog appears, accept it."*

### Fixed

- **Model not found on a busy or small host**: when the CPU is short (other
  browser checks running, a VM with one or two vCPUs), a cold `opencode models`
  can list the providers before they have all loaded. The preflight then
  stopped with "model … does not resolve" (exit 2) although the model was
  configured, and a second attempt worked. `cep_model` now lists again while
  the model is missing, three lists at most; so does the skills benchmark's
  model check.
- **Unattended session that never ended**: OpenCode does not end a session
  while a command it started in the background still runs. An AI that
  explored a local page through a web server of its own (`playwright-cli`
  refuses `file:` URLs) had written its test, then waited for that server
  until the harness killed it. `cep_authoring` now stops such jobs once the
  session has waited 300 s for them with no other output
  (`CEP_BACKGROUND_GRACE`) and goes on with the session's result; the skill
  tells the AI to stop what it started in the background.

### Tests

- Sample app probe `probes/consent-sometimes/` (dialog on about half of all
  loads, after a delay) with the golden case `ConsentSometimes` and a smoke test.
- `CEP_EVAL_TIMEOUT` sets the eval's limit per `cep_authoring` run (default
  900 s, which a slow local model can exceed with a green test).
- The skills benchmark keeps each judge answer as `<Task>-r<N>-judge.txt`
  next to the run's record, model name replaced.

---

## 0.35.0 — 2026-12-21 — Spec 035 — Browser Language and Time Zone

An authored test now sees the page its author described. Before, the AI
explored without a language while the test ran as `en-US`, so on a website that
follows the browser's language a check could pass on the wrong page. Existing
checks are unaffected: check_cep adds no language or time zone to a check.

### Added

- **Language and time zone of an authoring session**: each is taken from the
  first source that names it — the intent's optional `## Browser` section
  (`Language: en-US`, `Time zone: UTC`), the authoring call
  (`--environ CEP_LOCALE=…`, `--environ CEP_TIMEZONE=…`), the existing test, the
  authoring host's `LANG` and time zone. The session prints both with their
  source before the prompt; exploration, verification runs and the finished test
  present the same values. `--headed`/`--vnc` browsers show their own pages in
  that language, too.
- **The test carries the values**: `locale: process.env.CEP_LOCALE || '…'` and
  `timezoneId: process.env.CEP_TIMEZONE || '…'` in `playwright.config.ts`. The
  check presents them on every host; `--environ CEP_LOCALE=…` /
  `CEP_TIMEZONE=…` replaces them for a run; unlike other `--environ` values,
  these two are not masked in the output. The same pattern works in
  hand-written tests (docs/writing-tests.md).
- **`cep_browser`** in the AI image: `show` prints the session's values,
  `verify` checks the test's configuration against them.
- **`VERIFICATION.md`** has a seventh section, *Browser*.

### Changed

- The unattended `cep_authoring` packages a test only if `cep_browser verify`
  passes. The critic also rejects a test that uses a translation instead of a
  label the intent quotes. A label the site words differently in the same
  language may follow the site; the test and *Deviations* name both wordings.
- The AI no longer switches language silently: it notes a page in another
  language under *Deviations*, or refuses when the quoted labels cannot be
  reached.
- A test always starts at the intent's *Target URL*. If the AI finds the
  described page only at another address, it refuses and proposes that address;
  the critic rejects a test that starts elsewhere.
- Without any resolved language the AI explores as `en-US`, like the test.
- An authoring session ends with exit code 2 before the prompt when a language
  or time zone is invalid, or when the existing test's value cannot be
  determined and nothing else names one.
- `CEP_HOST_LOCALE` and `CEP_HOST_TIMEZONE` are reserved names: `--authoring`
  passes the host's language tag and time zone in them. `--environ` rejects
  them. No other mode sets them.
- An unattended run asks the critic once more when its answer has no readable
  verdict, instead of starting a whole new iteration. The repeated request is
  worded differently, because a caching model gateway answers an identical
  request with the same answer. Such answers are kept in
  `<TestName>-critic-unreadable.txt` in the results directory.

### Fixed

- The critic's verdict is found even when its answer quotes code with braces,
  such as `${balance}`, before or after the JSON. Such an answer counted as
  unreadable; the skills benchmark lost a point to it twice.

- After a critic rejection, the next iteration of `cep_authoring` receives the
  critic's findings, and the log shows them. Before, the AI was told only that
  the verdict was `fail` and had to guess the reason.
- A missing `VERIFICATION.md` is no longer reported to the AI as a critic
  rejection.
- `make image-ai` also tags `localhost/check_cep:ai-X.Y.Z` (the release),
  like `make image` tags `:X.Y.Z`. Before, the AI image carried only
  `ai-latest` and `ai-vP.Q.R`, the Playwright version.

### Known limits

- Lightpanda 1.0.7 ignores both settings.

## 0.34.0 — 2026-12-18 — Spec 034 — Component Updates and Authoring Refusal

Updated components, a lean AI image that explores with the browser the check
runs on, and an authoring run that stops when the intent cannot be turned
into a test. Checks need no change; a check with `channel: 'msedge'` now
fails (see below).

### Changed: components

Look-up 2026-12-17; a release younger than 7 days was not taken.

| Component | 0.33.0 | 0.34.0 | Reason |
|---|---|---|---|
| Playwright, base image, `@playwright/test` | 1.65.1 | 1.65.2 | security fix (dependencies with advisories); 1.66.0 too fresh |
| Lightpanda | 1.0.5 | 1.0.7 | screenshots and layout metrics from the layout engine, real-site CSS/JS fixes; 1.0.8/1.0.9 too fresh |
| OpenCode (`@opencode/cli`) | 2.4.1 | 2.5.1 | an author session now ends cleanly when a permission is declined; 2.6.0 too fresh |
| opencv-wasm | ^4.3.0-10 | 4.3.0-10 | held: already current, now an exact pin |
| pngjs | ^7.0.0 | 7.0.0 | held: already current, now an exact pin |
| Google Chrome | stable at build | stable at build, 159.0.8154.107 in the verification image | not pinned; recorded per run (below) |

`scripts/check-versions.py` (run by every `make` image target and in CI) now
fails on an AI package without an exact version, a version range in the
container `package.json`, a `git clone` in the Dockerfile, `@playwright/cli`,
`chrome-devtools-mcp`, `msedge` on a `playwright install` line, and an
`OPENCODE_VERSION` that differs between Makefile and Dockerfile.

### Changed: AI image and authoring

- **One exploration tool on the check's browser**: the agent explores with
  `playwright-cli` only, now a wrapper around the image's own Playwright, on
  Playwright's Chromium at 1280x720 — the headless shell when headless, the
  same Chromium as a check run when headed. Before, it explored on Google
  Chrome. Removed: chrome-devtools-mcp and its launcher (OpenCode registers no
  MCP server), the separate `@playwright/cli` package with its second
  Playwright, the `playwright-skill` and the git clones at build time.
  `~/.agents/skills` holds the three project skills and the playwright-cli
  skill. The AI image shrinks from 6.27 GB to 5.48 GB.
- **Deliberate refusal**: when the author session exits 0 with the line
  `CEP-AUTHORING: REFUSED` in `VERIFICATION.md`, `cep_authoring` stops at
  once: outcome `refused` in `<service>-metrics.json`, a HINT how to revise
  the intent, no package, exit code 3. Before, the feedback of the next
  iteration looked like a critic rejection and pushed the agent back to a
  partial test until the iteration cap. A refusal line left by an earlier
  attempt is removed before each session. Exit 3 is shared with a failed
  knowledge sync of `check_cep --authoring`; the output tells which.
- **Feedback headings**: RUN and packaging feedback to the next iteration
  carry their own headings instead of the critic's; packaging feedback
  includes `cep_package`'s output.
- **Exit codes stay within 0–3**: `check_cep --authoring` maps an interrupted
  session (130) and any other code above 3 to 3, with a line naming the code.

### Changed: check image

- **Microsoft Edge removed** (about 689 MB). A test with
  `channel: 'msedge'` fails with Playwright's "Chromium distribution 'msedge'
  is not found at /opt/microsoft/msedge/msedge". If you need Edge, build a
  derived image:

  ```dockerfile
  FROM ghcr.io/lausser/check_cep:0.34.0
  RUN npx playwright install --with-deps msedge
  ```

- **Google Chrome stays an opt-in** (`test.use({ channel: 'chrome' })`).
  Its version is written at build time and recorded per run as
  `versions.chrome` in `test-meta.json` (`"unknown"` when missing).
  See docs/writing-tests.md, "Google Chrome instead of Chromium".
- **`--vnc` screen 1920x1080** (was 1280x720), so the browser toolbar and
  the whole 1280x720 page fit on it; the page viewport is unchanged. If the
  picture looks stretched, the viewer window is smaller than the screen
  (docs/debugging.md).

### Fixed

- `--authoring --vnc` and `--shell --vnc` started no VNC server (the shell
  entry point skipped it); both now serve the display before the prompt.
- `make test-image-ai image-ai` in one call failed in `image-ai`: the skill
  copy ran once and the first AI build removed it.

### Benchmark

Rerun of the spec 033 skills benchmark on the new AI image, same model,
reasoning effort, three runs per task and 45-minute limit
(`tests/authoring-eval/results/comparison.md`, after-2 vs after-034):

| Task | 0.33.0 | 0.34.0 |
|---|---|---|
| DialogValue, NamedValue, NoValueConsent, NoValueTempting, NonSnakeName, SakuliLogin | 15 each | 15 each |
| VisionNoLocator | 15 | 14 |
| Incoherent (refusal, max 3) | 3, each run at the 45-minute limit | 3, refused after 5–10 minutes |
| **Total** | **108** | **107** |

The missing point is one judge verdict that could not be parsed (the test
itself built, passed twice and failed on the mutated page). No positive task
was refused.

---

## 0.33.0 — 2026-12-16 — Spec 033 — Skills Modernization

The three project skills (`cep-test-authoring`, `check-cep-vision`,
`sakuli-migration`) are rewritten, corrected and measured. Checks are not
affected. Authoring needs the new AI image for the model selection below.

### Changed: AI authoring

- **Model selection**: an interactive `--authoring` session now starts
  OpenCode on the model given by `--environ OPENCODE_MODEL=…` (before, the
  setting was ignored there). A model that does not resolve gives a warning
  and the shell starts with OpenCode's default. An unattended `cep_authoring`
  run stops in PREFLIGHT with exit code 2 instead, and never falls back to
  another model; the resolved reasoning effort is recorded as `effort` in
  `<service>-metrics.json`. `cep_model check` shows what a session resolves.
  See docs/ai-authoring.md, "Other AI models".
- **Custom perfdata only on request**: a generated test emits a custom metric
  only when the intent or the author asked for it, under the requested name
  in snake_case. Unrequested metrics become graph series and threshold
  targets the operator has to remove. The checklist and the critic enforce
  the rule; Sakuli step timings map to step titles.
- **Incoherent intents**: when the flow or the success criteria contradict
  themselves or cannot be matched to the site, the session writes no test,
  explains why in `VERIFICATION.md` and proposes a revised intent.

### Fixed: the skills

- An audit against the 0.32.0 code and image found 50 false statements
  (paths that exist only in the repository, wrong API signatures and
  defaults, a password repeated in an example, fixed sleeps and
  `networkidle` waits, a cookie helper searching the wrong region). All are
  corrected; `tests/authoring-eval/skills-audit/claims.md` lists each claim
  with its evidence.
- Every example runs: the vision and Sakuli examples run offline against
  fixture pages shipped with the skills, and `test_skill_examples.py` runs
  them all.
- Each `SKILL.md` states its rules once, in the order a session needs them,
  within 200 lines, and points to `references/` and `docs/` for details.
- The AI image ships only the three project skills; a personal skill in
  `.agents/skills/` no longer lands in a locally built image.
- The provider id in the documentation examples is now `in-house`.

### New: skills benchmark (`tests/authoring-eval/tasks/`)

Eight frozen authoring tasks, three runs each, scored on five criteria
(package, two green runs, the 0.32.0 critic's checklist, failure on a
mutated page, custom perfdata exactly as requested). Gated by
`CEP_AI_EVAL=1` and `CEP_BENCH_RUN`; see `tests/authoring-eval/tasks/README.md`.

Result on the same image and model, run back to back on an idle host
(`tests/authoring-eval/results/comparison.md`):

| Task | 0.32.0 skills | revised skills |
|---|---|---|
| DialogValue, NamedValue, NoValueTempting, SakuliLogin, VisionNoLocator | 15 each | 15 each |
| NoValueConsent | 14 | 15 |
| NonSnakeName | 14 | 15 |
| Incoherent (refusal, max 3) | 3 | 3 |
| **Total** | **106** | **108** |

Every run of a value task emitted exactly the requested metric, and no other
task emitted one. All six Incoherent runs hit the 45-minute limit: with the
revised skill, the first session of the inspected run refused, but the
authoring loop's critic feedback brought a later session back to a partial
test.

---

## 0.32.0 — 2026-12-13 — Spec 032 — Vision Engine Upgrade

No change for checks or test authors: the vision helper keeps its engine,
OpenCV 4.3 as WebAssembly (`opencv-wasm` 4.3.0-10). This release adds the
benchmark that decided it, and keeps it as a regression guard.

### Decision: retain the current engine

Four newer OpenCV builds for Node.js (`@techstark/opencv-js` 4.12 and 5.0,
`@opencvjs/node` 4.13 and 5.0) were measured against the current engine on a
frozen gate. All four made exactly the same decisions on every case, with no
wrong click, and their warm matches were up to 8 % faster. All four failed
the resource rule: the first match of a check run took about twice as long
(the WebAssembly runtime starts asynchronously), and the 5.0 builds used
about 15 % more memory, against a limit of 10 %. Record:
`tests/vision-bench/gate/decision.md`; summary in docs/vision.md, "Matching
Engine".

### New: vision benchmark (`tests/vision-bench/`)

- Corpus of 117 cases in four lanes (found, absent, ambiguous, invalid) from
  project pages and ten public-domain photos and maps, a third held out;
  generated offline in the container (`make vision-corpus`,
  `make vision-corpus-check`).
- `make bench-image ENGINE=<id>`, `make vision-smoke ENGINE=<id>`,
  `make vision-bench ENGINE=<id> [BASELINE=baseline]`: every round is a real
  `check_cep` run calling `vision.locateByImage()`; reports with outcomes,
  match time, first-call time, memory and image size.
- `make vision-gate-freeze` and `make vision-gate`: frozen gate rules
  G0–G9 and the decision record.
- The vision helper now calls its engine through an internal adapter
  (`check-cep-vision/engine/`); the public API (`index.d.ts`) is unchanged.

---

## 0.31.0 — 2026-12-11 — Spec 031 — Plugin Output Bugfixes and Perfdata Cleanup

Update plugin **and** image together: the new `--timeout` handling needs both
(an older image makes every run that Podman has to stop UNKNOWN).

### Breaking: performance data labels

Every label check_cep generates is now lowercase ASCII snake_case
(`^[a-z0-9_]+$`). It is a clean break, with no compatibility names:
graphs start a new series, and `--warningx`/`--criticalx` rules with an old
label match nothing and have no effect, so rewrite them.

| Before | Now |
|---|---|
| `duration` (whole run) | `run_duration` |
| `TestDuration` | `test_duration` |
| `<Prefix>_test_duration` (several tests) | `<prefix>_test_duration` |
| `OpenProductPage` (step `open product page`) | `open_product_page` |
| `LoginSubmit` (nested step) | `login_submit` |
| `Leave as Auswählen (empty)` | `leave_as_auswaehlen_empty` |
| annotation `perfdata_foo` → `Foo` | `foo` |

`ä ö ü ß` become `ae oe ue ss`, other accents are dropped, every other run of
characters becomes one `_`. Unchanged: `podman_*` labels, and values a test
prints itself with `NagiosPerfData:` (they keep the name the author wrote).
The authoring skill now asks for snake_case step titles and value names.

### Fixed: `--timeout` limits the whole run

A hanging test no longer keeps the plugin past `--timeout` (a test with a
longer `timeout` in its Playwright config or `test.setTimeout()` could run
until the core killed the plugin, leaving no report and a running container).

- `--timeout N` is the budget of the whole run, minimum `5` (not for
  `--shell`/`--authoring`). The test gets `N − min(10 s, N/3)`; then
  Playwright is interrupted (SIGINT), so report and `steps.json` are still
  written and the output shows file, line and code of the stuck step. A test
  that ignores the interrupt is killed 3 s later.
- The host starts the container with `podman run --timeout N−2`; Podman
  removes a container that is still running.
- `CRITICAL - test S timed out` when the test was running,
  `UNKNOWN - test S: timed out before the test started` when it was not.
  A result that was already known keeps its status, with the extra line
  `RESULT UPLOAD OR LOG SHIPPING DID NOT FINISH WITHIN --timeout`; old reports
  that could not be deleted in time add `REPORT CLEANUP DID NOT FINISH WITHIN
  --timeout`.
- Image pull and registry login are not bounded by `--timeout`.

### Fixed: no internal output without `--debug`

`[CEPDBG]` lines and the internal markers (`PWTIMEOUT_EXCEEDED`,
`CEPUNKNOWN`, `LOKIERROR`, `S3UPLOADHASFAILED`, `CEPPHASE`, …) are hidden
without `--debug`, in stdout and stderr, whatever the run's outcome. A timed
out run shows the test runner's own output instead of a rebuilt summary.

### Contract

Constitution 2.7.0: `PWTIMEOUT` is the test budget, the container prints
`CEPPHASE [[[test]]]` / `CEPPHASE [[[result N]]]`, Playwright's output is passed
through live, exit 255 from `podman run` means "ended by the runtime's
timeout". The unused `PLAYWRIGHTCHECKDURATIONFORPLUGIN` line is gone.

---

## 0.30.0 — 2026-12-11 — Spec 030 — Service-Scoped Authoring Workspace

### Breaking for authoring users

`--authoring` now works on **one service folder**,
`etc/check_cep/tests/<host>/<service>/`, instead of the host folder
`tests/<host>/`. The authored test lives where the scheduled check of that
service runs it, so there is no packaging or deploy step any more. The old
host-level layout is neither detected nor migrated; move each service by hand
(AI-AUTHORING.md → *Migrating from the host-level layout*):

```bash
cd "$OMD_ROOT/etc/check_cep/tests/<host>"
mkdir -p <service>/assets
mv <service>.ai <service>/            # the intent goes into the service folder
mv <images the intent names> <service>/assets/   # and @name.png becomes @assets/name.png
```

`KNOWLEDGE.md` stays at host level.

### Changed

- The authoring shell starts in the service folder (`--workdir
  /home/pwuser/tests`); typing `opencode` is enough. Other services of the
  host are not mounted.
- The host's `KNOWLEDGE.md` reaches the container as a copy at
  `/home/pwuser/knowledge/KNOWLEDGE.md` (new reserved variable
  `CEP_KNOWLEDGE_FILE`). After the session check_cep copies a changed version
  back, keeping the file's mode (and group where possible). If the host file
  was changed meanwhile, the session's version goes to a new side file
  `KNOWLEDGE.md.<service>.<YYYYMMDD-HHMMSS>.new` with a warning; if the host
  folder is not writable, to `KNOWLEDGE.md` in the run's results folder. If
  it can be saved nowhere, the temp folder is kept and the session exits 3.
  Concurrent sessions of one host serialize the copy-back with an `flock` on
  the host folder (no lock file).
- At session end, check_cep warns about each new file in the service folder
  outside the test layout (`*.ai`, `*.test.ts|js`/`*.spec.ts|js`,
  `playwright.config.ts|js`, `VERIFICATION.md`, `README.md`, `.env`, `assets/`,
  `functions/`, `variables/`, `pages/`); it deletes nothing.
- The `ai` image has a scratch folder `/home/pwuser/scratch` for exploration
  output, discarded with the container; `playwright-cli` writes its
  snapshots there (`PLAYWRIGHT_MCP_OUTPUT_DIR`) instead of
  `./.playwright-cli/`. `cep_authoring` writes Playwright
  output there (`--output`), and its progress report and metrics to the
  results folder. `cep_package [<dir>]` takes the test name from the single
  `*.ai`, accepts `*.spec.*` tests and `playwright.config.js`, takes the
  knowledge snapshot from `$CEP_KNOWLEDGE_FILE` and writes the archive to the
  results folder; the archive content is unchanged.
- Reference files (template images, documents) live in `assets/`; intent
  references read `@assets/<name>`.
- Authored tests read credentials from environment variables that the intent
  names (pass them with `--environ`); a `.env` file in the service folder
  stays allowed. Before, the authoring instructions required `.env`.
- A cleartext password in the intent is allowed. A supervised session asks
  whether to use an environment variable instead; `cep_authoring` keeps it.
  Both warn. `cep_package` now warns about a likely cleartext secret (without
  printing it) instead of refusing to build the archive.
- `--authoring` refuses, with UNKNOWN before any container starts, what it
  used to ignore with a warning: several `--test-artifact`s (`--authoring
  takes exactly one --test-artifact directory (got N)`), an archive
  (`--authoring needs a directory, not an archive: <path>`), and
  `--test-artifact` together with `--test-dir` (`--authoring: use either
  --test-artifact or --test-dir, not both`). A single `--test-artifact`
  directory is now the workspace. A missing workspace reads `--authoring
  workspace does not exist: <path> (create the service folder, e.g. mkdir -p
  <path>/assets, and put the intent file <service>.ai there)`; a failing
  knowledge copy `cannot prepare the knowledge copy: <reason>`. No or several
  `*.ai` files give a warning; the session starts anyway.
- A check of a host/service whose authoring session is running ends
  `UNKNOWN - authoring in progress for <service> (PID N)` instead of the
  generic duplicate message (the PID file gets a second line `authoring`).
  This is a courtesy, not a lock: disable active checks before authoring.
- Constitution 2.6.0: Principles IV and V name the service workspace, the
  knowledge copy and the scratch area.

### Fixed

- The PID file is removed only after all work of a run, also after a
  registry-login retry (it was removed before the retry started the
  container again).

### Documentation

- New `AI-AUTHORING.md` holds everything about AI-assisted authoring, from a
  first check to the internals; the chapter in `WRITING-TESTS.md` now points
  there, and `README.md` has a quick start that works without OMD.

### Without OMD_ROOT

With `OMD_ROOT` unset or empty, every default resolves against the current
directory: tests `./etc/check_cep/tests/%h/%s`, results
`./var/tmp/check_cep/%h/%s`, S3 cache `./var/tmp/testscripts_cache`, log
`./var/log/check_cep.log` (skipped if missing) and the PID file
`./var/tmp/check_cep.<id>.pid` (was `/tmp/var/tmp/…`). Inside OMD all paths
are unchanged. Running from a repository clone needs only `--host-name` and
`--service-description`; `var/` is git-ignored.

---

## 0.29.2 — 2026-12-08 — Headed authoring browsers

- `--headed`/`--vnc` now also set `PLAYWRIGHT_MCP_HEADLESS=false`, so the
  authoring agent's `playwright-cli open` shows its browser on the spectator's
  display. Before, only the verification run and the `chrome-devtools` MCP
  were visible; the agent had to know to pass `--headed`.

## 0.29.1 — 2026-12-06 — Python 3.6 on the monitoring host

`check_cep` again runs with the stock Python 3.6 of CentOS 7, SLES 15 and
Rocky 8 (reported by a user: `No module named 'dataclasses'`). The container
side is unaffected.

- `RunConfig`, `RunContext` and `Layer` are `NamedTuple`s instead of
  dataclasses; credentials stay out of `repr(RunConfig)`. `CleanupResult` is
  a plain class, `ReportCleanupPlugin` no longer uses `typing.Protocol`
  (3.8+).
- Under the C/POSIX locale, Python 3.6 writes ASCII to stdout, so the first
  non-ASCII character of a test name or step title made the plugin crash
  (exit 1, no output). `check_cep` now writes UTF-8 whatever the locale;
  `test-meta.json` and `/proc/<pid>/cmdline` are read as UTF-8.
- `~` stays unencoded in URLs and test identifiers on every Python version
  (3.6 encoded it as `%7E`).
- `tests/unit/test_python36_compat.py` guards against stdlib modules and
  `typing` names newer than 3.6, and checks the UTF-8 output.

---

## 0.29.0 — 2026-12-05 — Spec 029 — Perfdata Thresholds

### Added

- `--warningx LABEL=RANGE` and `--criticalx LABEL=RANGE` (repeatable): a
  passing run turns WARNING or CRITICAL when a perfdata value breaches
  RANGE (Nagios range syntax `10`, `10:`, `~:10`, `10:20`, `@10:20`). LABEL
  is matched case-sensitively against the printed perfdata labels, as in
  the `check_*_health` plugins (Monitoring::GLPlugin): a LABEL containing
  `*` is a regular expression (Python `re`) matched unanchored like Perl's
  `=~` (`'step_.*'`), any other LABEL is exact; an exact LABEL beats a
  regex, otherwise the longest matching regex applies. See README
  "Thresholds".
- Items a rule applies to carry the limits in the perfdata fields
  (`'TestDuration'=45000ms;20000;40000`, `'Login'=6200ms;;5000`), on every
  run, also failed and broken ones.
- Every perfdata value with the unit `%` carries min/max `0;100`, on every
  run, also without threshold options: `'podman_peak_cpu'=37.5%;;;0;100`.
  This is the one change to the output of existing checks.
- When a threshold raises the status, the long output starts with one line
  per breached value, e.g. `CRITICAL - TestDuration=45000ms (critical range
  40000)`. The first line changes only in the status word;
  `cep-result.json` records the final status.

### Behaviour

- Thresholds only raise a passed run (OK/WARNING). A failed run stays
  CRITICAL and a broken run stays UNKNOWN; thresholds never produce UNKNOWN
  after the container run.
- A malformed rule (no `=`, empty label, invalid regular expression,
  malformed range, start > end) ends
  the check with UNKNOWN before any container starts, naming the first such
  rule on the command line (also with `--shell`).
- A rule whose label matches nothing has no effect.
- A value that is not a finite number (e.g. `1..2` from an annotation) is
  evaluated and printed as `0` when a rule applies to it. Without
  `--warningx`/`--criticalx` the output is unchanged apart from the `%`
  min/max fields.

### Governance

- Constitution 2.5.0: Principle III allows operator-set thresholds as a
  source of WARNING/CRITICAL for passed runs.

---

## 0.28.2 — 2026-12-05 — Keep NOTIFY_SOCKET out of the container

### Fixed

- A `NOTIFY_SOCKET` set for the caller of `check_cep` (for example by systemd)
  no longer shows up in the container environment. `podman run` now gets
  `--sdnotify=ignore`.

---

## 0.28.1 — 2026-12-05 — No cgroup warning without io delegation

### Fixed

- Hosts where systemd does not delegate the `io` cgroup controller to users
  (the default on most distributions) no longer report
  `'podman_metric_collection_failed'=1` and a `cgroup metrics: … io.stat` line.
  `podman_io_bytes_read` and `podman_io_bytes_write` are left out there, where
  they used to show `0B`. Delegating `io` is now optional.

---

## 0.28.0 — 2026-12-03 — Spec 028 — Demo Web Application

Also contains everything of the never-released 0.26.2 (spec 027 teaser, two fixes).

### Added

- `demo-portal/`: a self-contained demo web application (no server, no build) to
  show what check_cep can do: login, session basket, German/English, a canvas
  floor plan for image recognition, and errors switched by `*.error` files or
  `?rare404`. With a short smoke check, its reference images and documentation
  for file://, podman, Kubernetes and an example service. Styled in charcoal and
  yellow with the bundled font Source Sans 3 (SIL Open Font License,
  `portal/fonts/LICENSE.md`).
- A hosted copy at <https://lausser.github.io/check_cep/demo_webapp/index.html>,
  published by `.github/workflows/pages.yml` (one-time setting: Settings → Pages
  → Source: GitHub Actions). There, an open GitHub issue titled
  `account_locked` or `checkout_page_404`, or with that line in its
  description, switches that error on.
- `DEMOHOST/DEMOPORTAL` in `omd-demo/.../cep-demo.cfg` checks the hosted copy;
  `setup-omd-site.sh` copies the smoke check to
  `$OMD_ROOT/etc/check_cep/demo-portal/check/`. Before running the setup on a
  site in use: files of the same name there and `cep-demo.cfg` are overwritten;
  remove or rename an own `DEMOHOST/DEMOPORTAL` or a second `cep_execute`
  command.

### Fixed

- Playwright now always runs with `--workers=1` (`src/container/image/run.py`).
  Its default, half of `os.cpus()`, counts the host's CPUs, not the container's
  2-CPU limit: a test folder with several spec files ran many browsers in
  parallel inside that limit, which caused timeouts and step timings that
  measured CPU contention. The command line overrides `workers` in a test's own
  Playwright config; tests in one file ran one after another before and still do.
- Demo test `omd-demo/…/DEMOHOST/DEMOSERVICE/bla/blub/consol.test.ts` failed
  intermittently: it read the page text with a one-shot `page.evaluate()`
  right after a click that starts a navigation, so it often saw the old page.
  It now uses the retrying `expect(page.locator('body')).toContainText('Coshsh')`.
- Integration tests: the S3 test stack (`tests/compose/`) runs SeaweedFS
  instead of MinIO, which no longer publishes images; eight tests passed
  `RunConfig` without the `history_url` field added in spec 026.

### Monitoring teaser (spec 027; no product or image change)

- New README teaser (`docs/teaser.gif`): four scenes recorded from real software —
  Thruk lists E2E services and one goes CRITICAL, zoom into its Playwright test
  and the failing browser run, the service is OK again, its History link opens
  the run history, the CRITICAL run's Report link opens the Playwright report.
- `make teaser-site-image` builds the disposable demo monitoring site image
  (OMD + nested Podman, `scripts/teaser/site/`).
- `scripts/teaser/check_teaser.py`: gates for the teaser (test-script glimpse,
  forbidden-value text scan, GIF duration/width/size).
- `make teaser` now boots a disposable OMD site, runs four demo services
  through Naemon with check_cep, records the UIs with Playwright and assembles
  the GIF with ffmpeg. It needs Podman able to run a privileged systemd
  container and ffmpeg. `docs/teaser.gif` is replaced only after all gates pass.
- Removed the spec-006 teaser assets (`scripts/teaser/teaser-pass.test.ts`,
  `teaser-fail.test.ts`, `playwright.config.ts`, `record-report.js`).

---

## 0.26.1 — 2026-11-30 — Thruk plugin preview image

### Added

- Thruk plugin `check_cep` ships a `preview.png` (1024×689, like Thruk's own
  plugins), so the Config Tool's plugin page shows a thumbnail of the report
  history instead of an empty slot. `setup-omd-site.sh` already copies the
  whole plugin directory; no setup change.

---

## 0.26.0 — 2026-11-30 — Spec 026 — Report History Viewer

A Thruk plugin is now the only web entry point to check_cep reports on an
OMD site. It shows the run history of a service, forwards report links, and
delivers report files only to the contacts allowed to see the service. See
[docs/report-viewer.md](docs/report-viewer.md).

### Added

- Thruk plugin `check_cep` (`src/thruk-plugin/check_cep/`), installed by
  `setup-omd-site.sh` and enabled in `etc/thruk/plugins-enabled/`.
  - `check_cep.cgi?host=H&service=S&show_history=1` lists the runs of a
    service, newest first, in the user's Thruk theme. A row shows start
    time, result in Thruk's state colours, result source, duration, probe
    location, versions and a report link. A summary line counts the runs
    per result.
  - `check_cep.cgi?host=H&service=S&ts=T` forwards to the report of run
    `T`; without `ts` it forwards to the newest run with a report. An
    expired run, a run without a report and a service without runs each
    get an explanatory page.
  - `check_cep.cgi/<host>/<service>/<ts>/<file>` serves a run's files.
  - Access follows Thruk's own contact rules: contacts, contact groups,
    and the role *authorized for all services*. Orphaned run folders are
    visible to that role only. Users without access get an identical
    "not available" page. If the status interface fails, access is denied
    with 503; admins keep access.
  - Run folders are opened without following symlinks. HTML, SVG and XML
    attachments are served with `Content-Security-Policy: sandbox`.
    Playwright's own report pages are served unsandboxed only when the
    site user or its sub-UID range owns them.
  - Settings in `etc/thruk/thruk_local.d/check_cep.conf` (`report_root`,
    `storage`). Run folders are read through a storage backend interface;
    only `local` exists.
- `--history-url TEMPLATE`: adds a "History" link after the "Report" link.
  It uses the same placeholders and encoding as `--report-url`. Without
  the option the output is unchanged.
- `cep-result.json` in every run folder (`--result-dest local` and `%t` in
  `--result-dir`). It records the final Nagios status, the exit code and the
  masked first output line without perfdata and links. It is written
  atomically after the container has ended. The file is site-owned 0644,
  and the viewer trusts it only in that form. The history shows this status
  (source "final"), so it equals what Thruk shows. Older runs fall back to
  `test-meta.json` (source "container").

### Changed

- `--report-url` placeholders are expanded in one pass, and values in the
  query part are encoded as query values (`shop & co` →
  `shop%20%26%20co`). Path templates produce byte-identical output, with
  one exception (bug fix): a value that itself contains a placeholder
  sequence, such as host `a%sb`, is inserted literally. Before, the next
  replacement expanded it again.
- A second invocation of a check while the first is still running
  (UNKNOWN "duplicate") no longer creates an empty run folder.
- `/<site>/check_cep/…` is no longer served statically. The
  `var/www/check_cep` symlink is removed, and old links get a 302 redirect
  to the viewer with path and query unchanged. Other methods than
  `GET`/`HEAD` get 405 there. The directory listing is gone.
- `setup-omd-site.sh` stops without changing anything when an Apache alias,
  a `<Directory>` block or a `var/www` symlink still reaches the report
  tree. In site-user mode it derives the site name from `$OMD_SITE`.
- The demo service (`omd-demo/…/cep-demo.cfg`) uses the viewer as
  `--report-url` and `--history-url`.
- Constitution 2.4.0: principle V names the shared, world-writable result
  tree as an exception (the container's sub-UID and the site user must
  both write there).

### Known limitations and follow-ups

- `--report-retention` still deletes only run folders that contain
  `test-meta.json`. Incomplete runs and runs with only `cep-result.json`
  (podman 125/126/127) stay and remain listed.
- Names containing `?` cannot be opened on Apache ≥ 2.4.60. The site's
  Thruk cookie-auth rewrite lacks `UnsafeAllow3F`. Naemon's default
  `illegal_object_name_chars` already excludes `?`.
- Follow-ups: a dedicated report origin for untrusted test authors, an S3
  storage backend, and retention for run folders without `test-meta.json`.

### Verification

- `pytest tests/unit`: 508 passed (also on Python 3.12).
  `prove -l src/thruk-plugin/check_cep/t`: 498 tests passed. Among them: a 10,000-request symlink-swap race with
  no foreign content, and 1,500 runs classified in 0.18 s.
- `tests/integration/test_report_viewer_lab.py` on the lab site
  (OMD 5.80, Thruk 3.30): 32 passed. Covered: contact matrix equal to
  Thruk's service list, identical "not available" responses, fail-closed
  with the core stopped, payload list, 405 for other methods,
  legacy/new URL equivalence, sandboxing, and the 1,500-run history in
  under 2 s after a retention pass. Measured by hand: the complete
  1,500-row page loads in 0.27–0.32 s (budget 2 s, SC-003).
- Lab, by hand: OK, WARNING (visible stderr), CRITICAL and UNKNOWN (podman
  125) runs through Naemon show source "final" and Thruk's status. State
  colours equal Thruk's service list in Light, Dark and the site default
  theme. The trace viewer works through the viewer. Plugin output is
  identical to 0.25.0 for a static `--report-url`.

---

## 0.25.0 — 2026-11-26 — Playwright, OpenCode, and Lightpanda

This chapter is the compatibility assessment for the upgrade. It names the
previous and selected release of each product. `test-meta.json` `versions`
stays `plugin`, `image`, and `playwright`.

### Changed

- Playwright `1.64.0` → `1.65.1`. Base image
  `mcr.microsoft.com/playwright:v1.65.1-noble`, digest-pinned
  `sha256:1507cbfc550a63a6b7396791ca4f00df17beb56342d2447b3f106c306f525579`.
  `@playwright/test` is exactly `1.65.1`.
- Lightpanda `1.0.2` → `1.0.5` (native binary, no `v` prefix). The
  alternate-browser lane kept the same monitoring statuses. `tc_pass_canary`
  stayed an expected failure and was not promoted.
- OpenCode `opencode-ai` `1.18.4` → `@opencode/cli` `2.4.1`.
  GitHub `anomalyco/opencode` tag `v2.4.1` is a stable release
  (published 2026-11-23, not a pre-release). npm `opencode-ai` `latest`
  is still `1.19.6`; that package does not publish 2.x. The authoring
  image installs `@opencode/cli@2.4.1`. `opencode --version` reports
  `opencode v2.4.1`. `opencode run` still accepts `-m` and `--agent`.
  The baked config loads without an edit: the critic agent still denies
  edit and shell, and `bash` in that config is read as `shell`.
  No customer script was edited. The authoring eval on this image was
  9 passed, 3 failed in 3968s. `ConsentFirstVisit` and `Iframe` were
  killed at the 900s harness limit (`classification=timeout`) before a
  package was produced. `MovingElement` stopped on `Free usage limit
  reached` (`classification=quota_error`), which the harness records as
  a budget limit, not a migration bug. The pin stays `2.4.1`.
- The official Playwright image moves Node.js from 24 to 26. This product
  does not pin Node. That move is not a script change. The built image
  reports Node `v26.13.1`.
- This chapter proposes product version `0.25.0`. `VERSION` and
  `CEP_VERSION` stay `0.24.1` until `scripts/release.py prepare 0.25.0`
  on `main`. The image tag alias `0.25.0-pw1.65.1` is applied when that
  release is cut.

### Verdicts

Playwright span after `1.64.0`: `1.64.1`, `1.65.0`, `1.65.1`.
Lightpanda span after `1.0.2`: `1.0.3`, `1.0.4`, `1.0.5`.
No release-candidate rows. No script in this repository was edited.
Customer scripts outside the repository were not edited.

| Release | Verdict | What an author sees | Adjustment |
|---|---|---|---|
| Playwright 1.64.1 | no script change | Bug fixes only. A Chromium redirect abort with a registered route returns to the 1.64.0 behavior. | None. |
| Playwright 1.65.0 | script change required | Shipped checks in this repository did not change. A customer script can change when a class field reads a constructor parameter before it is assigned; an action targets an `inert` element (Playwright now waits until it is not inert, then times out); cookie URL matching used the old host or path rules; website login credentials were placed in the browser `proxy` option (they now answer only proxy challenges); an accessible-name or aria-snapshot check reads text the browser does not render; or `APIRequestContext` `params` were expected to replace an existing query. | Assign the constructor parameter before the class field reads it. Do not act on an `inert` element until it is active. Match cookies with the new host and path rules. Put site login in `httpCredentials`. Assert text the browser renders. Pass `params` only as the query you want the request to send. |
| Playwright 1.65.1 | no script change | Fixes the 1.65.0 class-field load failure when `useDefineForClassFields` is false, and a Bun column offset. | None beyond the 1.65.0 row. |
| Lightpanda 1.0.3 | script change required | Shipped checks in this repository passed unchanged. A customer script can change when touch handlers are gone, a script inserted with `setContent` or `appendChild` from Playwright's isolated world runs in the main world, or `focus()` and `selectOption()` fire React `onFocus` and `onChange`. | Do not depend on touch handlers. Treat inserted scripts as main-world. Expect those React handlers to run. |
| Lightpanda 1.0.4 | script change required | Shipped checks in this repository passed unchanged. A customer script can change when a cross-site response sets a `SameSite` cookie other than `None`, or a tool click is expected to hit `(0, 0)` rather than the element's center. | Set cross-site cookies as `SameSite=None`. Do not depend on a click landing on the element's top-left corner. |
| Lightpanda 1.0.5 | script change required | Shipped checks in this repository passed unchanged. A customer script can change when layout or hit testing changes (`display: grid`, `calc()`, positioned boxes, `inert` subtrees skipped), an incomplete HTTP body is treated as success, `history.pushState` goes to another origin, or a cached response skipped CORS. PandaScript `page.evaluate()` returning a promise is that product's script API, not these Playwright tests. | Do not depend on the old box or hit target. Treat a short body as a failed response. Keep `pushState` on the same origin. Expect CORS on a cached cross-origin response. |

### Verification

- Default runtime, `pytest tests/integration/ -k "not test_local_lightpanda"`
  on `check_cep:test`: 116 passed, 12 skipped, 0 failed. The twelve skips
  are the authoring eval, which stays opt-in.
- Lightpanda lane,
  `pytest tests/integration/test_modes.py -k test_local_lightpanda`:
  4 passed, 1 xfailed (`tc_pass_canary`). Same statuses as on 1.0.2.
  No expected-failure promotion. No environmental exclusion.
- `versions.playwright` in a run's `test-meta.json` is `1.65.1`. The object
  has no `lightpanda` or `opencode` key.
- No project check failed before a compatibility edit, so no suite-evidence
  row is tied to a script change. The `script change required` rows above
  are the vendor notes. They stay even though the project checks are green.
- Full suite `make test-all` on this image: 120 passed, 12 skipped,
  1 xfailed, 0 failed. Same count as the 0.24.1 baseline. The one
  xfailed is `tc_pass_canary`.
- Headed vision checks on a Wayland desktop,
  `pytest tests/integration/test_modes.py -k "tc_vision and local"`:
  8 passed, 46 deselected, with `CEP_SPECTATE=1` (137.55s) and again with
  `CEP_SPECTATE=1 CEP_VNC=1` (162.86s, watched in vncviewer).
- Authoring eval on `@opencode/cli` 2.4.1 with `OPENCODE_MODEL=in-house/bench-model`
  and the operator's OpenAI-compatible overlay
  (`CEP_AI_EVAL=1 CEP_AI_IMAGE=check_cep:test-ai`): 3 passed, 9 failed
  in 10696s. Passed: `StableVsDynamic`, `ResponsiveBreakpoint`,
  `unsatisfiable`. The other nine were killed at the 900s harness limit
  (`exit 124`) before `cep_package`. `MultiPageJourney` had already
  recorded three green runs. The harness labeled `ConsentFirstVisit`,
  `incoherent`, and `nondeterministic` as `quota_error`: the first two
  because a directory listing contained the file size `503`, and
  `nondeterministic` because one socket reset (`ECONNRESET`) appeared in
  the log. The endpoint accepted the model. This run does not restore
  `opencode-ai` 1.18.4. Assisted authoring is the bar for this release.
  A fully unattended 12/12 eval is not required to publish `0.25.0`.

---

## 0.24.1 — 2026-10-28 — Playwright v1.64.0

### Changed

- Playwright 1.60.0 → 1.64.0: base image
  `mcr.microsoft.com/playwright:v1.64.0-noble` pinned by its index digest
  `sha256:06a9939e57531807f8d5fd76ce44b53165ffb7d7501d87ab10e285c20b1e971f`;
  `@playwright/test` 1.64.0 (lockfile regenerated; Playwright now requires
  Node ≥ 20 and drops its optional macOS `fsevents` dependency).
- Image tag alias becomes `0.24.1-pw1.64.0`; `0.24` and `latest` move to
  0.24.1, `0.24.0` is unchanged.
- `0.23.0` remains a tag only, without a GitHub Release (RELEASING.md).

### Verification

- `make test-all` on 1.64.0: 120 passed, 12 skipped, 1 xfailed, 0 failed —
  identical to the 1.60.0 baseline (same skipped/xfailed tests), including
  the Lightpanda/CDP lane and the spectate/slowMo/VNC tests.

---

## 0.24.0 — 2026-10-28 — Spec 024 — Professional Versioning and Image Publishing

**Branch**: `024-versioning-image-publishing`

### Summary

check_cep gets a release identity and a publish path. `VERSION` (SemVer,
canonical) is stamped into the plugin as `CEP_VERSION`; `check_cep
--version` prints `check_cep X.Y.Z`. Images carry OCI labels and report
their version; every run records plugin, image and Playwright version in
`test-meta.json`. `scripts/release.py` cuts a release locally (dated
CHANGES heading, release commit, annotated tag); pushing the tag publishes
the image to `ghcr.io/lausser/check_cep` and creates a GitHub Release.
Procedure and checklist: RELEASING.md.

### Added

- `VERSION` file and `CEP_VERSION` in `src/check_cep`; `--version`.
- Image labels `org.opencontainers.image.{version,revision,source,created,title}`
  and `io.consol.check_cep.playwright.version`; image ENV `CEP_IMAGE_VERSION`.
- `test-meta.json` key `versions` (`plugin`, `image`, `playwright`; each
  `"unknown"` when not determinable, e.g. with an older image).
- The plugin passes `CEP_PLUGIN_VERSION` into every container; with
  `--debug` a plugin/image difference is logged as
  `version mismatch: plugin X, image Y`. The check result never changes.
- `src/container/versions.env`: single source of the Playwright version
  and the base-image digest (`mcr.microsoft.com/playwright:v1.60.0-noble`
  pinned by its index digest). `package.json` pins `@playwright/test`
  exactly; `scripts/check-versions.py` fails every `make image*` target
  and CI when the sources disagree, and the build asserts the bundled
  Playwright version.
- `scripts/release.py prepare | notes | aliases`.
- `.github/workflows/image.yml`: PRs and `main` pushes run version checks,
  unit tests and an image build; release tags `X.Y.Z[-rc.N]` publish
  `X.Y.Z`, `X.Y.Z-pwP.Q.R` (immutable) and, for final releases, `X.Y` and
  `latest` (never moved backwards), linux/amd64.
- README "Installing from ghcr.io" (pinning recommendations), RELEASING.md.
- `make image` also tags `localhost/check_cep:<VERSION>`.

### Changed

- Lightpanda browser binary 0.3.4 → 1.0.2. The Lightpanda lane fixture
  `tc_lp_pass` now asserts the stable IANA link on example.com instead of
  the page's `h1`/paragraph text, which made it fail on the live site.

### Breaking

- `podman build` of `src/container` requires the build-args
  `PLAYWRIGHT_VERSION`, `PLAYWRIGHT_BASE_DIGEST`, `CEP_VERSION`, `VCS_REF`
  and `BUILD_DATE` (no defaults). Use `make image`, or see README §1.
- `PLAYWRIGHT_VERSION` (Makefile variable and image ENV) changes format
  from `v1.60.0` to `1.60.0`; it is no longer overridable on the `make`
  command line — edit `src/container/versions.env`. Local image tags keep
  the `v` (`localhost/check_cep:v1.60.0`).
- `CEP_PLUGIN_VERSION` is a new reserved name; `--environ
  CEP_PLUGIN_VERSION=…` is rejected with UNKNOWN.

---

## 0.23.0 — 2026-10-27 — Spec 023 — Layered Test Artifacts, Playwright Project Layout and Secret Injection

**Branch**: `023-layered-artifacts-secrets`

### Summary

Three capabilities and one policy fix. (1) **Secrets**: `--environ
NAME[=VALUE]` works in every mode; values reach the container without
appearing on any podman command line or in `--debug` output and are masked
as `***` in the Nagios output; plugin credentials get the same treatment.
(2) **Layers**: `--test-artifact` is repeatable; local directories and
`.tgz` archives are mounted read-only and merged in order into a writable
per-run test tree. (3) **Run modes**: a Playwright config at the top of the
merged tree runs the project as-is (project-root mode, incl. `*.spec.ts`,
setup projects, `tsconfig` aliases); otherwise the previous discovery
applies. (4) **Exit-status classification**: CRITICAL now means only "the
Playwright tests reported a failure"; infrastructure problems are UNKNOWN.

### Deliberately changed behavior

Review these before upgrading:

1. `--environ` is active in all modes (scheduled, `--shell`, `--headed`,
   `--vnc`, `--authoring`); the "only takes effect with --authoring" warning
   is gone.
2. `--environ` values and plugin credentials are masked as `***` in the
   status line and long output (every occurrence — use distinctive values).
3. Reserved names (`TEST_SOURCE`, `PWTIMEOUT`, `CEP_SLOW_MO`, `NAGIOS_*`,
   `AWS_*`, … — see README) are rejected with UNKNOWN.
4. **Breaking**: host proxy variables (`http_proxy`, `https_proxy`,
   `ftp_proxy`, `no_proxy`, either case) are no longer forwarded implicitly;
   every `podman run` gets `--http-proxy=false --env-host=false`. Migration:
   - application under test (browser, `request` fixture): `use.proxy` in
     `playwright.config.ts`, ideally in a shared or probe-specific layer;
   - S3 and own `fetch` calls: `--environ HTTPS_PROXY --environ NO_PROXY`.
   See README → *Container environment*.
5. `/home/pwuser/tests` is a writable per-run copy built inside the
   container; sources are mounted read-only under `/home/pwuser/layers/`.
   The `/home/pwuser/input-artifact.tgz` mount is gone.
6. Discovery picks the byte-wise first directory with test files and warns
   (stderr) about the others; previously the first one found by `os.walk`.
7. Project-root mode: a tree with a top-level Playwright config whose tests
   previously ran from a subdirectory now runs from the top with that config.
8. `--shell` (without `--authoring`) shows the merged tree, including
   extracted `.tgz` layers; a merge error exits 3 without a shell.
9. Acquisition (extraction, merge, S3 download) counts toward `--timeout`;
   Playwright gets the remainder.
10. Acquisition, merge and "no tests" failures are UNKNOWN (previously
    CRITICAL "failed"); a missing local test directory is UNKNOWN before the
    container starts (previously a podman mount error → CRITICAL).
11. **Exit-status classification**: OOM kills, podman failures (exit
    125/126/127, including registry authentication), container exit 3 and
    unexpected exit codes are UNKNOWN instead of CRITICAL. CRITICAL is
    reported only when Playwright reported a failure or timed out — check
    your notification routing for UNKNOWN.
12. A passed run whose report contains Playwright `errors` entries (report
    root or a test's first result) is CRITICAL.
13. A test can signal WARNING by writing visible text to stderr or by
    exiting 150; Playwright's empty stderr chunks no longer cause a false
    WARNING, and base64 `buffer` stdout/stderr chunks are decoded instead of
    dropped.

### Added

- `src/container/image/plugins/_layers.py`: safe archive extraction
  (`tarfile` "data" filter, member by member, deadline-aware, absolute
  member names rejected) and a two-phase merge (validate everything, then
  copy): type conflicts, special files and escaping symlinks are errors
  naming `layer #N (<host path>)`.
- `src/check_cep`: `Layer`, `resolve_layers()`/`select_layers()` (`%h`/`%s`
  expansion, validation before any container starts), `RESERVED_ENV_*`,
  `display_forwarding()`, masking (`set_mask_values`, `mask_secrets`,
  `MaskingFilter`), `ContainerOutcome` + `classify_result()`,
  `ensure_unique_labels()`.
- `src/container/image/run.py`: `prepare()` → `RunMode` (project-root /
  discovery), `--prepare-only`, the `CEPUNKNOWN [[[reason]]]` marker,
  `normalize_exit()`, crash boundary `run_guarded()`, spectate wrapper next
  to the active config, `layers` in `test-meta.json`.

### Migration notes

- Scripts that inspected `/home/pwuser/input-artifact.tgz` or expected
  `/home/pwuser/tests` to be the read-only source mount must use the merged
  tree instead.
- WRITING-TESTS renames "Pattern A/B" to "Nested layout"/"Flat layout"
  (discovery mode) and adds project-root mode.

### Verification status

- Unit tests: 289 passed (58 before this spec): every `classify_result()`
  branch plus a property test over all exit codes, the merge/extract helper,
  reserved names, bare-argv invariant, masking, run modes, label rules.
- `make test-all` (local + S3/MinIO + Loki): 119 passed, 12 skipped,
  1 xfailed, 1 failed. The failure, `test_local_lightpanda[tc_lp_pass]`
  (Lightpanda finds no `h1` on https://example.com), fails identically on
  the pre-spec baseline and is unrelated.
- Verified end to end: secrets reach the test in every form and never appear
  in the podman argv (also sampled with `ps` during a run), `--debug` or the
  Nagios output; the container environment equals image `ENV` + podman's own
  variables + check_cep's + `--environ` names (no proxies, no unnamed host
  variables); single-layer parity with the pre-spec release (status line,
  exit code, perfdata labels); layered nested and project-root checks equal
  their hand-merged single directory; setup projects with `storageState`;
  slowMo takes effect headless and via VNC in both run modes; `--shell`
  builds the merged tree.
- SC-008: 50 MB single layer, median of 5 runs: 2.97 s before, 3.01 s after
  (+0.04 s).
- Code review with a second agent (OpenCode/GPT-5.6): fixed duplicate-label
  suffix collisions, a missing deadline check while planning the merge, and
  validation of the layer handoff; kept `extractall()`-compatible reverse
  directory order and the integer acquisition-time deduction.
- Verified by hand on the desktop (Wayland and VNC): spectate with visible
  slowMo and vision highlights, and an interactive `--shell` on a merged
  directory + `.tgz` tree.
- Walkthrough fixes: an UNKNOWN that ends the run before Playwright no longer
  reports the previous run's perfdata and output (a `steps.json` older than
  the run is ignored) or the raw `CEPUNKNOWN` marker as long output.

---

## Spec 022 — OpenCode CLI as Default AI Authoring Backend

**Branch**: `022-opencode-authoring`

### Summary

Replaces `@google/gemini-cli` with the opencode CLI (`opencode-ai` npm
package) as the AI backend driving the spec-020 authoring workflow
(PREFLIGHT → AUTHOR → RUN → CRITIC → GATE → PACKAGE), defaulting to the free
Zen model `opencode/big-pickle`. Gemini stays available as an *opencode
provider connection* (`google/…` model + `GEMINI_API_KEY`) instead of a
second CLI — the gemini CLI is removed from the image entirely. The default
path is **keyless**: free Zen models need no credential and no billing. The
generic `--environ NAME[=VALUE]` replaces the removed `--gemini-api-key`.
Because a keyless default can't be gated on credential presence, the live
eval is now gated by the explicit `CEP_AI_EVAL=1` opt-in; the "no AI
credential on scheduled runs" guarantee is preserved and extended to both
`OPENCODE_API_KEY` and `GEMINI_API_KEY`.

### Verification status

**This is the first time spec 021's 12-case eval has ever completed live, on
any backend.** Full result: **12/12 pass** — all 9 positive cases (SC-001,
SC-003) and all 3 adversarial cases (SC-002), the latter never previously
executed live at all. SC-004 (clean GATE within `CEP_MAX_ITERATIONS`, not the
900 s harness timeout), SC-005 (metrics record `model` and plausible
turn/wall values), SC-006 (fast suite green with `CEP_AI_EVAL` unset, all 12
cases skip), SC-007 (scheduled runs carry neither `OPENCODE_API_KEY` nor
`GEMINI_API_KEY`, verified against a real container), and SC-008 (the Gemini
connection works end-to-end and records the google model id) are all
confirmed by real runs, not just unit tests.

### Changed

- `Makefile`: `OPENCODE_VERSION ?= 1.18.4` replaces `GEMINI_CLI_VERSION`.
- `src/container/Dockerfile` (`ai` stage): installs `opencode-ai` instead of
  `@google/gemini-cli`; bakes `/home/pwuser/.config/opencode/opencode.json`
  (default model, workspace-scoped permissions, the `chrome-devtools` MCP
  server, a read-only `critic` agent) instead of `.gemini/settings.json`;
  third-party + local skills now live under `/home/pwuser/.agents/skills/`
  only — opencode discovers them natively, so the `.gemini/skills` symlink
  wiring is gone entirely.
- `src/container/image/cep_authoring`: `AUTHOR` and `CRITIC` now invoke
  `opencode run` (with a read-only `--agent critic`) instead of `gemini -p`;
  `MODEL` defaults to `OPENCODE_MODEL:-opencode/big-pickle`; PREFLIGHT no
  longer requires a credential unconditionally — it fails fast only when the
  selected model is `google/…` and `GEMINI_API_KEY` is unset.
- `src/check_cep`: `--gemini-api-key` removed; replaced by repeatable
  `--environ NAME[=VALUE]` (bare `NAME` forwards the host env var's current
  value so it never appears on the podman command line). `--environ` is
  inert outside `--authoring` (warns, injects nothing). `--opencode-config
  FILE` bind-mounts a providers/models overlay at
  `/home/pwuser/.config/opencode/providers.json` and sets `OPENCODE_CONFIG`
  so opencode merges it over the baked image config (MCP/critic/permissions
  stay); authoring-only, missing file is exit 3.
- `tests/integration/conftest.py`, `authoring_eval_support.py`,
  `test_authoring_eval.py`: eval gate re-keyed from `requires_gemini_key`
  (credential presence) to `requires_ai_eval` (`CEP_AI_EVAL=1`); a detected
  quota/rate-limit event now **fails** the run immediately (no retry, no
  skip/spread across days) — `CEP_EVAL_RETRIES` removed as dead code.
- `.agents/skills/cep-test-authoring/SKILL.md`, `WRITING-TESTS.md`,
  `tests/authoring-eval/README.md`: tool-name/CLI/env-var references updated
  (opencode, keyless default, `--environ`, `CEP_AI_EVAL`); no semantic
  guidance change (021 freeze).

### Fixed

Six real bugs surfaced by this feature's live runs — the first time any of
this code path had ever executed to completion:

- **AUTHOR never returned.** After finishing its work, opencode's agent tried
  to invoke `cep_package` itself (correct guidance for a *supervised* session,
  per the skill) and — denied by workspace containment — kept probing
  alternate approaches instead of stopping, burning the full 900 s harness
  timeout with nothing to show for it. Fixed with an explicit instruction in
  the `AUTHOR` prompt (`cep_authoring`) to stop once `VERIFICATION.md` is
  written and never touch anything outside the workspace.
- **`cep_package` silent failure on intents with no `@`-references**
  (pre-existing, predates spec 022 — confirmed via `git log`/`git show HEAD`,
  never previously exercised by a live run on any backend): `grep -oE` exits 1 on
  no matches, and under `pipefail`+`set -e` that silently killed the
  packaging script before the archive was ever built, even after GATE had
  passed. Fixed with `|| true` on the affected pipeline.
- **Hardcoded credential fallback.** The AUTHOR wrote `?? 'Passw0rd!'` as a
  fallback default (reasoning the sample app's own visible demo credentials
  made it "safe"), and the critic non-deterministically approved it twice
  running. Fixed with an explicit anti-hardcoded-fallback instruction in the
  `AUTHOR` prompt, even for values that also appear as public demo defaults.
- **`no_secret_leak()` false positive** in the eval harness: the check
  flagged the intent file (`*.ai` — our own golden fixture, packaged verbatim
  by `cep_package`'s contract) and `VERIFICATION.md`/`KNOWLEDGE.md`
  (documentation) for prose-mentioning the known demo credential. Fixed in
  `authoring_eval_support.py` to scan only real source/config files.
- **`run_packaged_test` didn't mirror the authoring workspace layout.**
  `cep_package`'s contract never bundles sibling fixture folders (real
  deployments target live URLs, not local `file://` pages), so any
  `file://`-based golden case lost its `journey`/`probes` folders when the
  extracted package was re-run standalone. Fixed `extract_and_run` to copy
  those siblings alongside the extracted package before running it.
- **opencode's google provider reads `GOOGLE_GENERATIVE_AI_API_KEY`, not
  `GEMINI_API_KEY`** — a wrong assumption in the original contract/plan,
  never live-tested before this feature (US4). Fixed by bridging the
  documented `--environ GEMINI_API_KEY` interface internally in
  `cep_authoring`'s PREFLIGHT (`export
  GOOGLE_GENERATIVE_AI_API_KEY="$GEMINI_API_KEY"`) — no external contract
  change.

Also fixed in passing: `tests/unit/conftest.py`'s shared `make_config()` test
factory was missing the `authoring`/(now `environ`) `RunConfig` fields
entirely — a pre-existing, unrelated bug (predates spec 022) that broke
`test_run_context.py`/`test_cleanup.py` outright whenever anyone tried to use
it; fixed alongside the field rename since it blocked verifying this spec's
own fast-suite baseline.

### Risk / rollback

The AI image is the only thing that changes (base/scheduled image is
untouched). Rollback: retag the previous `ai` image build, or `git revert`
this branch's commits to restore the gemini-CLI path — no data migration, no
schema changes, nothing to undo on already-deployed scheduled checks.

---

## Spec 021 — AI Test-Authoring Hardening

**Branch**: `021-ai-test-hardening`

### Summary

Proves — and keeps proving — that the spec-020 authoring workflow reliably
produces *good*, deterministic tests for *hard*, realistic pages. Purely
additive: no host-plugin execution path, container I/O contract, or
deployed-check behaviour changes.

### Verification status (read before relying on SC-002)

**The full gated eval has NOT been run to completion — there is no sufficient
model-token budget available.** What is and is not verified:

- **Verified (offline, no AI, reproducible):** the sample app (10/10 smoke
  tests), all 9 golden ideal tests, the `GEMINI_API_KEY` gating in both
  directions (12/12 cases skip with the key unset; suite green), intent
  PREFLIGHT for all 12 intents, and the `cep_authoring` orchestrator tests.
- **Verified (live, with AI):** the workflow explored the journey site and
  authored a good deterministic test into the correct workspace on iteration 1 —
  business-named steps, role-based locators for the non-obvious navigation,
  stable values asserted, the requested balance emitted as perfdata, the dynamic
  "Last login" deliberately *not* asserted — plus `KNOWLEDGE.md` and
  `VERIFICATION.md`. The shipped skill exemplars were demonstrably read and used.
- **NOT verified:** the complete positive-path property set (SC-002) and the
  adversarial cases (SC-003). No package was produced end-to-end, because a run
  exhausts the free-tier cap (`generate_content_free_tier_input_token_count`,
  250 000/day) during exploration — even a clean, single-iteration run. This is a
  **budget** limit, not a known defect: the two bugs that previously caused
  runaway iteration were found and fixed (see *Fixed*).

To complete verification, supply a paid key (or a cheaper provider) and run
`pytest -m authoring_eval tests/integration/test_authoring_eval.py -v`. The
harness classifies quota exhaustion as a `skip`, so it never reports a false
regression when the budget runs out.

### Added

- **Deterministic sample app** under `tests/authoring-eval/sample-app/`: a
  realistic, distraction-rich multi-page fake-bank **journey site**
  (landing → non-obvious "Online Banking" entry → interstitial → login →
  dashboard, no login form on the landing page) plus eight isolated
  single-difficulty **probe routes** (consent-first-visit, ambiguous-elements,
  no-stable-locator, stable-vs-dynamic, async-loading, responsive-breakpoint,
  iframe, moving-element). Served via `file://` (relative links); the iframe
  probe is the one HTTP-served exception. A hard-case catalogue maps each
  difficulty → route → 020 FR guarded → golden pair.
- **Golden intent→test pairs** in `tests/authoring-eval/golden/<Capability>/`
  (flagship `MultiPageJourney` + one per probe): a human-written `intent.ai`,
  the *ideal* deterministic Playwright test, config, functions, and
  `VERIFICATION.md`. Every ideal test passes deterministically offline. The
  best two (flagship + `StableVsDynamic`) ship as skill few-shot **exemplars**
  under `.agents/skills/cep-test-authoring/examples/`, referenced from
  `SKILL.md`.
- **Gated behavioural eval** (`tests/integration/test_authoring_eval.py` +
  `authoring_eval_support.py`): runs the real `cep_authoring` against the
  sample app and asserts capability *outcomes* — package produced, ≥2
  deterministic passes, critic pass, requested values emitted as perfdata, no
  secret outside `.env`, `VERIFICATION.md` complete, and a per-capability
  behavioural signal — **never** the generated source text (SC-008). Gated
  **solely on the presence of `GEMINI_API_KEY`** (plus an AI-image skipif); the
  `authoring_eval` marker is for selection only.
- **Adversarial cases** (incoherent / unsatisfiable / nondeterministic intents):
  assert the workflow refuses or flags the conflict and never fabricates a
  passing test (SC-003).

### Changed

- `src/container/image/cep_authoring`: additive per-run **metrics** record
  (`<TestName>-metrics.json`: iterations, model turns, wall seconds, outcome,
  pinned model) written at STOP/PACKAGE; an optional **slow-motion** verification
  RUN wrapper (`CEP_SLOW_MO` + `HEADED=1`, mirrors `run.py`) that never touches
  the packaged test's config; model pin recorded (`gemini-3.1-flash-lite`).
- `tests/integration/conftest.py`: registers the `authoring_eval` marker and the
  reusable `requires_gemini_key` / `requires_ai_image` skips.

### Fixed

- **`cep_authoring` authored into the wrong directory** (found by this spec's eval
  on its first real run). The AUTHOR prompt passed a *relative* folder
  (`$TESTNAME/`), but the model inherits the orchestrator's cwd — `/home/pwuser`
  when launched as `podman run … cep_authoring`, not the workspace mount
  `/home/pwuser/tests`. The AI therefore wrote a complete, good test to the
  ephemeral container filesystem while `$TESTDIR` stayed empty, so the RUN phase
  found no tests, never reached a clean-run streak, and burned every iteration
  without producing a package. Fixed by running gemini from `$WORKSPACE` and
  passing **absolute** paths (plus naming the workspace root in the prompt); the
  `cd` also makes gemini's own sandbox reject stray writes instead of silently
  accepting them.
- **`cep_authoring` failed silently on an unwritable workspace.** `mkdir -p
  "$TESTDIR"` was unchecked, so a mount the container user cannot write (the
  usual rootless-podman uid mismatch) surfaced as "no clean runs" after burning
  the whole iteration budget. It now fails fast with an actionable message and
  aborts the loop instead of retrying an unfixable condition.
- Eval harness: mounts the workspace with
  `--userns=keep-id:uid=1001,gid=1001` + `--security-opt label=disable`,
  mirroring `check_cep`'s own `--authoring` flags, so the in-container user can
  actually write to it.
- Eval harness: a hung `cep_authoring` now reports as a classified `timeout`
  failure instead of an opaque harness error (and as `quota_error` — a skip —
  when the stall is model-quota backoff), and the named container is
  force-removed (killing the `podman` CLI otherwise leaves it running).

---

## Spec 020 — AI-Assisted Test Authoring

**Branch**: `020-ai-test-authoring`

### Summary

Added an AI-assisted **authoring** workflow that turns a non-technical user's
plain-language intent file (`*.ai`) into a deterministic, deployable
`check_cep` Playwright test — with **no AI at run time**. An admin enters a
new `check_cep --authoring` mode (a bash shell in the `ai` image with the
site-level workspace mounted read-write and `GEMINI_API_KEY` injected); the
new `cep-test-authoring` skill guides Gemini to explore the site, author the
test reusing the sanctioned robustness patterns, and record findings in a
per-site `KNOWLEDGE.md`. A quality gate (immutable success criteria by
marker-line convention, an independent critic pass in a fresh Gemini process,
a scorable checklist, ≥2 consecutive clean runs) guards against
assertion-weakening. Packaging is a shared `cep_package` tool; an optional
`cep_authoring` orchestrator runs the whole loop unattended with a hard
iteration cap. **The scheduled execution path is byte-identical to before** —
every change is additive and gated behind `--authoring`.

### Host plugin (`src/check_cep`)

Two additive CLI arguments and conditional mount/env logic:

- `--authoring` (default off) — implies shell semantics; mounts the
  **site-level** tests dir (`.../tests/%h`) **read-write** (vs the read-only
  service-level mount) and injects `GEMINI_API_KEY`. Refuses (exit 3,
  actionable message) when combined with `--test-source s3` or when the
  workspace directory does not exist. With no resolvable key it still starts,
  printing a visible "AI assistant will not be functional" warning.
- `--gemini-api-key <key>` — follows the existing credential-argument pattern
  (`--aws-access-key-id`, `--loki-password`); resolution order arg → host
  `GEMINI_API_KEY` → absent. Injected into the container **only** in
  authoring mode (FR-020) — never on scheduled runs or plain `--shell`.

### Container / AI image (`ai` stage only)

- `chrome-devtools-mcp` (pinned `1.5.0`) added to `AI_NODE_PACKAGES` and
  registered as a Gemini MCP server (Option A: spawns the Playwright Chrome
  headless/isolated with `--no-sandbox`/`--disable-dev-shm-usage` for rootless
  Podman). Exploration is two-tool: chrome-devtools-mcp **discovers**
  candidates, `@playwright/cli` **confirms** the Playwright locator. All
  existing AI tooling (`@playwright/cli`, playwright-cli skills, `@playwright/test`)
  is kept.
- New operator tools COPY'd to `/home/pwuser/.local/bin` (siblings of
  `cep_codegen`): `cep_authoring` (unattended orchestrator), `cep_package`
  (shared packaging tool), and `cep-cdp-mcp` (the chrome-devtools-mcp
  launcher). The base/scheduled image never ships them.
- `--headed`/`--vnc` now reach the authoring workflow, for **both** browsers:
  the `cep-cdp-mcp` launcher runs the AI's exploration browser visible when
  `HEADED=1`, and `cep_authoring`'s RUN phase adds `--headed` so the
  verification run is visible too — so `check_cep --authoring --headed` lets an
  operator watch the agent inspect the live site *and* watch the generated test
  execute (verified on Wayland). Both are pinned to the standard **1280×720**
  viewport (exploration via the MCP `--viewport` arg, the test via the authored
  config) so the agent inspects the same geometry the deployed check runs at.

### Skill, references, docs

- New skill `.agents/skills/cep-test-authoring/` (staged via the existing
  Makefile skill copy): `SKILL.md` (explore→assess→author→run→compare
  workflow, reuse conventions, quality gate, knowledge rules) plus
  `references/` — `intent-template.ai`, `critic-prompt.md`,
  `quality-checklist.md`.
- Package format fixed in `contracts/package-layout.md`: a
  `<TestName>-<YYYYMMDD>.tar.gz` deployable unchanged via
  `--test-artifact`/S3; `cep_package` refuses to build on a secret found
  outside `.env`.
- `WRITING-TESTS.md` gained a two-audience "AI-Assisted Test Authoring"
  chapter; `README.md` a pointer; a site's `KNOWLEDGE.md` was seeded as a
  demo of the per-site knowledge convention.

### Verification

Integration tests (`tests/integration/test_modes.py`,
`tests/integration/test_authoring_orchestrator.py`): authoring env-injection
+ site-level rw mount matrix, the exit-3 refusals, the no-key warning, and
the orchestrator PREFLIGHT failures + cap-termination. Scheduled-path
regression covered by the existing suite (`test_collision.py` unchanged and
green).

End-to-end proven live against `example.com` with `gemini-3.1-flash-lite`:
plain-language intent → AI-authored deterministic test → 2/2 clean runs →
independent critic **pass** → gate → packaged `.tar.gz`; the package then ran
through the real `check_cep --test-artifact` path on the **base** image with
`GEMINI_API_KEY` unset → `OK` with perfdata (confirms FR-020/SC-003 — no AI at
run time). Two defects were found and fixed during this run:

- The `ai`-stage `npm install` pruned the base image's `node_modules`
  (`@playwright/test` / the `playwright` runner), which broke `npx playwright
  test` in the authoring image. Root cause: the base stage deleted its
  `package.json`, orphaning `node_modules`, so npm 7+ reified the tree to only
  the AI packages. Fixed by keeping the base manifest, which makes the
  ai-stage install additive (one npm prefix, more packages).
- The orchestrator's critic phase logged its progress line to stdout while the
  caller captured that stdout as the verdict — fixed so the captured function
  emits only the verdict.

---

## Spec 019 — Pin Gemini CLI to Latest Stable Release

**Branch**: `019-update-gemini-cli`

### Summary

`@google/gemini-cli` was the only build dependency in `src/container/Dockerfile`
installed without a version pin (`npm install @google/gemini-cli @playwright/cli`),
so every AI image build (`image-ai`, `test-image-ai`) silently resolved to
whatever npm's `latest` dist-tag happened to be that day. Pinned it to the
current stable release, `0.49.0`, following the same `ARG`/Makefile-variable
pattern already used for `PLAYWRIGHT_VERSION`.

### Version pin

`GEMINI_CLI_VERSION` (default `0.49.0`) in `Makefile`, passed via `--build-arg`
to the `image-ai` and `test-image-ai` targets; `ARG GEMINI_CLI_VERSION=0.49.0`
in `src/container/Dockerfile`'s `ai` stage builds `AI_NODE_PACKAGES` as
`@google/gemini-cli@${GEMINI_CLI_VERSION}`. Override with
`make image-ai GEMINI_CLI_VERSION=x.y.z`. An invalid version fails the build
loudly via npm's own `ETARGET` error — no silent fallback.

### Scope

Only the AI image variants are affected; `make image`/`test-image` (the
non-AI base images) remain unchanged and gemini-free.

---

## Spec 018 — Lightpanda 0.3.4 Upgrade & Broader Test Coverage

**Branch**: `018-lightpanda-034-upgrade`

### Summary

Bumped the pinned native Lightpanda browser binary from `v0.2.6` to `0.3.4`
(`ARG LIGHTPANDA_BROWSER_VERSION` in `src/container/Dockerfile`) and expanded
the Lightpanda integration lane to cover the check kinds the newer engine can
now run reliably.

### Playwright bumped v1.58.2 → v1.60.0

Aligned the container's Playwright with the version the official
`lightpanda-io/demo` runs (`~1.60.0`): base image `mcr.microsoft.com/playwright:
v1.60.0-noble` (Makefile `PLAYWRIGHT_VERSION` + Dockerfile ARG) and
`@playwright/test` in `src/container/package.json`/`package-lock.json`. No
breaking 1.59/1.60 change affects this project (the removed `connectOverCDP`
`logger` option isn't used; no `videosPath`/`videoSize`/`ariaRef`/`exposeBinding`
/`junit` usage). Full integration suite unchanged (22 passed). Note: the bump
does **not** unlock Lightpanda interaction on heavy pages — the click hang below
persists on 1.60, confirming it is a Lightpanda actionability limit, not a
Playwright-client version issue.

### Version pin — mind the tag scheme

The `0.3.x` releases dropped the `v` prefix used by the `0.2.x` line. The pin
is `0.3.4` (**not** `v0.3.4`, which 404s); the download-URL template is
unchanged. The build hard-fails via `curl -f` if the asset is missing, so the
pin stays reproducible.

### Expanded Lightpanda lane

`FIXTURES_LIGHTPANDA` in `tests/integration/test_modes.py` grew from 2 to 4
fixtures. Promoted (same Nagios verdict as Chromium, verified empirically):

- `tc_fail` — failing-assertion path → `CRITICAL -`
- `tc_timeout` — timeout guardrail → `CRITICAL - ... timed out` within its limit

### Upgrade canary (`tc_pass_canary`)

`tc_pass` additionally runs in the Lightpanda lane as a **strict xfail canary**
with Chromium-lane expectations (`OK -`, exit 0). It is a *broad* interaction
canary: `tc_pass` trips on the first unsupported interaction — a number-input
`fill()` that raises `InvalidStateError` (~20s → `CRITICAL` → XFAIL, suite stays
green) — and never reaches its click. An XPASS therefore requires the engine to
broadly support interaction (number/date `fill()` **and** click actionability
**and** value read-back), not a single fix. When a future Lightpanda pin bump
makes it pass, `strict=True` turns the XPASS into a loud suite failure — the
automatic signal to re-review which fixtures can be promoted, replacing manual
per-upgrade probing. The interaction limits are architectural (no CSS layout
engine, so Playwright's click actionability hit test cannot converge on
CSS-framework pages); analysis and rejected alternatives (e.g. `force: true` —
would weaken the user-fidelity guarantee) are documented in the spec folder
(`dual-engine-assessment.md`, research item R6).

### Capability boundary (verified on 0.3.4, cross-checked vs. changelog + demo)

Genuinely improved: text/password `fill()` now writes the DOM value, and
`locator.click()` works on **simple/static pages** (an `example.com` link-click
navigates, matching the official `lightpanda-io/demo`). Still limited: click
**hangs on complex / JS-heavy app pages** — on `practice.expandtesting.com` the
element is found but Playwright's click actionability never completes → timeout,
so multi-field forms (`tc_pass`) and multi-page flows (`tc_register_pass`), which
target that heavy site, remain Chromium-only. Also: `fill()` on
`<input type=number|date>` throws `InvalidStateError`; `getByText()`/`toHaveValue()`
matchers are unreliable on some pages. Vision fixtures stay permanently
Chromium-only (no rendering engine). No check was weakened to pass on Lightpanda;
unsupported interactions return a clear `CRITICAL` within their time limit (no
hang).

---

## Spec 017 — S3 Source: Explicit TGZ Artifact Input

**Branch**: `017-s3-tgz-source`

### Summary

Replaced the implicit `{test_name}/scripts.tgz` S3 key derivation with an
explicit `--test-artifact` parameter. The artifact value encodes both bucket
and key for S3 sources (`/bucket/path/to/tests.tgz`) and accepts a local
directory or `.tgz`/`.tar.gz` file for local sources.

### Breaking change — `--s3-bucket` removed

The `--s3-bucket` CLI argument and the `S3_BUCKET` container environment
variable are **removed**. The bucket name is now the first path segment of
`--test-artifact`. Update existing S3 check commands:

```
# Before
--test-source s3 --s3-bucket mybucket

# After
--test-source s3 --test-artifact /mybucket/path/to/tests.tgz
```

### New parameter — `--test-artifact`

| `--test-source` | `--test-artifact` value | Behaviour |
|-----------------|------------------------|-----------|
| `s3` | `/bucket/key/tests.tgz` | Downloaded from S3, cached in `testscripts-cache/`, extracted to container |
| `local` | `/path/to/tests.tgz` | Mounted at fixed container path, extracted inside container |
| `local` | `/path/to/tests/` | Directory mounted directly at `/home/pwuser/tests` |

### New container environment variable — `TEST_ARTIFACT`

The value of `--test-artifact` is forwarded into the container as
`TEST_ARTIFACT`. Source plugins use it to locate and acquire test scripts.

### Deprecation — `--test-dir`

`--test-dir` continues to work for `--test-source=local` directory mounts
but now emits a deprecation warning to stderr. Use `--test-artifact` instead.
Supplying both `--test-dir` and `--test-artifact` is an error.

### S3 cache layout

Cache entries now mirror the full artifact path under `testscripts-cache/`:

```
testscripts-cache/
└── mybucket/
    └── path/
        └── tests.tgz
```

Freshness is checked via S3 `HeadObject` (mtime + size comparison).

---

## Spec 014 — AI Agent Skill Files

**Branch**: `014-ai-agent-skills`

### Summary

Added three AI agent skill folders under `.agents/skills/` that give any
AI coding agent instant senior-level knowledge for check-cep-vision image
matching, Sakuli-to-Playwright migration, and general Playwright test
authoring. Skills are also deployed into the container at
`/home/pwuser/.agents/skills/`.

### Added

- `check-cep-vision` skill — SKILL.md with quick start, decision tree,
  region presets, click offsets, hybrid fallback, anti-patterns, and
  environment reference. Supporting docs: api-reference.md (complete
  function signatures and types), template-guide.md (capture workflow and
  crop rules), vision-explainer.md (two-stage matching pipeline internals),
  troubleshooting.md (diagnosing not-found/ambiguous failures)
- `sakuli-migration` skill — SKILL.md with 5-rule migration framework
  ("migrate locator intent, not just test outcome"), translation table,
  migration definition of done, and Rule 3a pragmatic fallback doctrine.
  Supporting docs: migration-rules.md, translation-table.md,
  project-structure.md, cookie-consent.md
- `playwright-skill` symlink — links to the existing `playwright-skill/`
  submodule for general Playwright test authoring guidance
- Makefile `_copy-skills` target — copies `.agents/skills/` (with `cp -rL`
  to dereference symlinks) into the Docker build context before image
  builds, cleans up afterward
- `.gitignore` entry for `src/container/.agents-skills/` (temporary build
  artifact)

### Changed

- `src/container/Dockerfile`: added COPY for `.agents-skills/` into
  `/home/pwuser/.agents/skills/` with Gemini-compatible symlink at
  `/home/pwuser/.gemini/`
- `Makefile`: `image` and `test-image` targets now depend on `_copy-skills`

---

## Spec 013 — More Realistic Test Coverage for check_cep

**Branch**: `013-more-tests`

### Summary

Expanded the regression suite with a new wave of realistic, visually busy local fixtures and documented the hard-but-fair authoring patterns needed for reliable Playwright + vision tests. The branch also clarified and stabilized the Lightpanda path used by the integration suite.

### Added

- New realistic local fixtures under `tests/fixtures/`:
  - `tc_shop_catalog_grid`
  - `tc_news_homepage_busy`
  - `tc_marketplace_preview_tile`
  - `tc_marketplace_anchor_then_target`
  - `tc_marketplace_real_photo_pair`
- New lessons-learned documents:
  - `docs/lessons-learned/013-more-tests.md`
  - `docs/lessons-learned/013-lightpanda-versioning-and-install.md`

### Changed

- `tests/integration/test_modes.py`: registered the new realistic fixtures in the local/S3 matrix and made the Lightpanda lane explicitly ignore spectate mode so `CEP_SPECTATE=1` can still be used for Chromium demo runs.
- `tests/integration/conftest.py`: added an explicit `spectate` override to `run_check_cep()` so individual integration lanes can disable headed mode intentionally.
- `WRITING-TESTS.md`: expanded with advanced guidance for realistic clutter fixtures, ambiguity-first assertions, anchor-then-target matching, repeated region tightening, and similar-photo handling, plus direct links to the marketplace examples.
- `src/container/Dockerfile`: documented the Lightpanda package/binary version split, pinned the standalone browser binary to `v0.2.6`, and made the binary install deterministic at `/usr/local/bin/lightpanda`.
- `src/container/package.json` / `src/container/package-lock.json`: removed the unused `@lightpanda/browser` npm dependency after confirming the runtime path uses the standalone Lightpanda binary only.

### Fixed

- Lightpanda integration tests now pass on the standalone-binary path without depending on the npm wrapper package.
- Lightpanda tests no longer fail when the outer pytest run uses `CEP_SPECTATE=1` for Chromium observation.
- The repository now records the actual Lightpanda integration model clearly: Playwright connects over CDP to `/usr/local/bin/lightpanda serve`, not through the npm package runtime.

---

## Spec 012 — Failure Screenshot in Playwright Report

**Branch**: `012-failure-screenshot`

### Summary

Changed the demo `playwright.config.ts` template so that failed tests show a full-page screenshot in the HTML report instead of a long, unreadable HTML page dump.

### Changes

- Added `screenshot: { mode: 'only-on-failure', fullPage: true }` to the `use` section — Playwright now captures a full-page screenshot at the moment of failure.
- Existing user configs are not modified automatically; see `specs/012-failure-screenshot/quickstart.md` for manual migration.

---

## Spec 011 — Externalize Demo Configurations

**Branch**: `011-externalize-demo-configs`

### Summary

Moved inline demo file content out of `setup-omd-site.sh` into a new `omd-demo/` directory that mirrors the OMD site root. The setup script now does a recursive copy instead of generating files via heredocs.

### Changes

- New `omd-demo/etc/` tree containing the demo Playwright test (`consol.test.ts`, `playwright.config.ts`) and a Naemon monitoring config (`cep-demo.cfg`) with portable `$USER2$`/`$USER4$` macros.
- `setup-omd-site.sh`: replaced heredoc section with `cp -r omd-demo/etc/ $OMD_ROOT/etc/`, added validation for missing/empty `omd-demo/`, extended `chown` scope for the Naemon config path, added web symlink (`var/www/check_cep` → `var/tmp/check_cep`).
- make the demo test case fail from time to time (1 out of 10 on a random basis)

---

## Spec 010 — RunContext: Shared Execution Context

**Branch**: `010-run-context`

### Summary

Introduced two frozen dataclasses to eliminate function signature churn across the plugin:

- **`RunConfig`** (33 typed fields): immutable wrapper for all CLI arguments, replacing raw `argparse.Namespace` access after argument parsing.
- **`RunContext`** (12 fields): immutable per-run state combining identity (`hostname`, `servicedescription`, `testname`, `testident`, `container_name`), timing (`start_time`, `started_str`, `timeout_deadline`), paths (`result_dir`, `pid_file`, `omd_root`), and the nested `RunConfig`.

### Migrated Functions

Four functions now accept `RunContext` instead of individual shared-state parameters. `resolve_path_template` remains a standalone string utility (no RunContext dependency).

| Function | Before | After |
|---|---|---|
| `resolve_report_url` | 7 args | 2 args (`ctx`, `timestamp`) |
| `build_podman_command` | 5 args | 3 args |
| `run_cleanup` | 5 args | 2 args |
| `build_env_vars` | 2 args | 1 arg |
| `resolve_path_template` | 4 args | 4 args (unchanged, pure string utility) |

Total positional parameters reduced from 23 to 12.

### Other Changes

- All `args.*` access is now confined to the `RunConfig` constructor; the rest of `main()` reads from `config.*` or `ctx.*`.
- `RunContext` is logged at `DEBUG` level immediately after construction.
- `main()` is structured in four clearly separated phases: parse + `RunConfig`, validate, `RunContext` construction, run + format.
- New test helper module `tests/unit/test_run_context.py` with `make_config(**overrides)` and `make_ctx(**overrides)` factories for single-override unit test setup.
- Deleted `docs/CONTEXT.md` (superseded by `specs/010-run-context/`).

---

## Spec 009 — Local Report Housekeeping

**Branch**: `009-report-management`

### Added
- `%t` placeholder in `--result-dir` and `--report-url` — resolves to the process start time (Unix epoch), giving each run its own isolated timestamped directory
- `--report-retention Xh` — auto-deletes old per-run directories after each check, oldest-first, with a 10 s safety margin before the plugin timeout deadline
- `CleanupResult` dataclass, `ReportCleanupPlugin` Protocol, and `LocalCleanup` implementation — storage-agnostic cleanup with S3 extensibility in mind
- `CEP_STARTED` env var — host process start time passed into the container so `test-meta.json` records the same timestamp used for `%t`
- `docs/CONTEXT.md` — design document for a future `RunContext` refactor

### Changed
- `test-meta.json` schema v2: `timestamp` field renamed to `finished`; new `started` field added (Unix epoch of host process start)
- PID file relocated from `result_dir/` to `$OMD_ROOT/var/tmp/check_cep.{testident}.pid` so the duplicate-run guard works when `%t` creates unique per-run directories
- Dockerfile: direct nightly binary fallback for Lightpanda when the npm postinstall fails due to GitHub API rate-limiting during the build
- `patch-lightpanda.js`: infrastructure log lines moved from `console.error` to `console.log` with `[CEPDBG]` prefix — prevents false WARNING triggers from stderr detection
- `run.py`: `OSError` added alongside `RuntimeError` when catching Lightpanda startup failures — missing binary now produces `UNKNOWN` instead of an unhandled exception crash

### Fixed
- Playwright report URL in plugin output now resolves `%t` to the correct run timestamp when `test-meta.json` contains `started`

---

## Spec 008 — Unified Debug Logging

**Branch**: `008-debug-logging`

### Added
- `cepDebug(message)` function in `check-cep-helpers` — test authors can emit debug-only messages with the `[CEPDBG]` prefix, visible only with `--debug`
- TypeScript declaration for `cepDebug` in `check-cep-helpers/index.d.ts`

### Changed
- Vision traces (`check-cep-vision`) moved from `console.error('[cep] ...')` on stderr to `console.log('[CEPDBG] ...')` on stdout — eliminates false WARNING triggers from stderr pollution and makes vision diagnostics visible with `--debug`
- `extract_output_from_steps()` now accepts a `debug` parameter; stdout lines starting with `[CEPDBG]` are filtered out unless `--debug` is active — single filtering point on the host side
- `extract_output_from_steps()` no longer filters `[cep] ` from stderr — all stderr entries pass through unconditionally (no `[cep]` lines will be produced anymore)
- `run.py` dispatcher now forwards Playwright stdout and stderr unchanged — removed `[cep]` prefix filter loop

### Fixed
- False WARNING status when running vision-using tests (caused by `[cep]` lines on stderr being detected as `has_stderr`)

---

## Spec 007 — Vision Autoscroll (Best-Effort Interaction Functions)

**Branch**: `007-vision-autoscroll`

### Added
- `vision.clickBestEffort(locator, options?)` — scroll into view + click with progressive fallback (standard → forced → DOM-level)
- `vision.typeBestEffort(locator, text, options?)` — scroll into view + type with progressive fallback
- `vision.fillBestEffort(locator, value, options?)` — scroll into view + fill with progressive fallback
- `scrollIntoView` option (default: `true`) to opt out of automatic scrolling when needed
- Transparent Lightpanda compatibility: scroll step silently skipped on DOM-only browsers
- Debug logging for individual fallback steps when `--debug` is active (`process.env.DEBUG`)
- TypeScript declarations for all three new functions and the `scrollIntoView` option
- `check-cep-helpers` npm package bundled in the container — shared test utilities (`cepLog`, `cepLogLocated`, `cepLogFound`, `cepLogType`, `cepLogPress`, `cepLogWait`, `cepLogUrl`) for timestamped Playwright test logging

### Changed
- Existing migrated testcases refactored to use centralized bestEffort functions, replacing duplicated local `clickWithFallback` helpers and ad-hoc `scrollIntoView` evaluate calls
- Logging helpers extracted from 7 testcase-local `functions/index.ts` files into `check-cep-helpers`, eliminating identical copies of `cepLog` and its derivatives

---

## Spec 006 — README Visual Teaser

**Branch**: `006-readme-teaser`

### Added
- 4-scene animated GIF teaser at the top of README.md: passing test, Playwright report, failing test with "Invalid credentials", error details
- Title cards (1-second, dark background, white text) between each scene for context
- `scripts/teaser/teaser-pass.test.ts` — passing login with `highlightLocator()` on the "Signed in as operator" result
- `scripts/teaser/teaser-fail.test.ts` — login with "operator " (trailing space) triggers "Invalid credentials" rejection with red styling
- `scripts/teaser/record-report.js` — records Playwright HTML report navigation inside the container
- `scripts/generate-teaser.sh` — orchestrates 4 test/report recordings, title cards, video concatenation, and GIF conversion
- `make teaser` target to regenerate the GIF reproducibly

### Changed
- Login fixture (`login.html`) `handleSignIn()` now validates the username — non-"operator" usernames show "Invalid credentials" in red with light-red input backgrounds
- Pass/fail scenes are visually distinct: green "Signed in as operator" vs. red "Invalid credentials" with red-tinted input fields

### How it works
- Runs two teaser-specific tests via check_cep with Playwright video recording (`CEP_SLOW_MO=600`, `CEP_VISION_HIGHLIGHT_MS=800`)
- Passing test enters "operator" → success. Failing test enters "operator " (trailing space) → web app rejection with red error styling
- Records Playwright HTML report navigation via `podman run` with `record-report.js`
- ffmpeg generates title cards, normalizes all video segments, concatenates, and converts to GIF via two-pass palette method
- GIF parameters: 640px wide, 10 fps, 128 colors, bayer dithering — stays under 5 MB

---

## Spec 005 — Lightpanda Browser Integration

**Branch**: `005-lightpanda-browser`

### Added
- `--browser lightpanda` CLI flag for using Lightpanda as an alternative headless browser engine
- CJS monkey-patch (`patch-lightpanda.js`) that transparently redirects Playwright's `chromium.launch()` to Lightpanda's CDP endpoint — no test file changes needed
- `canScreenshot()` guard in check-cep-vision so vision functions degrade gracefully on browsers without a rendering engine
- Lightpanda integration tests (`tc_lp_pass` fixture)
- Lightpanda section in WRITING-TESTS.md

### Fixed
- `[cep]` infrastructure messages (from monkey-patch `console.error()`) no longer leak into Nagios output — filtered in both `run_playwright()` and `extract_output_from_steps()`
- Container-side `print("[cep] ...")` calls replaced with `logger.debug()` to avoid bypassing the output filter
- Lightpanda lifecycle extracted into `start_lightpanda_cdp()` / `stop_lightpanda_cdp()` helpers
- `BROWSER` env var now always set in container environment (was conditional, causing inconsistency)

### Limitations
- Lightpanda is experimental: single navigation + DOM reads only
- `fill()`, `click()` with navigation, second `goto()`, and complex sites crash the CDP server
- Vision matching not available (no rendering engine)

---

## Spec 004 — Advanced Vision Tests and Documentation

**Branch**: `004-vision-advanced-tests`

### Added
- Three worked example fixtures: `tc_vision_example_form`, `tc_vision_example_console`, `tc_vision_example_login`
- Spectate mode (`CEP_SPECTATE=1`) for headed test demos with configurable slow-motion and highlight overlays
- `WRITING-TESTS.md` — comprehensive test authoring handbook covering folder structure, vision API, templates, regions, click offsets, selector strategy, and worked examples
- Chrome binary wrapper that injects GPU-disable and Wayland flags at the binary level — `playwright codegen` now works in containers
- `cep_codegen` convenience alias for `npx playwright codegen`
- `test.step()` performance data extraction — each step's duration becomes a separate Nagios metric
- DOM selector strategy guide (recommended default over vision)

### Changed
- Tutorial moved from standalone file to `README.md`

---

## Spec 003 — check-cep-vision Library

**Branch**: `003-check-cep-vision`

### Added
- `check-cep-vision` npm package bundled in the container at `/home/pwuser/node_modules/check-cep-vision`
- Vision-only functions: `locateByImage`, `waitForImage`, `existsByImage`, `clickByImage`, `typeByImage`
- DOM helper functions: `clickFirstVisible`, `fillFirstVisible`
- Hybrid functions with automatic DOM fallback: `clickByImageOr`, `typeByImageOr`
- Debug functions: `highlightByImage`, `highlightLocator`, `highlightFirstVisible`
- Region presets (`header`, `main`, `footer`, `left`, `right`, `topLeft`, `topRight`) and custom `RectRegion` support
- Multi-scale template matching (default scales: 0.97, 1.0, 1.03)
- Ambiguity detection with configurable gap threshold
- Debug artifact output (`*-region.png`, `*-annotated.png`, `*-meta.json`)
- `--headed` flag for running tests with a visible browser on the host desktop
- TypeScript declarations (`index.d.ts`) for full IDE support

### Dependencies
- `opencv-wasm` 4.3.0-10 (WASM-compiled OpenCV for template matching)
- `pngjs` 7.0.0 (PNG decode/encode)

---

## Spec 002 — Test Environment and Bug Fixes

**Branch**: `002-test-env-setup`

### Added
- Pytest integration test suite (`tests/integration/test_modes.py`) with parametrized fixtures for local and S3 modes
- `conftest.py` test helpers: `run_check_cep()`, `local_test_dir()`, `run_check_cep_s3()`
- OMD install script for development environments
- Test fixtures: `tc_pass`, `tc_fail`, `tc_timeout`, `tc_syntax`, `tc_register_pass`

### Fixed
- `result_dest == "local"` guards that prevented result artefacts from being written in local mode
- Test directory discovery (`chdir` to first `test.ts` location)
- Container build setup reorganized for reproducibility

---

## Spec 001 — CEP Framework Overview

**Branch**: `001-cep-framework-overview`

### Added
- `check_cep` host-side Nagios/Naemon plugin (Python) — CLI params, Podman container orchestration, result parsing, Nagios-formatted output
- `run.py` container-side dispatcher — plugin architecture with source/dest/logging modules
- Plugin modules: `source_local.py`, `source_s3.py`, `dest_local.py`, `dest_s3.py`, `logging_loki.py`
- Container image based on Microsoft Playwright (`mcr.microsoft.com/playwright`)
- `steps.json` and `test-meta.json` result format
- CLI flags: `--test-source`, `--result-dest`, `--logging`, `--timeout`, `--host-name`, `--service-description`, `--image`, `--test-dir`, `--result-dir`
- Template variables `%h` / `%s` for host-name/service-description in paths
- SELinux-compatible volume mounts (`:z` suffix)
- CPU limit hardcoded at 2 cores
- PID file concurrency control
