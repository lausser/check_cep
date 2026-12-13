# Visual Matching with check-cep-vision

Find and click things by what they look like, for the places where a normal
Playwright locator cannot reach: a canvas, a map, a legacy widget. Everything
else about writing a check is in [Writing tests](writing-tests.md).

Start with the [Selector Strategy Guide](#selector-strategy-guide): DOM
locators are the default, vision is the exception.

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
  ghcr.io/lausser/check_cep:latest \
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


## Debug Artifacts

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

See [tc_vision_example_form/README.md](../tests/fixtures/tc_vision_example_form/README.md).

### tc_vision_example_console

**Path**: `tests/fixtures/tc_vision_example_console/`

Dense admin dashboard with six identical "Delete job" buttons.
Demonstrates ambiguity rejection on a broad search and region-guided
resolution by narrowing to a specific row.  The region-scoped test
includes `debugDir` / `debugLabel` to write diagnostic artifacts.
Best example for understanding `RectRegion` and debug output.

See [tc_vision_example_console/README.md](../tests/fixtures/tc_vision_example_console/README.md).

### tc_vision_example_login

**Path**: `tests/fixtures/tc_vision_example_login/`

Realistic login flow on a visually busy page with navbar, hero banner,
feature cards, social login buttons, and the primary CTA.  Two tests:
vision-only (with `debugDir` on the username field) and hybrid
(`typeByImageOr` / `clickByImageOr`).  Demonstrates that template
design (CTA is visually distinct from social buttons) eliminates
ambiguity without explicit regions.

See [tc_vision_example_login/README.md](../tests/fixtures/tc_vision_example_login/README.md).


## Matching Engine

`check-cep-vision` matches templates with OpenCV 4.3, compiled to
WebAssembly (`opencv-wasm` 4.3.0-10). In December 2026 it was measured
against four newer OpenCV builds for Node.js, and it stays: none of them was
better without costing more. Nothing changes for test authors.

### What was measured

A benchmark corpus of 117 cases (`tests/vision-bench/`) runs every engine
through the public `vision.locateByImage()` inside a real `check_cep` run,
20 rounds each, offline. The cases come from project pages (toolbars,
dashboards, forms, a crowded icon grid) and from public-domain photos and
maps (faces in a crew portrait, a label on a map, details in paintings), in
four lanes: the template is there once, not at all, several times, or the
template or options are defective. A third of the cases sit in scenarios
that were never used while building the corpus.

| Lane | Cases | Solved by the current engine |
|---|---:|---:|
| found | 81 | 66 |
| absent | 14 | 14 |
| ambiguous | 13 | 13 |
| invalid | 9 | 9 |

The current engine never clicked a wrong spot: every case it does not solve
fails visibly, as "not found" or "ambiguous". A match takes about 205 ms
(median, screenshot capture excluded); the first match of a check run about
280 ms; the test process peaks at about 350 MB.

Candidates were `@techstark/opencv-js` 4.12 and 5.0 and `@opencvjs/node`
4.13 and 5.0. All four made exactly the same decisions as the current engine,
case for case. Their warm matches were up to 8 % faster, but their first
match in a check run took about twice as long (they start the WebAssembly
runtime asynchronously), and the 5.0 builds needed about 15 % more memory.
The frozen gate allows at most 10 % more of any of these, so all four
failed. The decision record is `tests/vision-bench/gate/decision.md`.

### Where matching reaches its limits

The 15 found cases the current engine does not solve show what to avoid
when you capture templates. All newer engines fail on the same cases, so
these are limits of the method, not of a version:

- **Theme**: a template captured in the light theme is not found in the dark
  theme. Capture templates in the theme the check will see.
- **Zoom**: a page rendered 10 % or 25 % larger or smaller than the template
  is often not found, even when the scale is listed in `scales`. Capture the
  template at the zoom the check uses.
- **Partly covered targets** (a tooltip or banner over the button) are not
  found.
- **Crowded look-alikes**: in a grid of similar icons a slightly scaled
  target is reported as ambiguous. Use a `region` around the target.

Photos and maps were not a problem in the corpus: faces, map labels and
details in paintings were found, refused or reported ambiguous correctly.
