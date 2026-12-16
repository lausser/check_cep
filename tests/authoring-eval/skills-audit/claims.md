# Skill claim inventory (spec 033, US1)

Every factual statement in the three project skills, checked against the
shipped code and image (check_cep 0.32.0, image `ai-latest`, `@playwright/test`
1.65.1, Node 26). Locations refer to the audited text: the skills at commit
`1b4fdba` (the benchmark baseline `eac413e` plus the committed `examples/`).
Generic behavioural advice is grouped per section and marked `reviewed by
hand`. A row with outcome `corrected` names the new text.

Outcomes: `confirmed` · `corrected` · `removed`.
Kinds: `api` · `option` · `default` · `path` · `env` · `command` · `perfdata` ·
`behaviour` · `example`.

| ID | Location | Claim | Kind | Outcome | Evidence |
|---|---|---|---|---|---|
| AUT-001 | `cep-test-authoring/SKILL.md:17` | `check_cep --authoring` opens a bash shell in the `ai` image, keyless by default; work as `pwuser` | behaviour | confirmed | src/check_cep AUTHORING_SHELL_START (`exec bash -i`); image user pwuser (`podman run … id`); default model opencode/big-pickle needs no key |
| AUT-002 | `cep-test-authoring/SKILL.md:25` | The service workspace is `/home/pwuser/tests`, the current directory | path | confirmed | src/check_cep:77 AUTHORING_TESTS_DIR |
| AUT-003 | `cep-test-authoring/SKILL.md:26` | `$CEP_KNOWLEDGE_FILE` is `/home/pwuser/knowledge/KNOWLEDGE.md`, copied back after the session | env | confirmed | src/check_cep:79 KNOWLEDGE_CONTAINER_FILE; sync-back in the session end |
| AUT-004 | `cep-test-authoring/SKILL.md:27` | `/home/pwuser/scratch/` is a scratch area discarded with the container | path | confirmed | src/container/Dockerfile:196 mkdir /home/pwuser/scratch; cep_authoring:76 |
| AUT-005 | `cep-test-authoring/SKILL.md:28` | `/home/pwuser/results/` keeps progress reports, metrics and packages | path | confirmed | cep_authoring:75 RESULTS default; cep_package:11 |
| AUT-006 | `cep-test-authoring/SKILL.md:39` | `variables/`, `pages/` optional "as in docs/writing-tests.md of check_cep" | path | corrected | the repo doc is not in the image → "optional: shared test data, local HTML pages" |
| AUT-007 | `cep-test-authoring/SKILL.md:45` | check_cep warns about every new file outside the layout at session end | behaviour | confirmed | src/check_cep:2957 `WARNING: authoring left unexpected file in workspace` |
| AUT-008 | `cep-test-authoring/SKILL.md:97` | `chrome-devtools-mcp` is available for discovery | command | confirmed | image: /home/pwuser/node_modules/.bin/chrome-devtools-mcp |
| AUT-009 | `cep-test-authoring/SKILL.md:107` | Confirm locators with the `@playwright/cli` skill | path | corrected | the image's skill is named `playwright-cli` (ls /home/pwuser/.agents/skills) → "`playwright-cli` skill" |
| AUT-010 | `cep-test-authoring/SKILL.md:107` | Locator preference getByRole → getByText → getByLabel → getByTestId; a good locator resolves to one element | behaviour | confirmed | reviewed by hand (Playwright locator guidance) |
| AUT-011 | `cep-test-authoring/SKILL.md:125` | Refuse to fabricate a test for an incoherent or non-deterministic intent | behaviour | confirmed | reviewed by hand; baseline shows the model does not follow it (Incoherent 3/3 timeouts) — sharpened in the rewrite (T045) |
| AUT-012 | `cep-test-authoring/SKILL.md:145` | Thresholds are handled downstream; emit the measurement only | behaviour | confirmed | reviewed by hand; the pointer to --warningx/--criticalx is added with the perfdata rule (T037) |
| AUT-013 | `cep-test-authoring/SKILL.md:160` | Exploration browser and test runtime both use 1280×720 | default | confirmed | Playwright default viewport 1280×720; examples/*/playwright.config.ts |
| AUT-014 | `cep-test-authoring/SKILL.md:176` | Run with `npx playwright test --output /home/pwuser/scratch/test-results` | command | confirmed | cep_authoring RUN phase uses the same output dir |
| AUT-015 | `cep-test-authoring/SKILL.md:180` | Consecutive clean runs, default 2 | default | confirmed | cep_authoring:31 CLEAN_RUNS=2; -r/--clean-runs |
| AUT-016 | `cep-test-authoring/SKILL.md:207` | The worked examples are verified against the sample app in `tests/authoring-eval/golden/` | path | corrected | that folder is not in the image → "Each ships a VERIFICATION.md that says which sample pages it runs against" |
| AUT-017 | `cep-test-authoring/SKILL.md:220` | `clickBestEffort(locator, options?)` scrolls into view and clicks with standard → forced → DOM fallback | api | confirmed | check-cep-vision/index.js:1178 clickBestEffort; index.d.ts:102 |
| AUT-018 | `cep-test-authoring/SKILL.md:222` | `clickByImageOr(page, template, locatorFallback)` / `typeByImageOr(...)` | api | corrected | index.d.ts:98-99 → "clickByImageOr(page, template, candidates) (Playwright locators) / typeByImageOr(page, template, text, selectors) (CSS selector strings)" |
| AUT-019 | `cep-test-authoring/SKILL.md:238` | Templates the test uses are copied into the test folder | behaviour | confirmed | reviewed by hand; cep_package packs the whole workspace incl. assets/ |
| AUT-020 | `cep-test-authoring/SKILL.md:260` | Load `.env` with `process.loadEnvFile` only when it exists | api | confirmed | image Node v26.13.1 has process.loadEnvFile; used by examples/MultiPageJourney/functions |
| AUT-021 | `cep-test-authoring/SKILL.md:273` | A `WARNING: CLEARTEXT PASSWORD` line in VERIFICATION.md marks a cleartext password | behaviour | confirmed | cep_authoring:400 greps that line and logs the warning |
| AUT-022 | `cep-test-authoring/SKILL.md:285` | Example label `'load_time'=0.83s` | perfdata | removed | a duration under a custom label; durations are the generated `run_duration`/`test_duration`/step labels (CHANGES.md 0.31.0) |
| AUT-023 | `cep-test-authoring/SKILL.md:288` | Parsed as `'label'=value<unit>`, unit letters or `%` | perfdata | corrected | src/check_cep:1900 regex `([\d]+\.?[\d]*)([a-z%]*)` → "a non-negative number, the unit optional (lowercase letters or %)" |
| AUT-024 | `cep-test-authoring/SKILL.md:295` | A `perfdata_*` annotation whose description is the number (unit optional) becomes perfdata | perfdata | confirmed | src/check_cep:1799-1806 |
| AUT-025 | `cep-test-authoring/SKILL.md:305` | Labels of NagiosPerfData lines and perfdata_* annotations are printed as written | perfdata | corrected | src/check_cep:1805 applies snake() to annotation names → "prints NagiosPerfData labels as written and turns perfdata_* annotation names into snake_case" |
| AUT-026 | `cep-test-authoring/SKILL.md:304` | Step titles become perfdata labels in ms | perfdata | confirmed | src/check_cep:1813 step label = snake(title), unit ms |
| AUT-027 | `cep-test-authoring/SKILL.md:316` | The checklist has nine binary items | behaviour | confirmed | references/quality-checklist.md rows 1-9 (a tenth follows with T038) |
| AUT-028 | `cep-test-authoring/SKILL.md:330` | The critic is a fresh model process with the fixed prompt and returns {verdict, findings} | behaviour | confirmed | cep_authoring:270-302 `opencode run --agent critic`, verdict parsed from JSON |
| AUT-029 | `cep-test-authoring/SKILL.md:338` | Watch the test with `--headed`/`--vnc` and `CEP_SLOW_MO` | env | confirmed | src/check_cep:994,1106 pass CEP_SLOW_MO; run.py:426 |
| AUT-030 | `cep-test-authoring/SKILL.md:340` | `CEP_SPECTATE` is read only by the project's pytest suite | env | confirmed | grep: only tests/integration/conftest.py, test_layered_checks.py |
| AUT-031 | `cep-test-authoring/SKILL.md:354` | `cep_package` writes `/home/pwuser/results/<TestName>-<YYYYMMDD>.tar.gz` | command | confirmed | cep_package:43-44 |
| AUT-032 | `cep-test-authoring/SKILL.md:359` | `cep_package` warns about a cleartext secret outside .env and still packages | behaviour | confirmed | cep_package:18-21,77-81 |
| AUT-033 | `cep-test-authoring/SKILL.md:369` | Read and update the knowledge file at session start/end; never a KNOWLEDGE.md in the workspace | behaviour | confirmed | src/check_cep:79; reviewed by hand |
| AUT-034 | `cep-test-authoring/SKILL.md:55` | Spec identifiers in the text (FR-007, FR-020, FR-001b, … SC-005, spec-003) | behaviour | corrected | removed in the rewrite (T045); tests/unit/test_skill_format.py::test_no_spec_identifiers |
| AUT-035 | `cep-test-authoring/references/quality-checklist.md:7` | The orchestrator evaluates this checklist at its GATE phase | behaviour | corrected | cep_authoring:305-320 GATE checks clean runs, critic verdict, VERIFICATION.md only → "the session walks the list; the GATE checks part of it mechanically" |
| AUT-036 | `cep-test-authoring/references/quality-checklist.md:7` | A failed gate consumes an iteration; at the cap a progress report, no package | behaviour | confirmed | cep_authoring:378-419 loop, progress report, exit 1 |
| AUT-037 | `cep-test-authoring/references/critic-prompt.md:9` | The critic payload is the prompt, then the intent file, then the test files | behaviour | confirmed | cep_authoring:279-284 |
| AUT-038 | `cep-test-authoring/references/critic-prompt.md:48` | The critic returns a JSON object {verdict, findings} | behaviour | confirmed | cep_authoring:292-299 parses .verdict |
| AUT-039 | `cep-test-authoring/references/intent-template.ai:33` | Values to Capture: optional, no thresholds | behaviour | confirmed | reviewed by hand; extended in T040 |
| AUT-040 | `cep-test-authoring/references/intent-template.ai:29` | `@`-references resolve relative to the workspace; backticks keep a full stop out of the name | path | confirmed | cep_authoring PREFLIGHT resolves @refs relative to the intent folder |
| AUT-041 | `cep-test-authoring/examples/MultiPageJourney/functions/index.ts:7` | The example resolves the shared sample app at `../../../sample-app` | path | corrected | absent inside the skill (image and repo) → pages resolved from the workspace (`journey/`), as in a deployed check |
| AUT-042 | `cep-test-authoring/examples/MultiPageJourney/functions/index.ts:15` | Demo credentials hardcoded in functions/index.ts | behaviour | corrected | the credentials rule (process.env / .env, no hardcoded fallback) → `credential('DEMO_USER')` reads env/.env |
| AUT-043 | `cep-test-authoring/examples/MultiPageJourney/VERIFICATION.md:19` | VERIFICATION.md repeats the demo password | behaviour | corrected | the skill forbids repeating a password in VERIFICATION.md → names the variables only |
| AUT-044 | `cep-test-authoring/examples/MultiPageJourney/VERIFICATION.md:30` | Run offline with `NM=$PWD/../../../../src/container/node_modules` | command | corrected | repo path, absent in the image → "How it runs: workspace with journey/ and .env, `npx playwright test`" |
| AUT-045 | `cep-test-authoring/examples/StableVsDynamic/functions/index.ts:5` | The example resolves the shared sample app at `../../../sample-app` | path | corrected | → probes/ resolved from the workspace |
| AUT-046 | `cep-test-authoring/examples/StableVsDynamic/VERIFICATION.md:16` | Run offline with repo node_modules path | command | corrected | → "How it runs" (workspace with probes/) |
| AUT-047 | `cep-test-authoring/examples/README.md:4` | Each example is a faithful copy of a golden pair | behaviour | corrected | examples use snake_case labels and env credentials, the golden twins do not → sentence removed |
| AUT-048 | `cep-test-authoring/examples/README.md:22` | functions/index.ts resolves the sample app by relative path in the repo | path | corrected | → "each example is a workspace without its pages" |
| AUT-049 | `cep-test-authoring/examples/MultiPageJourney/MultiPageJourney.test.ts:9` | MultiPageJourney runs green and emits `available_balance` | example | confirmed | tests/integration/test_skill_examples.py::test_worked_authoring_example_runs_as_a_workspace[MultiPageJourney] |
| AUT-050 | `cep-test-authoring/examples/StableVsDynamic/StableVsDynamic.test.ts:6` | StableVsDynamic runs green and emits `available_balance` | example | confirmed | test_skill_examples.py::test_worked_authoring_example_runs_as_a_workspace[StableVsDynamic] |
| VIS-001 | `check-cep-vision/SKILL.md:54` | Installed at `/home/pwuser/node_modules/check-cep-vision/` | path | confirmed | image: ls -d /home/pwuser/node_modules/check-cep-vision |
| VIS-002 | `check-cep-vision/SKILL.md:74` | Render baseline 1280×720, DPR 1, animations disabled, caret hidden | default | confirmed | examples/playwright.config.ts; capture with `animations: 'disabled'` (Playwright hides the caret by default) |
| VIS-003 | `check-cep-vision/SKILL.md:89` | Named region presets and their areas | option | confirmed | index.js:559-566 |
| VIS-004 | `check-cep-vision/SKILL.md:104` | Without a region the search uses a main-like inset, not the full page | default | confirmed | index.js:526-538 default-main-inset |
| VIS-005 | `check-cep-vision/SKILL.md:106` | `region` + `fullPage` → `invalid-options` | option | confirmed | index.js:665-672 |
| VIS-006 | `check-cep-vision/SKILL.md:110` | For label+input templates the match center lands on the label; clickOffset shifts the click | option | corrected | index.js:614-622 offsetPoint: without offset the click is the match center; clickOffset is from the template's top-left → text says so |
| VIS-007 | `check-cep-vision/SKILL.md:133` | typeByImageOr falls back to the first visible selector | api | confirmed | index.js:1042-1056 → fillFirstVisible |
| VIS-008 | `check-cep-vision/SKILL.md:137` | All click/type/fill operations highlight automatically | behaviour | corrected | index.js:1160 *BestEffort highlight only with highlightMs/env; image calls and *FirstVisible highlight by default (index.js:1113, 1000, 1018) |
| VIS-009 | `check-cep-vision/SKILL.md:141` | Highlight default 700 ms, `CEP_VISION_HIGHLIGHT_MS` overrides, 0 disables | default | confirmed | index.js:29, 908-909 |
| VIS-010 | `check-cep-vision/SKILL.md:150` | Decision tree signatures | api | confirmed | index.d.ts:90-104 |
| VIS-011 | `check-cep-vision/SKILL.md:181` | With BROWSER=lightpanda vision functions throw or fall back to DOM | env | confirmed | index.js:40, 828, 1043-1046, 1066-1069 |
| VIS-012 | `check-cep-vision/SKILL.md:183` | Debug artifacts only per call via debugDir/debugLabel | option | confirmed | index.js:447-473; no env var read |
| VIS-013 | `check-cep-vision/SKILL.md:190` | check-cep-helpers functions and their output | api | corrected | check-cep-helpers/index.js: formats confirmed; `cepLogFound` was missing → added to the import line and table |
| VIS-014 | `check-cep-vision/SKILL.md:218` | Related skill playwright-skill | path | confirmed | image: /home/pwuser/.agents/skills/playwright-skill |
| VIS-015 | `check-cep-vision/docs/api-reference.md:65` | VisionOptions defaults (confidence 0.9, gap 0.03, timeout 1200, poll 100, scales, maxCandidates 4, colors, scrollIntoView true) | default | confirmed | index.js:7-12, 740, 912-913, 1145 |
| VIS-016 | `check-cep-vision/docs/api-reference.md:122` | MatchResult reasons | api | confirmed | index.js:43-49 TERMINAL_REASONS + found/not-found/ambiguous |
| VIS-017 | `check-cep-vision/docs/api-reference.md:176` | canScreenshot example uses `page.click('#submit')` | api | corrected | page.click(selector) is the discouraged legacy API → `page.locator('#submit').click()` |
| VIS-018 | `check-cep-vision/docs/api-reference.md:192` | locateByImage does not throw on not-found/ambiguous; throws for lightpanda | api | confirmed | index.js:824-845 |
| VIS-019 | `check-cep-vision/docs/api-reference.md:258` | existsByImage returns false only for not-found | api | confirmed | index.js:883-900 |
| VIS-020 | `check-cep-vision/docs/api-reference.md:535` | clickFirstVisible accepts options although index.d.ts omits it | api | confirmed | index.js:996 vs index.d.ts:96 |
| VIS-021 | `check-cep-vision/docs/api-reference.md:599` | clickBestEffort: click → click({force}) → evaluate(el.click()) | api | confirmed | index.js:1178-1196 |
| VIS-022 | `check-cep-vision/docs/api-reference.md:699` | Constants and their values | default | confirmed | index.js:7-12, 1341-1348 |
| VIS-023 | `check-cep-vision/docs/api-reference.md:716` | debugLabel defaults to the failure reason | option | corrected | index.js:800 uses `match` for normal attempts; terminal failures use the reason → text says so |
| VIS-024 | `check-cep-vision/docs/api-reference.md:722` | Debug files {label}-region.png, -annotated.png, -meta.json | path | confirmed | index.js:447, 454, 473 |
| VIS-025 | `check-cep-vision/docs/troubleshooting.md:10` | Error message format | api | confirmed | index.js:816-818 |
| VIS-026 | `check-cep-vision/docs/troubleshooting.md:137` | Templates are at /home/pwuser/tests/<test-name>/assets/ | path | corrected | the test folder is the check root /home/pwuser/tests (src/container/image/plugins/source_local.py:45) → /home/pwuser/tests/assets/ |
| VIS-027 | `check-cep-vision/docs/troubleshooting.md:179` | Score bands for diagnosis | behaviour | confirmed | reviewed by hand (rule of thumb around the 0.9 default) |
| VIS-028 | `check-cep-vision/docs/template-guide.md:60` | Capture script imports from `playwright` | api | confirmed | image has /home/pwuser/node_modules/playwright |
| VIS-029 | `check-cep-vision/docs/template-guide.md:132` | clickOffset is relative to the match's top-left; without it the click is the center | option | confirmed | index.js:614-622 |
| VIS-030 | `check-cep-vision/docs/vision-explainer.md:18` | opencv-wasm is a ~4 MB WASM binary | default | corrected | image: opencv-bin.js 9.3 MB (package 17 MB) → "about 9 MB (WASM embedded in JavaScript)" |
| VIS-031 | `check-cep-vision/docs/vision-explainer.md:19` | pngjs is ~50 KB | default | corrected | image: du 704K → "under 1 MB" |
| VIS-032 | `check-cep-vision/docs/vision-explainer.md:24` | A match attempt takes 50-150 ms | behaviour | corrected | measured in the image (examples run): 47-544 ms → "about 50-300 ms, more for large regions and the first call" |
| VIS-033 | `check-cep-vision/docs/vision-explainer.md:62` | Stage 1 is grayscale TM_CCOEFF_NORMED at three scales | api | confirmed | engine/opencv-wasm.js:25-37; index.js:11, 253 |
| VIS-034 | `check-cep-vision/docs/vision-explainer.md:77` | Candidate buffer, dedup overlap 0.5 per scale and 0.45 across scales | default | confirmed | index.js:13, 223, 233, 261 |
| VIS-035 | `check-cep-vision/docs/vision-explainer.md:107` | Alpha-weighted color score formula | api | confirmed | index.js:277-305 |
| VIS-036 | `check-cep-vision/docs/vision-explainer.md:206` | Preset pixel rectangles at 1280×720 | option | confirmed | index.js:526-566 computed at 1280×720 |
| VIS-037 | `check-cep-vision/examples/basic-click.ts:11` | basic-click runs against example-app.test | example | corrected | fictional host, not runnable → fixture/form.html via baseURL; green in test_skill_examples.py |
| VIS-038 | `check-cep-vision/examples/hybrid-fallback.ts:12` | hybrid-fallback runs against example-app.test | example | corrected | → fixture/form.html; green, both calls take the vision path (strategy=vision) |
| VIS-039 | `check-cep-vision/examples/region-scoped.ts:12` | region-scoped runs against example-app.test | example | corrected | → fixture/items.html (rows at the documented rectangles); green |
| VIS-040 | `check-cep-vision/examples/staged-anchor.ts:18` | staged-anchor runs against example-app.test | example | corrected | → fixture/dashboard.html (same icon in two panels); green |
| VIS-041 | `check-cep-vision/examples/capture-templates.mjs:17` | Output: PNG files in the assets/ directory alongside this script | path | corrected | code wrote to ../assets → examples/assets/; captures the fixture templates in the image |
| VIS-042 | `check-cep-vision/examples/playwright.config.ts:9` | The config disables animations and hides the caret | option | corrected | the config sets neither (they are screenshot options) → comment rewritten; config gains testMatch and the fixture baseURL |
| SAK-001 | `sakuli-migration/SKILL.md:32` | sakuli-expert-ultimate lives at .claude/skills/… | path | corrected | not in the image (ls /home/pwuser/.agents/skills) → "where it is installed" |
| SAK-002 | `sakuli-migration/SKILL.md:68` | Project structure `test.ts`, `functions/`, `assets/` | path | corrected | `test.ts` matches no default testMatch and the config is missing → `<TestName>.test.ts`, `playwright.config.ts`, functions/, assets/ |
| SAK-003 | `sakuli-migration/SKILL.md:113` | Wait → page.waitForTimeout(ms) | api | corrected | conflicts with the authoring rule (no bespoke sleeps) → expect() on the awaited state, fixed wait only without an observable end |
| SAK-004 | `sakuli-migration/SKILL.md:121` | Popup → context().waitForEvent('page') | api | confirmed | @playwright/test 1.65.1 BrowserContext.waitForEvent('page') |
| SAK-005 | `sakuli-migration/SKILL.md:142` | Never hard-code pixel coordinates for regions | behaviour | corrected | contradicts check-cep-vision (FIRST_ROW rectangles) → presets, anchor-derived regions or measured rectangles with a comment |
| SAK-006 | `sakuli-migration/SKILL.md:154` | image-step.ts shows vision.clickByImage | example | corrected | the example uses typeByImage → link text says so |
| SAK-007 | `sakuli-migration/SKILL.md:92` | highlightLocator / highlightByImage restore Sakuli's highlighting | api | confirmed | index.d.ts:93, 95 |
| SAK-008 | `sakuli-migration/SKILL.md:150` | Translation table has 30+ mappings | behaviour | confirmed | 31 entries (grep '^###') |
| SAK-009 | `sakuli-migration/docs/translation-table.md:24` | _wait(ms) → page.waitForTimeout(ms) | api | corrected | → expect() on what the pause was for; fixed sleep only as a commented exception |
| SAK-010 | `sakuli-migration/docs/translation-table.md:33` | _pageIsStable → waitForLoadState('networkidle') | api | corrected | Playwright discourages networkidle → wait for the ready element or 'load' |
| SAK-011 | `sakuli-migration/docs/translation-table.md:79` | sleepMs(500).click() → waitForTimeout(500) + clickByImage | api | corrected | clickByImage already polls (waitForImage, index.js:847) → raise timeoutMs |
| SAK-012 | `sakuli-migration/docs/translation-table.md:93` | env.setSimilarity(0.7) → confidence 0.7 | option | corrected | different scores (index.js:12 combined gray/color) → do not carry the number over |
| SAK-013 | `sakuli-migration/docs/translation-table.md:283` | _exists → locator.isVisible() | api | confirmed | @playwright/test 1.65.1 Locator.isVisible |
| SAK-014 | `sakuli-migration/docs/cookie-consent.md:134` | Popup example uses page.click(selector) | api | corrected | legacy API → page.locator(...).click() |
| SAK-015 | `sakuli-migration/docs/project-structure.md:9` | Standard layout without playwright.config.ts | path | corrected | check_cep uses the config next to the test files (docs/writing-tests.md, discovery mode) → added |
| SAK-016 | `sakuli-migration/docs/project-structure.md:17` | variables/config.ts holds credentials | behaviour | corrected | credentials come from the environment (authoring skill, Credentials) → comment changed |
| SAK-017 | `sakuli-migration/docs/migration-rules.md:131` | Image steps highlight automatically; CEP_VISION_HIGHLIGHT_MS controls it | behaviour | confirmed | index.js:1113, 29 |
| SAK-018 | `sakuli-migration/docs/migration-rules.md:157` | Capture script link | path | confirmed | ../../check-cep-vision/examples/capture-templates.mjs exists |
| SAK-019 | `sakuli-migration/examples/complete-migration.ts:53` | complete-migration imports acceptCookies from ./functions | example | corrected | examples/functions/ did not exist → functions/index.ts holds the helper; green in test_skill_examples.py |
| SAK-020 | `sakuli-migration/examples/complete-migration.ts:60` | networkidle waits after navigation | api | corrected | removed; the next step's assertion waits |
| SAK-021 | `sakuli-migration/examples/cookie-handler.ts:38` | Consent helper searches region 'main' | option | corrected | the fixture banner (and typical banners) sit at the bottom, outside main (index.js:526) → 'footer'; vision path verified |
| SAK-022 | `sakuli-migration/examples/cookie-handler.ts:25` | cookie-handler.ts is the helper skeleton | example | corrected | helper moved to functions/index.ts; cookie-handler.ts is now a runnable test using it |
| SAK-023 | `sakuli-migration/examples/dom-step.ts:17` | dom-step snippet (top-level await, undefined page) | example | corrected | → runnable test against fixture/login.html; green |
| SAK-024 | `sakuli-migration/examples/fallback-step.ts:22` | fallback-step snippet (top-level await, undefined page) | example | corrected | → runnable test against fixture/wizard.html; both calls take the vision path |
| SAK-025 | `sakuli-migration/examples/image-step.ts:17` | image-step snippet (top-level await, undefined page) | example | corrected | → runnable test against fixture/contact.html; green |

## Perfdata on request (US2)

The new rule and the passages that follow it. Locations refer to the working
tree after US2.

| ID | Location | Claim | Kind | Outcome | Evidence |
|---|---|---|---|---|---|
| AUT-051 | `cep-test-authoring/SKILL.md:59` | Custom perfdata only for values requested in `## Values to Capture` or in the session; requested name in snake_case, own name stated when none given; each metric traced under `## Custom metrics` in VERIFICATION.md; suggestions not emitted; unreadable value fails, no placeholder; thresholds via `--warningx`/`--criticalx`; step durations automatic | behaviour | confirmed | reviewed by hand against contracts/skill-format.md "The perfdata rule" (all seven points + reason); test_skill_format.py `test_perfdata_rule_covers_*` green; `--warningx`/`--criticalx LABEL=RANGE` in docs/reference.md:49 |
| AUT-052 | `cep-test-authoring/SKILL.md` (ASSESS, AUTHOR, old "Perfdata emission") | Passages that told the session to emit every value / "emit the measurement" | behaviour | corrected | ASSESS and AUTHOR now point to the rule; the emission mechanics live once in references/tooling.md "Performance data" |
| AUT-053 | `cep-test-authoring/references/quality-checklist.md:17` | Item 5 "No unrequested perfdata: every custom metric traces to a request recorded in VERIFICATION.md"; ten items | behaviour | confirmed | test_quality_checklist_has_the_unrequested_perfdata_item green; SKILL.md "ten binary items" |
| AUT-054 | `cep-test-authoring/references/critic-prompt.md:50` | The critic fails an unrequested metric, a missing requested one and a placeholder; verdict format unchanged | behaviour | confirmed | JSON shape untouched; cep_authoring parses only `.verdict` (cep_authoring phase_critic); the orchestrator passes intent + test files, no VERIFICATION.md, so unattended runs accept only intent requests |
| AUT-055 | `cep-test-authoring/references/intent-template.ai:35` | `## Values to Capture`: one value per line, optional name, "(none)" when nothing, thresholds via `--warningx`/`--criticalx` | behaviour | confirmed | reviewed by hand; no code parses the template (grep intent-template in src/, tests/) |
| AUT-056 | `cep-test-authoring/examples/*/VERIFICATION.md` | Each example traces `available_balance` to its quoted `## Values to Capture` line | example | confirmed | test_worked_example_emits_only_requested_values green; test_skill_examples.py 14 passed |
| AUT-057 | `cep-test-authoring/references/tooling.md:92`, `SKILL.md:340` | VERIFICATION.md has six sections incl. Custom metrics | behaviour | corrected | was "five sections"; cep_authoring GATE checks only that the file exists (cep_authoring:316) |
| SAK-026 | `sakuli-migration/SKILL.md:108`, `docs/migration-rules.md:191`, `docs/translation-table.md:345` | `endOfStep(name, warn, crit)` → snake_case `test.step()`; warn/crit seconds → `--warningx`/`--criticalx name=<ms>`; no added values | behaviour | confirmed | step durations reported in ms under the step title (references/tooling.md "Performance data"); Sakuli v2 `endOfStep(name, warningTime, criticalTime)` in seconds; refers to the authoring rule instead of restating it |
| VIS-043 | `check-cep-vision/SKILL.md:221` | Vision calls emit no perfdata; the authoring rule decides | behaviour | confirmed | no `perfdata`/`annotations` in src/container/node_modules/check-cep-vision/index.js (grep) |

