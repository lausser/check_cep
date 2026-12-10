# Writing Tests for check_cep

This handbook covers check_cep-specific topics for test authors:
folder conventions, the `check-cep-vision` visual matching API,
persistent template images, regions, click offsets, and choosing
between DOM and vision selectors.

**Prerequisite**: You have completed the [README.md](README.md) setup
(container image built, first test passing).  This handbook picks up
where the tutorial leaves off.

**Audience**: Test writers authoring Playwright test suites that run
inside check_cep's Podman container.  For general Playwright usage,
refer to the [Playwright documentation](https://playwright.dev/docs/intro).

---

## Where check_cep Reads and Writes

Every path check_cep uses is built from four inputs: the site root, the
host name (`--host-name`, `%h`), the service description
(`--service-description`, `%s`) and, optionally, `--test-artifact`.

**The site root** is `$OMD_ROOT` inside an OMD site. When `OMD_ROOT` is
unset or empty, it is the current directory, so a repository clone or any
plain folder works as a site. Relative paths on the command line also
resolve against the current directory.

**The service folder** `<site root>/etc/check_cep/tests/<host>/<service>/`
is the one place a test lives. The scheduled check runs it, and an
authoring session writes into it. No copy or deployment step sits in
between.

```
<site root>/
├── etc/check_cep/tests/
│   └── <host>/                       host folder
│       ├── KNOWLEDGE.md              site knowledge, shared by the host's services
│       └── <service>/                service folder = the test
│           ├── <service>.ai          intent (AI authoring)
│           ├── <service>.test.ts     the test
│           ├── playwright.config.ts
│           ├── VERIFICATION.md
│           ├── assets/               screenshots, reference images
│           └── functions/            helpers
└── var/
    ├── tmp/check_cep/<host>/<service>/   results: report, steps.json, packages
    ├── tmp/check_cep.<host>__<service>.pid
    └── log/check_cep.log
```

### What a run reads and writes

| | Scheduled check | `--authoring` session |
|---|---|---|
| Tests come from | `--test-artifact` layers (repeatable, directories or `.tgz`), merged in order into a per-run copy; default the service folder | the service folder itself, mounted read-write; or exactly **one** `--test-artifact` directory instead (no archives, not with `--test-dir`) |
| Inside the container | `/home/pwuser/tests` (a copy; the sources stay untouched) | `/home/pwuser/tests` = the service folder; the shell starts there |
| Results go to | `--result-dir`, default `<site root>/var/tmp/check_cep/%h/%s` (`%t` adds one folder per run) | the same results folder: progress, metrics, the package from `cep_package` |
| Site knowledge | — | a copy of `KNOWLEDGE.md` from the **parent** of the workspace, at `$CEP_KNOWLEDGE_FILE`; written back at the end |
| Scratch output | — | `/home/pwuser/scratch`, discarded with the container |
| PID file | `<site root>/var/tmp/check_cep.<host>__<service>.pid` | the same file, plus a second line `authoring` |

The two modes share the PID file on purpose. A scheduled check that starts
during a session ends `UNKNOWN - authoring in progress for <service> (PID N)`
instead of running a half-written test.

### The same service, three ways

**Inside an OMD site** (`OMD_ROOT=/omd/sites/prod`):

```bash
check_cep --host-name asfinag --service-description Login …
# tests:   /omd/sites/prod/etc/check_cep/tests/asfinag/Login
# results: /omd/sites/prod/var/tmp/check_cep/asfinag/Login
```

**From a repository clone**, without `OMD_ROOT`:

```bash
cd ~/git/check_cep
env -u OMD_ROOT src/check_cep --host-name asfinag --service-description Login …
# tests:   ./etc/check_cep/tests/asfinag/Login
# results: ./var/tmp/check_cep/asfinag/Login
```

**With an explicit `--test-artifact`**, for a folder outside the standard
tree, or layers in a scheduled check:

```bash
check_cep --host-name asfinag --service-description Login \
          --test-artifact /srv/cep/shared \
          --test-artifact /srv/cep/asfinag/Login.tgz …
# scheduled check: shared/ first, then the archive on top
# results: still <site root>/var/tmp/check_cep/asfinag/Login
```

In an authoring session, the single `--test-artifact` directory takes the
place of the service folder. Its parent folder supplies `KNOWLEDGE.md`.

`%h` and `%s` work in `--test-artifact`, `--test-dir` and `--result-dir`, so
one service definition in the monitoring configuration covers every
host/service pair.

---

## Folder Structure

Every check runs on one tree, the *check root*: check_cep merges all
`--test-artifact` layers, in order, into `/home/pwuser/tests` inside the
container (see
[README — Layers](README.md#layers)). The tree is a writable copy per run;
the sources stay untouched. check_cep then picks one of two run modes,
based on the merged tree as a whole.

### Project-root mode (recommended)

If the top of the merged tree contains a Playwright config
(`playwright.config.ts`, `.js`, `.mts`, `.mjs`, `.cts`, `.cjs` — first match
in that order), check_cep runs `npx playwright test --config <that file>`
from the top. Playwright decides what runs, exactly as on a developer
machine: `testDir`, `testMatch` (both `*.spec.ts` and `*.test.ts`), setup
projects and dependencies.

```
playwright.config.ts      # testDir: './tests'
tsconfig.json             # path aliases work, e.g. "@shared/*": ["shared/*"]
shared/
  login.ts
tests/
  auth.setup.ts           # setup project: writes playwright/.auth/user.json
  login.spec.ts
  checkout.spec.ts
```

In the container this tree sits at the check root, so the specs are at
`/home/pwuser/tests/tests/login.spec.ts`; the doubled `tests` is expected.

- **Setup projects with `storageState`** work: the tree is writable, so
  `playwright/.auth/user.json` can be written during the run.
- **One browser per check**: the config names exactly one specific browser
  that exists in the image (e.g. `browserName: 'chromium'`). Checking
  another browser is a separate test case with its own config and its own
  Naemon service. This differs from Playwright CI setups, which run every
  project in every browser: in monitoring, one check is one monitored
  behavior with one status, and a browser-specific failure must be visible
  as its own service.
- **Only image-provided packages** are available: `@playwright/test`,
  `check-cep-helpers`, `check-cep-vision`, `opencv-wasm`, `pngjs`. A
  `package.json` or `node_modules` in a layer is ignored; nothing is
  installed at run time.
- A config that selects no tests gives UNKNOWN (`Playwright configuration
  playwright.config.ts matched no tests`); a syntax error in a spec or the
  config is a test failure (CRITICAL).
- Perfdata labels: with several spec files, each label is prefixed with the
  file name without its suffix (`login.spec.ts` → `Login`); two files with
  the same name in different folders use their path (`sub/login.spec.ts` →
  `SubLogin`). Setup and teardown files keep their suffix in the
  label (`auth.setup.ts` → `Auth.setup.ts`), as in earlier releases.

#### A layered project

Split the same project into layers — one with the root config and support
code shared by many checks, one with the tests of this service:

```
layer 1 (shared)             layer 2 (service)
  playwright.config.ts         tests/
  tsconfig.json                  auth.setup.ts
  shared/login.ts                login.spec.ts
```

```bash
check_cep ... --test-artifact /omd/sites/x/etc/check_cep/layers/shared \
              --test-artifact /omd/sites/x/etc/check_cep/tests/%h/%s.tgz
```

### Discovery mode

Without a root config, check_cep looks for directories that contain
`*.test.ts` or `*.test.js` and runs Playwright in the first one, in
byte-wise path order (the top directory itself comes first). If other
directories also contain test files, a warning lists them —
`WARNING: test files also found in <dirs>; ignored`. It goes to the
container's stderr, so it is visible with `--debug` or in `--shell`, not in
the Nagios output. A `playwright.config.ts` next to the test files is used.
Two layouts are common:

#### Nested layout

Shared helpers at the top, test cases in subdirectories:

```
functions/          # Shared utility modules
  gateway-helper.ts
  index.ts
variables/          # Shared config and test data
  account.ts
  index.ts
EXT/E2E_MON_Checks/Supermarket/YBIYRI/etl/prod/
  be.test.ts
  playwright.config.ts
```

#### Flat layout

Each test case is self-contained with its own subdirectories. This is also
the layout of an AI-authored service folder (see
[AI-Assisted Test Authoring](#ai-assisted-test-authoring)), plus its intent
file `<TestName>.ai`, `VERIFICATION.md` and an optional `.env`:

```
MyTestCase/
  assets/               # Reference files: template PNGs for vision matching, documents
    login-btn.png
  functions/            # Case-specific helpers (or empty)
  variables/
    index.ts            # Test data
  pages/                # Local HTML fixtures (if applicable)
    form.html
  playwright.config.ts  # Render baseline config
  MyTestCase.test.ts    # Test entry point
  capture-templates.mjs # Standalone script to regenerate assets/
  README.md             # Inline guidance
```

### Discovery Rules

In discovery mode, `run.py` walks the merged tree looking for `*.test.ts`
(or `*.test.js`) files. It **skips** three directory names:

- `functions` — shared utility modules
- `variables` — configuration and test data
- `node_modules` — npm packages

Everything else is traversed.  The `assets/` and `pages/` directories
are not skipped but contain no test files, so they are ignored by
discovery. A merged tree without any test file gives UNKNOWN
(`no *.test.ts/*.test.js found after merging N layer(s)`).

### Secrets in tests

Read secrets from `process.env` and pass them with `--environ` (see
[README — Secrets](README.md#6-secrets-and---environ)):

```ts
const password = process.env.APP_PASSWORD;
if (!password) throw new Error('APP_PASSWORD not set (pass --environ APP_PASSWORD)');
await page.fill('#password', password);
```

Never put real secrets into a layer. For local development you may keep
values in a `.env` file next to the config; Node's built-in loader needs no
extra package and never overrides a variable that is already set, so
`--environ` always wins:

```ts
import { existsSync } from 'node:fs';
if (existsSync('.env')) process.loadEnvFile('.env'); // never overrides --environ
```

Prefer `--environ` over `.env` files in deployed layers. Avoid printing
secrets or typing them where traces, screenshots or videos record them:
masking (`***`) covers only the Nagios output.

---

## check-cep-vision API

> **Early stage — use with a grain of salt.**  The vision matching
> library works well in our integration tests and first customer
> deployments, but it is not yet battle-hardened.  Some pages or
> layouts may produce unreliable matches.  If vision matching does not
> work for your use case, don't fight it — use standard Playwright
> DOM locators instead, or use the hybrid functions (`clickByImageOr`,
> `typeByImageOr`) which fall back to DOM selectors automatically.
> We will not investigate individual vision matching failures at this
> point.

The `check-cep-vision` library provides image-based visual matching
for Playwright tests.  It is bundled in the container at
`/home/pwuser/node_modules/check-cep-vision`.

### Import

```typescript
import { vision } from 'check-cep-vision';
```

### Function Reference

#### Vision-Only (image-based interaction)

| Function | Description |
|----------|-------------|
| `vision.locateByImage(page, templatePath, options?)` | Locate a template on the page.  Returns `MatchResult`. |
| `vision.waitForImage(page, templatePath, options?)` | Poll until the template is found.  Returns `MatchResult`. |
| `vision.existsByImage(page, templatePath, options?)` | Check if a template exists.  Returns `boolean`. |
| `vision.clickByImage(page, templatePath, options?)` | Find and click a template.  Returns `ClickResult`. |
| `vision.typeByImage(page, templatePath, text, options?)` | Find, click, and type text.  Returns `ClickResult`. |

#### DOM Helpers (Playwright locator convenience)

| Function | Description |
|----------|-------------|
| `vision.clickFirstVisible(candidates)` | Click the first visible Playwright locator from the list. |
| `vision.fillFirstVisible(page, selectors, value, options?)` | Fill the first visible CSS selector from the list. |

Note: `clickFirstVisible` takes **Playwright locators** while
`fillFirstVisible` takes **CSS selector strings**.

#### Hybrid (vision-first with DOM fallback)

| Function | Description |
|----------|-------------|
| `vision.clickByImageOr(page, templatePath, candidates, options?)` | Try vision; fall back to `clickFirstVisible(candidates)`. Returns `StrategyResult`. |
| `vision.typeByImageOr(page, templatePath, text, selectors, options?)` | Try vision; fall back to `fillFirstVisible(page, selectors, text)`. Returns `StrategyResult`. |

Note: `clickByImageOr` takes **Playwright locators** for its fallback,
while `typeByImageOr` takes **CSS selector strings**.

#### Debug (visual feedback)

| Function | Description |
|----------|-------------|
| `vision.highlightByImage(page, templatePath, options?)` | Locate and highlight an image match without clicking. |
| `vision.highlightLocator(locator, options?)` | Draw a highlight overlay around a Playwright locator. |
| `vision.highlightFirstVisible(candidates, options?)` | Highlight the first visible locator from a list. |

### VisionOptions

```typescript
interface VisionOptions {
  region?: RegionPreset | RectRegion;  // Constrain search area
  confidence?: number;                  // Min score (default: 0.9)
  ambiguityGap?: number;               // Min gap between top matches (default: 0.03)
  timeoutMs?: number;                   // Poll timeout (default: 1200)
  pollMs?: number;                      // Poll interval (default: 100)
  clickOffset?: { x: number; y: number }; // Offset from match top-left
  debugDir?: string;                    // Write debug artifacts to this directory
  debugLabel?: string;                  // Label for debug artifacts
  scales?: number[];                    // Template scale factors (default: [0.97, 1.0, 1.03])
  fullPage?: boolean;                   // Screenshot full page (default: false)
  maxCandidates?: number;               // Max candidates to evaluate
  highlightMs?: number;                 // Highlight duration in ms
  highlightColor?: string;              // Highlight overlay color
}
```

### Return Types

- **`MatchResult`**: `{ found, reason, confidence, bestCandidate, secondCandidate, ... }`
- **`ClickResult`**: extends `MatchResult` with `{ clickPoint: { x, y } }`
- **`StrategyResult`**: `{ strategy: 'vision' | 'dom', result?: ClickResult }`

### Constants

Access defaults via `vision.constants`:

```typescript
vision.constants.DEFAULT_CONFIDENCE    // 0.9
vision.constants.DEFAULT_TIMEOUT_MS    // 1200
vision.constants.DEFAULT_POLL_MS       // 100
vision.constants.DEFAULT_AMBIGUITY_GAP // 0.03
vision.constants.DEFAULT_SCALES        // [0.97, 1.0, 1.03]
vision.constants.DEFAULT_SCORE_WEIGHTS // { gray: 0.45, color: 0.55 }
```

---

## Persistent Template Images

Template images are pre-captured PNGs stored in `assets/` and committed
to version control.  They serve as the visual "selectors" for
`check-cep-vision`.

### Creating Templates

Write a standalone `.mjs` capture script (not a Playwright test) that
opens the target page at the render baseline and screenshots each
interactive element:

```javascript
// capture-templates.mjs — run with: node capture-templates.mjs
import { chromium } from 'playwright';
import * as path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const assetDir = path.join(__dirname, 'assets');
const pageUrl = 'file://' + path.join(__dirname, 'pages/form.html');

const browser = await chromium.launch();
const page = await browser.newPage({
  viewport: { width: 1280, height: 720 },
  deviceScaleFactor: 1,
});
await page.goto(pageUrl);
await page.evaluate(() => document.fonts.ready);

await page.locator('#row-name').screenshot({
  path: path.join(assetDir, 'name-row.png'),
  animations: 'disabled',
});
await browser.close();
```

Run this inside the container to ensure container fonts are used:

```bash
podman run --rm \
  --volume ./tests/fixtures/MyTestCase:/home/pwuser/tests:rw,z \
  check_cep:test \
  node /home/pwuser/tests/capture-templates.mjs
```

### The `functions/` Helper Pattern

Each fixture exports shared utilities from `functions/index.ts`:

```typescript
// functions/index.ts
import * as path from 'node:path';

export const asset = (name: string) => path.resolve(`assets/${name}`);
export const FORM_URL = 'file://' + path.resolve('pages/form.html');
export const INPUT_OFFSET = { x: 300, y: 21 };
```

Test files import from `./functions`:

```typescript
import { asset, FORM_URL, INPUT_OFFSET } from './functions';

await vision.clickByImage(page, asset('submit-btn.png'), { region: 'main' });
```

The `functions/` directory is excluded from run.py's test discovery, so
helpers there never run as test files.

### Render Baseline

All templates must be captured under the same render baseline:

| Setting | Value |
|---------|-------|
| Viewport | 1280 x 720 |
| deviceScaleFactor | 1 |
| Fonts | Container defaults (Arial, sans-serif) |
| Animations | Disabled |

### Why Commit Templates

Persistent templates ensure reproducibility.  Unlike the synthetic test
fixtures (which capture templates dynamically at test time), example
fixtures commit their templates so that:

1. The test is deterministic across runs
2. Template quality can be reviewed in PRs
3. No runtime capture overhead

---

## Template Best Practices

### What Makes a Good Template

- **Include labels when they disambiguate**: A bare text input looks
  identical to every other bare text input.  Capturing the full field
  row (label + input together) makes each template visually unique.

- **Use field-row templates, not bare inputs**: `#row-name` (label +
  input) is better than `#name-input` (just the input).

- **Avoid too much background**: Templates with large areas of page
  background may match at multiple locations.  Keep templates tight
  around the target element.

- **Capture interactive elements in their default state**: Empty inputs,
  unhovered buttons, unchecked checkboxes.

### Common Pitfalls

- **Wrong scale**: If templates were captured at a different
  `deviceScaleFactor`, matching will fail or score poorly.  Always use
  `deviceScaleFactor: 1`.

- **Non-container fonts**: Capturing on the host with different fonts
  produces templates that don't match inside the container.  Always
  capture inside the container.

- **Too-generic templates**: A plain gray rectangle will match
  everywhere.  Include distinguishing text or icons.

- **Placeholder text in inputs**: If you capture a template with
  placeholder text visible, it won't match when the field is filled (or
  vice versa).  Capture in the state your test expects to find.

### Verifying Template Quality

View the PNGs in your file manager or image viewer.  Each template
should clearly show the target element with enough context to be
unique on the page.  Run the test — if vision matching succeeds,
the template is good.

---

## Regions and Click Offsets

### Region Presets

Named presets divide the viewport into logical areas:

| Preset | Area |
|--------|------|
| `'header'` | Top strip of the viewport |
| `'main'` | Center area |
| `'footer'` | Bottom strip |
| `'left'` | Left half |
| `'right'` | Right half |
| `'topLeft'` | Top-left quadrant |
| `'topRight'` | Top-right quadrant |

### Explicit RectRegion

For precise control, pass pixel coordinates:

```typescript
const RIGHT_PANEL = { x: 740, y: 230, width: 530, height: 65 };

await vision.clickByImage(page, asset('delete-btn.png'), {
  region: RIGHT_PANEL,
});
```

Derive coordinates from the element's bounding box at the render
baseline (1280x720).  Add a small margin (5-10 px) for robustness.

### When to Use Regions

- **Always on busy pages**: Multiple similar elements trigger ambiguity
  rejection.  Regions narrow the search to the intended area.
- **For speed**: Smaller search areas are faster to scan.
- **As a best practice**: Even on simple pages, `region: 'main'`
  documents intent and avoids accidental matches in headers/footers.

### Click Offsets

By default, `clickByImage` and `typeByImage` click the center of the
matched bounding box.  When the template includes a label alongside the
input, the center falls on the label — not where you want to type.

Use `clickOffset` to shift the click point:

```typescript
// Field-row template is 424×42 px.  Label takes ~110 px on the left.
// Offset { x: 300, y: 21 } places the click in the input area.
await vision.typeByImage(page, asset('name-row.png'), 'Alice', {
  region: 'main',
  clickOffset: { x: 300, y: 21 },
});
```

The offset is relative to the **top-left corner** of the match bounding
box.  Without an offset, the click lands at the center.

---

## Advanced Tips for Tricky Realistic Fixtures

The strongest recent fixtures in this repository are not "clean demo pages"
but intentionally crowded, repetitive, realistic-looking layouts.  This is
where `check-cep-vision` becomes genuinely useful: not because it can solve
arbitrary chaos, but because it can handle **hard-but-fair** visual problems
when the fixture author designs the page and the test together.

### The Right Goal

When you write a tricky local fixture, do **not** aim for magical success on a
messy page.  Aim for this pattern instead:

1. A broad search is **supposed** to be ambiguous or unsafe.
2. The test proves that ambiguity explicitly.
3. The test applies a guided strategy such as narrowing the region or using an
   anchor image first.
4. The correct target is found.
5. The page state proves that the right element changed and the wrong similar
   element did not.

This is much more valuable than a toy page where every visual target is unique.

### Good Realistic Stressors

Use these on local deterministic fixtures:

- repeated cards with near-identical controls,
- multiple visually similar product or article previews,
- colorful promo chips and layout noise,
- mixed categories that make the page feel real,
- sticky sidebars or dense content blocks,
- small crops that are intentionally too weak for full-page search.

Avoid these in the green-path regression lane:

- uncontrolled live websites,
- randomized ads,
- arbitrary animation drift,
- severe occlusion,
- personalization,
- scenarios that would require OCR or redesign tolerance.

### Pattern 1: Assert Ambiguity First

On crowded pages, a broad search should often be tested like this:

```typescript
const result = await vision.locateByImage(page, asset('preview.png'), {
  fullPage: true,
  confidence: 0.55,
});

expect(result.found).toBe(false);
expect(result.reason).toContain('ambig');
```

This is not a failure of the fixture.  It is the point of the fixture.

### Pattern 2: Tighten the Region Repeatedly

The most reliable success path on realistic pages is usually:

- broad search to learn that the template is ambiguous,
- narrow to the target card,
- if still too broad, narrow again to the exact preview or sub-panel,
- then click inside that small region.

Example:

```typescript
const previewBox = await page.locator(TARGET_TILE_ID + ' .preview').boundingBox();

const targetRegion = {
  x: Math.floor(previewBox!.x - 8),
  y: Math.floor(previewBox!.y - 8),
  width: Math.ceil(previewBox!.width + 16),
  height: Math.ceil(previewBox!.height + 16),
};

await vision.clickByImage(page, asset('dryer-ambiguous-crop.png'), {
  region: targetRegion,
  confidence: 0.56,
  ambiguityGap: 0.05,
  clickOffset: { x: 30, y: 30 },
});
```

Important lesson: sometimes the target **card** is still too broad.  The right
region is the exact **preview box** plus a small padding margin.

### Pattern 3: Use a Unique Anchor First, Then the Real Target

Sometimes the final target image is too weak to use globally, but a nearby
badge or label is unique.  In that case:

1. find the unique anchor globally,
2. derive a follow-up region from the anchor's `bestCandidate`,
3. search for the real target image only inside that region.

Example:

```typescript
const anchor = await vision.locateByImage(page, asset('night-sale-badge.png'), {
  fullPage: true,
  confidence: 0.9,
});

const candidate = anchor.bestCandidate!;
await page.evaluate((scrollY) => window.scrollTo(0, Math.max(0, scrollY)), candidate.y - 40);
await page.waitForTimeout(100);

const viewportAnchorY = await page.evaluate((pageY) => pageY - window.scrollY, candidate.y);
const stagedRegion = {
  x: Math.max(0, Math.floor(candidate.x - 20)),
  y: Math.max(0, Math.floor(viewportAnchorY - 10)),
  width: Math.ceil(candidate.width + 220),
  height: Math.ceil(candidate.height + 210),
};

await vision.clickByImage(page, asset('aurora-preview.png'), {
  region: stagedRegion,
  confidence: 0.83,
  clickOffset: { x: 48, y: 48 },
});
```

This staged pattern is ideal for realistic marketplaces, article cards, and
other repeated layouts where a single weak crop cannot safely identify the
correct item on its own.

### Similar Photos: What Actually Works

When two real photos are visually similar, the wrong instinct is to keep making
the template bigger until one item becomes unique.  That defeats the point of
the scenario.

What works better:

- crop a **smaller but still meaningful** region from the target photo,
- use that crop to prove full-page ambiguity,
- then scope the match to the intended card or preview region.

In other words: if the website really contains two similar products, let the
template stay weak enough to reflect that reality, and solve the problem with
guidance rather than with a deceptively over-specific crop.

### Tune With Evidence, Not Guessing

When a match behaves badly, inspect the raw result before changing the test:

- `result.reason`
- `result.bestCandidate?.combinedScore`
- `result.secondCandidate?.combinedScore`

Interpretation guide:

- `found` when you expected `ambiguous` -> template is too exact or too large
- `not-found` in a narrow region -> template is weak, confidence is too high,
  or the region is too tight
- `ambiguous` in a supposedly narrow region -> the region is still too broad

Do not tune blindly.  Use direct `locateByImage()` probes until the behavior is
understood.

### `fullPage` and `region` Cannot Be Combined

This is an easy mistake to make when refactoring a broad search into a guided
search.

Do **not** pass both:

- `fullPage: true`
- `region: {...}`

Use `fullPage: true` only for broad discovery.  Use `region` only for guided
matching.

### Be Careful with Coordinates After Scrolling

If a full-page match returns a `bestCandidate`, those coordinates are page
coordinates.  If you scroll and then derive a new region for a follow-up
operation, convert carefully.  A region that was correct before scrolling may be
wrong afterward if you treat page coordinates as viewport coordinates.

If the result becomes mysteriously `not-found` after scroll, inspect the region
math first.

### Use Debug Artifacts on Hard Matches

For realistic fixtures, add debug artifacts to the tricky calls:

```typescript
await vision.clickByImage(page, asset('preview.png'), {
  region: targetRegion,
  debugDir: '/home/pwuser/results/debug',
  debugLabel: 'preview-match',
});
```

This is especially useful when:

- you are tuning thresholds,
- you are checking whether the region clipped too much,
- you are debugging ambiguous matches,
- you are comparing two very similar photo-based targets.

### Assert Behavior, Not Only Match Success

Never stop at "the image matched."  On realistic pages, the wrong nearby item
may also be clickable.

Always assert the actual outcome, for example:

- `body` attribute changed to the intended item id,
- target tile gained `data-opened="true"`,
- target status text changed,
- distractor tile did **not** change,
- detail panel shows the correct title.

This is what turns a visual match into a trustworthy end-to-end test.

### Recommended Structure for a Hard Fixture

For realistic vision fixtures, this three-test pattern works well:

1. **Page-shape sanity test**
   - counts tiles, cards, promo chips, or repeated groups
2. **Broad ambiguity test**
   - proves the small crop is unsafe globally
3. **Guided success test**
   - narrows the search and proves the correct element changed state

That structure makes debugging much easier than a single giant test.

### Capture Templates Inside the Container

This matters even more for tricky pages than for simple ones.  Small rendering
differences are enough to turn a weak crop from "ambiguous" into "not-found" or
from "usable" into "too exact".  Always capture templates in the container with
the same viewport and DPR as the fixture tests.

### Worked Examples for These Patterns

- `tests/fixtures/tc_marketplace_preview_tile/` - broad ambiguity on a small
  preview crop, then region-guided success on a noisy synthetic marketplace
- `tests/fixtures/tc_marketplace_anchor_then_target/` - unique anchor first,
  then target-image matching inside an anchor-derived region
- `tests/fixtures/tc_marketplace_real_photo_pair/` - two similar real photos,
  a deliberately ambiguous crop, and preview-scoped recovery

---

## Selector Strategy Guide

### When to Use DOM Selectors (Default Choice)

DOM selectors are the **recommended default**.  They are fast, reliable,
and benefit from Playwright's built-in auto-waiting:

- The page has stable `id` attributes or `data-testid` markers
- You don't need to verify visual appearance
- Speed matters (DOM selectors are faster than vision matching)

```typescript
await page.locator('#name-input').fill('Alice');
await page.locator('#submit-btn').click();
```

### When to Use Vision Selectors (Experimental)

Vision-only selectors can work but are less predictable.  Consider them
only when DOM selectors are truly not an option:

- The DOM structure is unstable or generated dynamically
- You need to verify that elements are visually present and correct
- You're migrating from Sakuli (which was image-based)
- The page lacks stable selectors

```typescript
await vision.typeByImage(page, asset('name-row.png'), 'Alice', {
  region: 'main',
  clickOffset: { x: 300, y: 21 },
});
```

### When to Use Hybrid Selectors (Recommended If You Want Vision)

If you want the visual verification that vision provides but cannot
afford flaky tests, **always use the hybrid functions**.  They try
vision first and fall back to DOM selectors automatically:

- Visual verification when it works, DOM reliability when it doesn't
- No test failures due to vision quirks — the fallback catches them

```typescript
// typeByImageOr: vision first, CSS selector fallback
await vision.typeByImageOr(
  page,
  asset('name-row.png'),
  'Alice',
  ['#name-input', 'input[name="name"]'],  // CSS selector strings
  { region: 'main', clickOffset: { x: 300, y: 21 } },
);

// clickByImageOr: vision first, Playwright locator fallback
await vision.clickByImageOr(
  page,
  asset('submit-btn.png'),
  [page.locator('#submit-btn')],  // Playwright locators
  { region: 'main' },
);
```

### Checking Which Strategy Was Used

Hybrid methods return a `StrategyResult`:

```typescript
const result = await vision.typeByImageOr(page, template, text, selectors);
console.log(result.strategy);  // 'vision' or 'dom'
```

The form fixture (`tc_vision_example_form`) demonstrates all three
strategies side by side on the same page with the same assertions.

---

## Structuring Tests with `test.step()`

### Why Steps Matter

check_cep automatically extracts performance data from Playwright's
`steps.json` output.  When you group actions inside `test.step()`,
each step's duration becomes a separate Nagios performance metric.
This gives your monitoring system per-step timing data without any
extra code.

### Example

```typescript
import { test, expect } from '@playwright/test';

test('checkout flow', async ({ page }) => {
  await test.step('open product page', async () => {
    await page.goto('https://shop.example.com/product/42');
    await expect(page.getByRole('heading', { name: /Widget/ })).toBeVisible();
  });

  await test.step('add to cart', async () => {
    await page.getByRole('button', { name: 'Add to cart' }).click();
    await expect(page.getByText('Added')).toBeVisible();
  });

  await test.step('complete checkout', async () => {
    await page.getByRole('link', { name: 'Checkout' }).click();
    await page.getByLabel('Email').fill('test@example.com');
    await page.getByRole('button', { name: 'Pay' }).click();
    await expect(page.getByText('Thank you')).toBeVisible();
  });
});
```

### What You Get in Nagios

The above test produces performance data like:

```
'TestDuration'=4523ms 'OpenProductPage'=1200ms 'AddToCart'=823ms 'CompleteCheckout'=2500ms 'duration'=7s
```

Each `test.step()` title is converted to CamelCase and reported with
its duration in milliseconds.  The overall test duration and
wall-clock time are always included.

### Best Practices

- **Name steps after business actions**, not technical details:
  `'submit order'` rather than `'click button and wait for response'`.
- **Keep steps coarse-grained** — one step per logical user action.
  Too many fine-grained steps create noisy perfdata.
- **Steps can be nested** — inner steps appear as separate metrics too,
  so use nesting sparingly.
- **Step names become metric labels** — keep them short and stable.
  Renaming a step changes the metric name, which breaks dashboards.

---

## Running and Debugging Tests

### How Tests Execute

```
check_cep (host) → Podman container → run.py → npx playwright test
```

The host-side `check_cep` plugin copies your test directory into the
container, `run.py` discovers `*.test.ts` files, and Playwright runs
them.  Results are written to the results directory.

### Quick Local Run

```bash
make test-local
```

Or run a specific fixture:

```bash
pytest tests/integration/test_modes.py -k "tc_vision_example_form and local" -v
```

### Interactive Development

Use `--headed --shell` for live debugging.  See [README.md, section 8](README.md)
for headed mode setup and usage.

### Recording Tests with Codegen

The fastest way to start a new test is to record your interactions.
Playwright's **codegen** tool watches what you do in the browser and
generates the corresponding test code in real time.

Inside a `--headed --shell` container session, run:

```bash
cep_codegen https://example.com
```

Or equivalently:

```bash
npx playwright codegen https://example.com
```

Two windows appear on your desktop:

1. **The browser** — navigate and interact with the target site as a
   normal user would.
2. **The Playwright Inspector** — shows the generated code as you click,
   type, and navigate.  Use the toolbar to:
   - **Record** — start/stop recording interactions
   - **Pick locator** — hover over elements to see Playwright's
     suggested selector
   - **Assert visibility / text / value** — add assertions without
     writing code

When you're done, copy the generated code from the Inspector into your
`*.test.ts` file.  The output is standard Playwright — wrap it in a
`test()` block, adjust selectors if needed, and you have a working test.

**Tip**: Codegen is especially useful for navigating complex forms,
cookie consent dialogs, and multi-step wizards where figuring out the
right selectors by hand would be tedious.  Record the flow first, then
refine the selectors and add assertions.

### Chrome Flags Are Handled Automatically

The container wraps the Chromium binary to inject GPU-disable flags
(software rendering) and Wayland display forwarding.  This means:

- **You don't need GPU flags in `playwright.config.ts`** — the container
  forces `--disable-gpu --use-gl=swiftshader` and related flags at the
  binary level, before Playwright even launches.
- **Wayland/X11 just works** — the wrapper detects `WAYLAND_DISPLAY`
  and injects `--ozone-platform=wayland` automatically.
- **Every Playwright command benefits** — `test`, `test --headed`,
  `codegen`, and manual Node.js scripts all go through the same wrapper.

A minimal `playwright.config.ts` is sufficient:

```typescript
import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: '.',
  timeout: 30000,
  use: {
    headless: true,
    viewport: { width: 1280, height: 720 },
    deviceScaleFactor: 1,
  },
  projects: [
    { name: 'chromium', use: { browserName: 'chromium' } },
  ],
});
```

No `launchOptions.args` needed — the container handles it.

### Viewport Size for Headed Mode

When running tests in headed mode (visible browser on your desktop),
consider enlarging the viewport beyond the default 1280x720.  A larger
viewport (e.g. 1920x1080) ensures that interactive elements are not
clipped or pushed off-screen, which can cause image matching and click
actions to miss their targets.

Set the viewport in the test file using `test.use()`, not in
`playwright.config.ts`, so the config stays reusable:

```typescript
const VIEWPORT = { width: 1920, height: 1080 };
test.use({ viewport: VIEWPORT });
```

This is especially important for forms and multi-step wizards where
buttons like "Weiter" or "Senden" may sit below the fold at smaller
viewports.

### Spectate Mode

Run the integration tests with a visible browser on your desktop.  The
browser slows down so a human spectator can follow the actions:

```bash
CEP_SPECTATE=1 pytest tests/integration/test_modes.py -k "vision_example and local" -v
```

Spectate mode injects `--headed`, enables `CEP_SLOW_MO` (default 400 ms
between each browser action), and sets `CEP_VISION_HIGHLIGHT_MS`
(default 2000 ms highlight overlay on vision matches).  Timeouts are
automatically bumped so slow actions don't cause failures.

Tune the speed with environment variables:

| Variable | Default | Effect |
|----------|---------|--------|
| `CEP_SPECTATE` | (unset) | Enable spectate mode when set to any non-empty value |
| `CEP_SLOW_MO` | `400` | Milliseconds delay before each browser action |
| `CEP_VISION_HIGHLIGHT_MS` | `2000` | Duration of the vision match highlight overlay |
| `CEP_VNC` | (unset) | VNC fallback — required on Wayland when running vision tests (see below) |

Example — faster pace:

```bash
CEP_SPECTATE=1 CEP_SLOW_MO=150 CEP_VISION_HIGHLIGHT_MS=800 \
  pytest tests/integration/test_modes.py -k "vision_example and local" -v
```

#### Spectate Mode on Wayland with Vision Tests (`CEP_VNC=1`)

**Problem**: On a Wayland desktop, `CEP_SPECTATE=1` forwards the Wayland compositor
socket into the container. Chromium then uses its `--ozone-platform=wayland`
compositing pipeline, which produces slightly different pixel values in CDP
screenshots (`page.screenshot()`) compared to headless mode. Vision tests use
reference images captured headlessly, so the pixel difference causes failures even
though the test logic is correct.

**Solution**: Add `CEP_VNC=1`. This injects `--vnc`, which makes the container start
an internal Xtigervnc server instead of forwarding the Wayland socket. Chromium
connects to the Xtigervnc X11 display and uses the X11 rendering path, whose CDP
screenshot pixel values match the headless baseline. The test passes, and the
browser is visible via a VNC viewer.

```bash
# Wayland + vision tests: use CEP_VNC=1
CEP_SPECTATE=1 CEP_VNC=1 pytest tests/integration/test_modes.py -k "vision_example and local" -v
```

When `CEP_VNC=1` is active, `check_cep` prints the connect command to stderr:

```
VNC: connect with:  vncviewer SecurityTypes=None 127.0.0.1::5900
```

Open a second terminal and run that command before the container's Xtigervnc server
starts accepting connections (~4 seconds after the container starts). The VNC viewer
may prompt to reconnect once.

**When is `CEP_VNC=1` needed?**

| Desktop | Has vision tests | Use |
|---------|-----------------|-----|
| Wayland (Fedora, Ubuntu 22.04+, KDE 6) | Yes | `CEP_SPECTATE=1 CEP_VNC=1` |
| Wayland | No | `CEP_SPECTATE=1` |
| X11 | Yes or No | `CEP_SPECTATE=1` |

If you are not sure which display server you are running: `echo $WAYLAND_DISPLAY`
returns a non-empty value (e.g. `wayland-0`) on Wayland.

**Host requirement**: `vncviewer` must be installed on the host machine.
On Fedora: `dnf install tigervnc`. On Debian/Ubuntu: `apt install tigervnc-viewer`.

### Debug Artifacts

Pass `debugDir` to write diagnostic files for each vision operation:

```typescript
await vision.clickByImage(page, asset('btn.png'), {
  region: 'main',
  debugDir: '/home/pwuser/results/debug',
  debugLabel: 'submit-click',
});
```

This writes to the debug directory:

| File | Contents |
|------|----------|
| `*-region.png` | The search region cropped from the screenshot |
| `*-annotated.png` | The screenshot with match boxes drawn |
| `*-meta.json` | Match scores, candidate positions, configuration |

Use these to diagnose why a match failed:
- Low score → template may not match the current rendering
- Ambiguity → multiple candidates with close scores (narrow the region)
- No candidates → template not visible in the search area

---

## Visual Narration for Headed Demos

When running tests in headed mode (visible browser), you may want visual
highlighting to narrate what the test is doing. This is useful for:
- Demo presentations
- Debugging alongside a human spectator
- Recording test execution videos

### The Pattern: Playwright Finds, CEP Highlights

Use Playwright's robust locators to find elements, then use
`vision.highlightLocator()` to draw a visible overlay:

```typescript
// 1. Playwright finds the element (auto-waits, stable)
await expect(page.getByRole('heading', { name: /Welcome/i })).toBeVisible();

// 2. CEP highlights it for human spectators
await vision.highlightLocator(page.getByRole('heading', { name: /Welcome/i }));
```

### Why vision.highlightLocator() Instead of Playwright's .highlight()?

Playwright 1.58+ has a built-in `.highlight()` method on locators, but
`vision.highlightLocator()` is preferred for demos because:

| Feature | Playwright `.highlight()` | `vision.highlightLocator()` |
|--------|--------------------------|----------------------------|
| Duration | ~2 seconds (brief) | Configurable (default 2.2s via `CEP_VISION_HIGHLIGHT_MS`) |
| Colors | Default only | Customizable (`highlightColor`, `highlightFillColor`) |
| Use case | Quick debugging | Demo/visual narration |

### Customizing Highlights

Pass options to customize highlight appearance:

```typescript
await vision.highlightLocator(page.getByRole('link', { name: /Submit/i }), {
  highlightMs: 1500,              // Duration in ms
  highlightColor: '#ff0000',       // Border color
  highlightFillColor: 'rgba(255, 0, 0, 0.1)', // Fill color
});
```

### Environment Variables

Control highlight duration globally:

```bash
# Set highlight to 3 seconds
CEP_VISION_HIGHLIGHT_MS=3000 python3 src/check_cep ...
```

### Anti-Pattern: Convenience Helpers That Skip Auto-Waiting

Avoid helpers that bypass Playwright's built-in auto-waiting:

```typescript
// BAD: clickFirstVisible doesn't auto-wait for elements
await vision.clickFirstVisible([locator1, locator2]);  // May fail intermittently

// GOOD: Pure Playwright click auto-waits for visibility + stability
await page.getByRole('button', { name: /Submit/i }).click();
```

The `vision.clickFirstVisible()` and `vision.highlightFirstVisible()`
convenience helpers are useful for migration from Sakuli, but they don't
have Playwright's auto-waiting behavior. For stable tests, prefer
pure Playwright locators.

---

## Lightpanda Browser (Experimental)

> **Work in progress — no guarantees.**  Lightpanda is an alternative
> headless browser engine that promises 9x less memory and 11x faster
> execution than Chromium for DOM-only workloads.  CDP compatibility is
> still incomplete, so it only works for really simple web pages today.
> If it doesn't work for your test, use Chromium (the default).
>
> The container ships Lightpanda **1.0.5** (native binary, pinned in
> `src/container/Dockerfile`). The capability notes below were verified on
> 0.3.4; on 1.0.2 and again on 1.0.5 the integration lane (navigation/DOM
> queries, failure, timeout and syntax verdicts) passes unchanged.
> `tc_pass` is still an expected failure on 1.0.5.

### What Works

Single navigation + read-only DOM queries, and the failure/timeout verdict
paths (a failing assertion or a timeout produces the same Nagios verdict as
Chromium):

```typescript
test('simple page check', async ({ page }) => {
  await page.goto('https://example.com');
  await expect(page.locator('h1')).toContainText('Example Domain');
  await expect(page.locator('p').first()).toContainText('documentation examples');
});
```

Integration coverage (see `FIXTURES_LIGHTPANDA` in
`tests/integration/test_modes.py`): a passing read-only check (`tc_lp_pass`),
a syntax-error check (`tc_syntax`), a failing-assertion check (`tc_fail`), and
a timeout check (`tc_timeout` → `CRITICAL - ... timed out` within its limit).

### What Now Works on 0.3.4 (that didn't before)

- **Text input fills.** `page.locator('#text').fill('hello')` writes the DOM
  value on 0.3.4 (confirmed via `page.evaluate`) — the old 0.2.6 "`fill()`
  crashes" note is obsolete for text/password fields.
- **Clicks work on simple/static pages.** A plain `locator.click()` that
  navigates works on a lightweight page — e.g. clicking the link on
  `example.com` navigates. This matches the official `lightpanda-io/demo`, whose
  Playwright example clicks `getByText('Campfire Commerce')` on its own static
  demo site.

### What Does NOT Work Reliably

Verified against **0.3.4** (spec 018), cross-checked against the Lightpanda
changelog and demo:

- **`locator.click()` HANGS on complex / JS-heavy pages.** On a real app page
  (e.g. `practice.expandtesting.com`) the element is *found* (count = 1) but
  Playwright's click actionability handshake never completes and the action
  times out. Simple pages click fine; heavy framework pages do not — this is why
  `tc_pass` and `tc_register_pass` stay Chromium-only. If your interactive check
  targets a heavy web app, keep it on Chromium.
- `page.locator(sel).fill(text)` on `<input type=number>` / `<input type=date>`
  — throws `InvalidStateError` (text-selection semantics). Plain text/password
  inputs are fine; these specific field types are not.
- `getByText(...)` / `expect(locator).toHaveValue(...)` — matcher results are
  unreliable on some pages (e.g. `getByText('More information')` matched 0 on
  `example.com` even though the link exists). Prefer CSS/id locators and assert
  against the page's own visible output.
- `page.goto()` a second time (multi-page flow)
- Vision matching (no rendering engine — permanent Chromium-only boundary)
- Headed mode (headless only)

A check the engine cannot handle still returns a verdict **within its time
limit** (a clear `CRITICAL`, no indefinite hang), so it never wedges monitoring.

> **Bottom line:** Lightpanda 0.3.4 genuinely improved — text fill and
> simple-page clicks work — but interactive checks against heavy web apps still
> hang on click actionability. Use Lightpanda for lightweight/static targets and
> read-mostly checks; keep heavy-app interaction on Chromium.

### Running with Lightpanda

```bash
python3 src/check_cep ... --browser lightpanda
```

No changes to your test files are needed — a monkey-patch redirects
Playwright's `chromium.launch()` to Lightpanda's CDP endpoint
transparently.

### Why This Matters

Should Lightpanda's CDP support mature, it could dramatically reduce
the resource footprint of check_cep monitoring.  A Chromium container
needs ~500 MB RAM; Lightpanda targets ~50 MB for the same DOM workload.
For monitoring setups running dozens of browser checks, this would be
a significant improvement.

For technical details, see
[docs/lessons-learned/005-lightpanda-browser.md](docs/lessons-learned/005-lightpanda-browser.md).

---

## Worked Examples

Three example fixtures demonstrate different aspects of the vision API.
Each includes a README.md with detailed guidance.

### tc_vision_example_form

**Path**: `tests/fixtures/tc_vision_example_form/`

Multi-field contact form with three test strategies side by side (vision,
DOM, hybrid).  Demonstrates persistent field-row templates, click
offsets for label+input rows, and the `functions/` helper pattern
(`asset()`, `FORM_URL`, `INPUT_OFFSET`, `assertFormFilled()`).
Best starting point for understanding the three selector approaches.

See [tc_vision_example_form/README.md](tests/fixtures/tc_vision_example_form/README.md).

### tc_vision_example_console

**Path**: `tests/fixtures/tc_vision_example_console/`

Dense admin dashboard with six identical "Delete job" buttons.
Demonstrates ambiguity rejection on a broad search and region-guided
resolution by narrowing to a specific row.  The region-scoped test
includes `debugDir` / `debugLabel` to write diagnostic artifacts.
Best example for understanding `RectRegion` and debug output.

See [tc_vision_example_console/README.md](tests/fixtures/tc_vision_example_console/README.md).

### tc_vision_example_login

**Path**: `tests/fixtures/tc_vision_example_login/`

Realistic login flow on a visually busy page with navbar, hero banner,
feature cards, social login buttons, and the primary CTA.  Two tests:
vision-only (with `debugDir` on the username field) and hybrid
(`typeByImageOr` / `clickByImageOr`).  Demonstrates that template
design (CTA is visually distinct from social buttons) eliminates
ambiguity without explicit regions.

See [tc_vision_example_login/README.md](tests/fixtures/tc_vision_example_login/README.md).

## AI-Assisted Test Authoring

An AI-assisted **authoring** workflow turns a plain-language description of a
check into a deterministic Playwright test — no hand-written test code. A
non-technical user describes what the check should do in an **intent file**
(`*.ai`); a monitoring admin runs a supervised authoring session in the `ai`
container image that explores the site and writes the test. The session
works directly in the **service folder** `etc/check_cep/tests/<host>/<service>/`
— the folder the scheduled check runs from — so there is no packaging or
deploy step. The check then runs on schedule like any other — **with no AI
involved at run time**.

```
etc/check_cep/tests/<host>/
├── KNOWLEDGE.md              site knowledge, shared by all services of the host
└── <service>/                service folder = authoring workspace = scheduled test
    ├── <service>.ai          intent (exactly one)
    ├── <service>.test.ts     test(s), playwright.config.ts, functions/,
    ├── assets/               reference files (cropped screenshots, documents)
    └── VERIFICATION.md, README.md, .env
```

This chapter has two parts: one for the person describing the check, one for
the admin who runs the session.

### Part 1 — For the person describing the check (no coding)

You do not write any code or selectors. You fill in an **intent template**
in plain language. Ask your admin for `intent-template.ai` (it ships with
the `cep-test-authoring` skill), copy it to `<service>.ai`, and fill in:

- **Title / identity** — the test name, the site, who requested it, the date.
- **`## Target URL`** — the address where the check should start.
- **`## Desired Flow`** — the most valuable section. Write it as the
  **protocol of a manual session you performed yourself**: "I opened …, I
  clicked …, I typed …, then I saw …". Be generous with detail — more is
  better. This is what the session reproduces.
- **`## Element Hints`** *(optional)* — anything that helps locate things:
  button labels, unusual layouts, elements that appear only sometimes. You
  may attach **small, tightly-cropped screenshots** of tricky elements and
  reference them by filename with a leading `@`, e.g. *"the login button
  looks like `@assets/login-button.png`"*. Keep the image files in an
  `assets/` folder next to the document and send them along.
- **`## Values to Capture`** *(optional)* — which numbers on the pages
  should be recorded every run (e.g. "the basket total in EUR"). **Do not
  set alert thresholds here** — thresholds ("warn if …", "critical if …")
  are configured later in the metrics/alerting system, not in the test.
- **`## Success Criteria`** — what must be true for the check to count as OK,
  in your words. Example, for the [demo portal](demo-portal/README.md): *"I am logged in
  as mmuster, the basket shows the item I added, and the total is a number
  greater than zero."*

**The one rule:** everything above the *"DO NOT ALTER THE LINES ABOVE"*
marker is yours. Once test development has started, do not change it — those
lines are the contract the test is measured against. Only the *Lessons
Learned* section below the marker is touched (automatically, by authoring
sessions).

Send `<service>.ai` plus the `assets/` folder to your admin.

### Part 2 — For the admin (running the session)

**Build the `ai` image once** (adds OpenCode `@opencode/cli` 2.4.1, `playwright-cli`, and the
authoring skills on top of the base image — see *Makefile Targets* in
`README.md`):

```bash
make image-ai        # → localhost/check_cep:ai-latest
```

**Prepare the service folder** with the intent file and its `assets/`:

```bash
mkdir -p "$OMD_ROOT/etc/check_cep/tests/DEMOHOST/Basket/assets"
cp Basket.ai "$OMD_ROOT/etc/check_cep/tests/DEMOHOST/Basket/"
```

**Disable the service's active checks** on every monitoring host that runs
it, and re-enable them after the session: the session writes into the folder
the check runs from. Never author one folder in two sessions at once. A check
that runs anyway ends `UNKNOWN - authoring in progress for <service> (PID N)`.

**Enter authoring mode** — a bash shell in the `ai` image, started **in the
service folder**, which is mounted read-write (`/home/pwuser/tests`); other
services of the host are not visible. The default backend, opencode's free
`opencode/big-pickle` model, is **keyless** — nothing to export for the common
case:

```bash
check_cep --host-name DEMOHOST --service-description Basket \
          --image localhost/check_cep:ai-latest --probe-location dev \
          --authoring
```

A folder outside the standard tree is passed with exactly one
`--test-artifact <directory>` (archives and several artifacts are refused
with UNKNOWN).

Optional connections go through the generic `--environ NAME[=VALUE]`
(repeatable; bare `--environ NAME` forwards the host env var's current value
so the secret never appears in `ps`). Custom providers (in-house LiteLLM,
NVIDIA NIM, …) are an overlay file via `--opencode-config` — opencode
**merges** it on top of the baked image config (MCP, critic, permissions
stay). Do not copy those sections into the overlay.

```bash
# curated paid Zen model
export OPENCODE_API_KEY=...
check_cep … --authoring \
    --environ OPENCODE_MODEL=opencode/<paid-model> --environ OPENCODE_API_KEY

# Gemini connection
export GEMINI_API_KEY=...
check_cep … --authoring \
    --environ OPENCODE_MODEL=google/gemini-3.1-flash-lite --environ GEMINI_API_KEY

# house / third-party providers (overlay JSON, keys via --environ)
check_cep … --authoring \
    --opencode-config ~/.config/opencode/cep-providers.json \
    --environ OPENCODE_MODEL=consol-litellm/lassi \
    --environ CONSOL_LITELLM_API_KEY
```

The overlay is a normal `opencode.json` fragment — typically just `provider`
(and `{env:VAR}` for secrets). Example:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "provider": {
    "consol-litellm": {
      "npm": "@ai-sdk/openai-compatible",
      "name": "ConSol LiteLLM",
      "options": {
        "baseURL": "https://litellm.example/v1",
        "apiKey": "{env:CONSOL_LITELLM_API_KEY}"
      },
      "models": {
        "lassi": { "name": "lassi", "tools": true }
      }
    }
  }
}
```

Then run a supervised session:

```
opencode
> Use the cep-test-authoring skill. Author the test described in @Basket.ai.
```

The session explores the site (discovering elements with the browser
inspection tool, confirming stable Playwright locators), **asks you** when
the intent has gaps (login walls, consent dialogs, ambiguous success — it is
instructed to ask rather than guess), writes the test into the service
folder, runs it until it is stably green, and records site findings in the
site knowledge.

**Where things go:**

- **Site knowledge** — the host's `KNOWLEDGE.md` is in the container as a
  copy at `$CEP_KNOWLEDGE_FILE` (`/home/pwuser/knowledge/KNOWLEDGE.md`).
  After the session check_cep copies it back. If someone changed the host
  file meanwhile, your version is saved as
  `KNOWLEDGE.md.<service>.<YYYYMMDD-HHMMSS>.new` next to it and a warning
  names both files — merge by hand.
- **Exploration output** (probe scripts, trial screenshots, Playwright
  output) — `/home/pwuser/scratch/`, discarded with the container.
- **Progress reports, metrics, packages** of `cep_authoring`/`cep_package`
  — the run's results folder.
- At session end, check_cep warns about every new file in the service
  folder outside the layout above; it deletes nothing.

End the session with `exit`, not by closing the terminal: a killed check_cep
cannot copy the knowledge back.

**Watch the session (optional).** Add `--headed` (or `--vnc` where direct
display forwarding fails) to the authoring command and **both** browsers of
the workflow open **visibly** on your desktop:

- the AI's **exploration** browser — navigating and inspecting the live site
  while it works out the locators, and
- the **verification** run — the generated `npx playwright test` executing, so
  you can watch the finished script actually pass (`CEP_SLOW_MO` slows it down
  to a watchable pace, as with regular headed checks).

Without `--headed` both run headless. The agent drives the exploration browser
programmatically (fast). None of this touches the deployed check — it never
opens a visible browser and needs no AI.

**Choose a realistic maximum runtime.** The authored check runs on a
schedule under the normal `check_cep --timeout` (default **60 s**). Keep the
test well inside that budget — a monitoring check should be quick and
focused, not an exhaustive tour. If a flow genuinely needs longer, agree an
explicit timeout with whoever owns the service definition.

**Review before deploying:**

- Read `Basket/VERIFICATION.md` in the service folder — a 60-second report of what was
  *Verified*, *Assumed*, *Could not verify*, and where the site *Deviated*
  from the described flow.
- Recommended: watch the finished test once yourself by re-running it with
  `--headed` (add `CEP_SLOW_MO=400` if it goes by too fast to follow — see
  *Headed Mode* above). `CEP_SPECTATE` is a separate convenience read only by
  this project's own `pytest` suite; it has no effect on a real `check_cep`
  invocation like this one.

**If it is not right, refine the intent — never hand-patch the test.** Edit
`Basket.ai` (with the person who requested it) and re-run the session;
previous attempts' lessons are already recorded in the file. Hand-editing the
generated test breaks the guarantee that the test matches the intent.

When you are satisfied, re-enable the active checks: the service folder is
already what the scheduled check runs. To deploy the test elsewhere (another
site, S3), `cep_package` builds `<service>-<date>.tar.gz` in the run's
results folder, usable with `--test-artifact` / S3 (see the deployment
sections above).

**Returning to a test later** — start the same authoring command again. The
intent (with its *Lessons Learned*), the test and `assets/` are there as
left; ask the agent to improve the existing test in place.

**Coming from check_cep before 0.30.0?** The host-level layout
(`tests/<host>/<service>.ai` next to `tests/<host>/<service>/`) is neither
detected nor migrated. Move `<service>.ai` and its images into the service
folder (images into `assets/`, references as `@assets/<name>`); see
[GUIDE.md](GUIDE.md#migrating-from-the-host-level-layout-check_cep-before-0300).

### Deployment is AI-free (no `OPENCODE_API_KEY`/`GEMINI_API_KEY`, no browser inspection)

An AI-authored check is an ordinary deterministic Playwright test. When it
runs on a schedule it needs **no** credential and involves **no**
`chrome-devtools-mcp` or any other authoring tooling — those exist only in
authoring mode:

- A deployed check receives no AI credential unless the operator explicitly
  passes one with `--environ`. `--environ` works in every mode, but only the
  names given on the command line reach the container; nothing — not even
  an `OPENCODE_API_KEY` or `GEMINI_API_KEY` set in the host environment — is
  forwarded implicitly.
- The browser-inspection MCP server is registered only in the `ai` image and
  is never invoked by a packaged test at run time.

To confirm on a production host: the deployed check runs green with no AI
credential set, and its command definition contains no `--environ` for an
AI credential.

### Evaluating the authoring workflow (spec 021/022)

The authoring workflow is exercised against a self-contained, deterministic
**sample app** and hand-written **golden pairs** under `tests/authoring-eval/`:

- `sample-app/` — a realistic multi-page fake-bank journey plus eight isolated
  hard-case probe routes (consent, ambiguous elements, no stable locator,
  stable-vs-dynamic values, async loading, responsive breakpoint, iframe,
  moving element). See `sample-app/README.md` for the hard-case catalogue.
- `golden/<Capability>/` — proven `(intent → ideal test)` pairs; the ideal
  tests pass deterministically offline (no AI, no cost).

A **gated behavioural eval** (`tests/integration/test_authoring_eval.py`) runs
the real `cep_authoring` orchestrator against the sample app and asserts
capability *outcomes* — never the generated source text. Because the default
model is keyless, the eval can't be gated on credential presence: it is gated
**solely on the explicit `CEP_AI_EVAL=1` opt-in**. Unset ⇒ every case skips
and the fast suite stays green; `CEP_AI_EVAL=1` ⇒ the cases run (use
`-m "not authoring_eval"` to exclude). See `tests/authoring-eval/README.md`
for the offline and gated run recipes (including the headed + `CEP_SLOW_MO`
watch mode).