## Wording, quality bar and consistency (US4)

Reviews of the rewritten skills (T045–T048). Order, wording (FR-019) and the
quality bar (FR-030) are reviewed by hand; front matter, banned identifiers and
the 200-line limit are enforced by `tests/unit/test_skill_format.py`.

| ID | Location | Text | Kind | Outcome | Evidence |
|---|---|---|---|---|---|
| AUT-058 | `cep-test-authoring/SKILL.md` | Order workspace + golden rule → perfdata rule → workflow → quality gate → knowledge, then a "where to look" table; 200 lines (with the ASSESS rule of AUT-067) | behaviour | corrected | reviewed by hand; was 383 lines with workspace, reuse conventions and knowledge interleaved; test_skill_md_is_at_most_200_lines green |
| AUT-059 | `cep-test-authoring/SKILL.md` | Wording (FR-019): each instruction once, positive, with reason; no capitals for emphasis; no spec ids | behaviour | corrected | reviewed by hand; removed the repeated workspace/knowledge/credential rules and all `FR-`/`SC-`/`spec-003` ids (also in `references/quality-checklist.md`, whose "Ref" column is gone); test_no_spec_identifiers green |
| AUT-060 | `cep-test-authoring/SKILL.md` | Quality bar (FR-030): no backend-only tool names; explicit stop condition for unattended runs | behaviour | corrected | reviewed by hand; the critic is "a fresh, read-only reviewer" instead of a backend-specific agent; exploration names the image's `chrome-devtools` MCP server and the `playwright-cli` command (both in `ai-latest`: `ls /home/pwuser/node_modules/.bin`); "In an unattended run, stop after writing VERIFICATION.md" matches `cep_authoring:178` |
| AUT-061 | `cep-test-authoring/SKILL.md` | Front matter: `name`, `description` (what, when, when not), no keyword list | behaviour | corrected | test_front_matter_has_only_name_and_description, test_description_is_short_and_has_no_keyword_list green |
| VIS-044 | `check-cep-vision/SKILL.md` | Order when to use / not → quick start and import → core concepts → decision tree → anti-patterns → environment → where to look; 153 lines | behaviour | corrected | reviewed by hand; was 221 lines; the check-cep-helpers table moved to `docs/api-reference.md` (already documented there); quick start is `examples/basic-click.ts` instead of an invented site |
| VIS-045 | `check-cep-vision/SKILL.md`, `docs/template-guide.md:13`, `docs/troubleshooting.md:120` | Wording and quality bar: no "DO NOT"/"MUST" blocks; anti-patterns state the reason | behaviour | corrected | reviewed by hand; grep for capitalised MUST/NEVER/DO NOT in the skill finds none |
| VIS-046 | `check-cep-vision/SKILL.md` | Front matter without keyword list; description names when not to use it | behaviour | corrected | test_skill_format.py green |
| SAK-027 | `sakuli-migration/SKILL.md` | Order no-shortcut rule → when to use / not → workflow → migration rules (Rule 9: timings → step titles, no added values) → decision tree → definition of done → where to look | behaviour | corrected | reviewed by hand; the separate anti-pattern list repeated rules 1, 3, 3a and 4 and is folded into them; the quick start is `examples/image-step.ts` against the fixture |
| SAK-028 | `sakuli-migration/SKILL.md` | Wording and quality bar: no MUST/NOT/DO NOT blocks; refers to cep-test-authoring for workspace, credentials, perfdata and gate, and to check-cep-vision for the render baseline | behaviour | corrected | reviewed by hand |
| SAK-029 | `sakuli-migration/SKILL.md` | Front matter without keyword list | behaviour | corrected | test_skill_format.py green |
| AUT-062 | all three skills | Cross-skill consistency (FR-020): viewport 1280×720 | behaviour | confirmed | reviewed by hand; stated as the render baseline in `check-cep-vision/SKILL.md` and `docs/template-guide.md`; every other mention (authoring workflow, `sakuli-migration/docs/project-structure.md`, `docs/migration-rules.md`, vision docs) gives the same value |
| AUT-063 | all three skills | Cross-skill consistency: credentials from `process.env` / `.env`, no hardcoded fallback | behaviour | confirmed | reviewed by hand; stated once in `cep-test-authoring/SKILL.md` "Credentials"; sakuli-migration refers to it; `grep -rn "?? '" .agents/skills` finds only `textContent() ?? ''`, no credential fallback |
| AUT-064 | all three skills | Cross-skill consistency: snake_case step titles and the perfdata rule | behaviour | confirmed | rule stated in `cep-test-authoring/SKILL.md`; sakuli-migration Rule 9 and check-cep-vision "Environment" refer to it; test_perfdata_labels_and_step_titles_are_snake_case green for all three |
| AUT-065 | third-party skills in the image (`playwright-cli`, `playwright-skill`) | Conflicts with the project skills | behaviour | confirmed | reviewed by hand; not edited. `playwright-skill` writes standalone scripts to `os.tmpdir()` and its responsive example loops over several viewports (image: `playwright-skill/SKILL.md:47,134`); the authoring skill's workspace and 1280×720 rules take precedence for check_cep tests |
| AUT-066 | `.claude/skills/<name>` (local) | The three skills are discoverable by Claude Code in the repository (FR-029) | behaviour | confirmed | links `.claude/skills/<name> → ../../.agents/skills/<name>` created; Claude Code listed `cep-test-authoring`, `check-cep-vision`, `sakuli-migration` with the new descriptions in the session's skill list (2026-12-14); one-line setup in `docs/contributing.md` |
| AUT-067 | `cep-test-authoring/SKILL.md:98` (ASSESS) | An intent whose flow or success criteria contradict themselves or cannot be matched to the site gets no test: explain in `VERIFICATION.md`, propose a revised intent, stop; asserting the steps are absent is not a test; the unattended default applies only to open details | behaviour | corrected | the rewrite had dropped the explicit no-fabrication rule and said "unattended: choose the default"; the model then packaged a test for the golden `incoherent.ai` in 3/3 runs (results/after, score 0). With this text the first session refused (results/after-2 r1, checked in its VERIFICATION.md); the critic loop of the image led a later session back to a partial test, so all three runs timed out at score 1, as in the baseline |
