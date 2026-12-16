---
name: check-cep-vision
description: Find, click, type into and highlight page elements by image (OpenCV template matching) in Playwright tests run by check_cep, with the in-house check-cep-vision library and its DOM fallback and best-effort helpers. Use it whenever a check_cep test needs a template image, a vision call (clickByImage, typeByImage, waitForImage, existsByImage, locateByImage, highlightByImage, clickByImageOr, typeByImageOr, clickBestEffort), a fix for a not-found or ambiguous match, or logging with check-cep-helpers. Not for elements a stable DOM locator can reach; use plain Playwright locators there.
---

# check-cep-vision

An in-house library, preinstalled in the check_cep container, that locates
elements by a PNG template instead of a selector. Its API is not in any
model's training data: look things up in `docs/api-reference.md` instead of
guessing names or options.

## When to use, when not

Use vision when the DOM gives no stable handle:

- canvas, WebGL, or an embedded PDF without DOM elements
- generated class names and no role, label, text or test id
- the test must prove what the user sees (a logo, a rendered chart)
- a Sakuli step that was image-based (see the sakuli-migration skill)

Use a DOM locator (`getByRole`, `getByText`, `getByLabel`, `getByTestId`)
whenever one is stable: it is faster and survives redesigns. The best-effort
helpers (`clickBestEffort`, `fillBestEffort`, `typeBestEffort`) are DOM
helpers for elements that move or re-render, and belong in any test.

## Quick start

```typescript
import { test, expect } from '@playwright/test';
import { vision } from 'check-cep-vision';

test('click submit button by image', async ({ page }) => {
  await page.goto('form.html');
  await vision.clickByImage(page, 'assets/submit-btn.png', { region: 'main' });
  await expect(page).toHaveURL(/success/);
});
```

This is `examples/basic-click.ts`; it runs against `examples/fixture/` with
`examples/playwright.config.ts`. The module lives at
`/home/pwuser/node_modules/check-cep-vision/`; no install step is needed.

## Core concepts

### Templates

A template is a tight PNG crop of the target, stored in the test's `assets/`.
Include the label with the control: a bare input field looks like every
other input and gives `ambiguous`. Leave out anything that changes
(timestamps, counters, animations).

Capture templates under the same render baseline the test runs with:
viewport 1280×720, device scale factor 1, animations disabled, caret hidden
(`examples/playwright.config.ts`, `examples/capture-templates.mjs`,
`docs/template-guide.md`). A different viewport or scale is the most common
cause of `not-found`.

### Regions

A region is the biggest reliability lever: it removes look-alikes and saves
time. Give one on every call.

| Preset | Area (1280×720 viewport) |
|---|---|
| `'header'` | top 18% |
| `'main'` | center: 10% in from the sides, from 14% down, 72% high |
| `'footer'` | bottom 20% |
| `'topLeft'` / `'topRight'` | left / right half, top 35% |
| `'left'` / `'right'` | left / right half, full height |

```typescript
const FIRST_ROW = { x: 740, y: 230, width: 530, height: 65 }; // measured at 1280×720
await vision.clickByImage(page, 'assets/delete-btn.png', { region: FIRST_ROW });
```

Without `region` the search uses a `main`-like inset, not the whole page.
`{ fullPage: true }` searches everything; it cannot be combined with
`region` (result reason `invalid-options`). If a small target is hard to
find, locate a larger anchor first and derive the region from its match
(`examples/staged-anchor.ts`).

### Click offset

By default the click lands on the center of the match. For a label+input
template, set `clickOffset`, measured from the template's top-left corner:

```typescript
await vision.typeByImage(page, 'assets/name-row.png', 'Alice', {
  region: 'main',
  clickOffset: { x: 300, y: 21 }, // inside the input field
});
```

### Image first, DOM fallback

```typescript
await vision.typeByImageOr(page, 'assets/name-row.png', 'Alice',
  ['#name-input', 'input[name="name"]'],
  { region: 'main', clickOffset: { x: 300, y: 21 } });
```

If the image is not found, the first visible selector is used. The result's
`strategy` says which path ran.

### Highlighting

Image clicks and types and the `*FirstVisible` helpers highlight the target
before acting; the `*BestEffort` helpers only when `highlightMs` or
`CEP_VISION_HIGHLIGHT_MS` is set. For a DOM locator use
`vision.highlightLocator(locator)`.

## Decision tree

```
Act on the element?
├── click → clickByImage      | with DOM fallback → clickByImageOr
├── type  → typeByImage       | with DOM fallback → typeByImageOr
├── check → existsByImage (boolean), waitForImage (wait), locateByImage (once)
└── show  → highlightByImage  | DOM locator → highlightLocator
DOM element that moves or re-renders → clickBestEffort / fillBestEffort / typeBestEffort
```

## Anti-patterns

- Lowering `confidence` to accept a weak match. Fix the template or narrow
  the region; a lower threshold matches the wrong element sooner or later.
- `fullPage: true` as a habit. It costs time and invites look-alikes.
- Templates captured at another viewport or scale than the test runs with.
- Templates of bare inputs, or with dynamic content inside.

## Environment

| Variable | Default | Effect |
|---|---|---|
| `CEP_VISION_HIGHLIGHT_MS` | `700` | highlight duration in ms; `0` disables it |
| `BROWSER` | `chromium` | with `lightpanda` (no screenshots) image calls throw or use their DOM fallback |

Debug images are written per call: set `debugDir` (and optionally
`debugLabel`) in the options.

Vision calls emit no perfdata. Which values a test emits is decided by the
perfdata rule of the cep-test-authoring skill.

## Where to look

| Question | File |
|---|---|
| Every function: signature, options, defaults, return value, example; `check-cep-helpers` logging | `docs/api-reference.md` |
| Capturing and maintaining templates | `docs/template-guide.md` |
| `not-found`, `ambiguous`, baseline mismatch | `docs/troubleshooting.md` |
| How the two-stage matching works | `docs/vision-explainer.md` |
| Runnable examples (with `examples/fixture/`) | `examples/basic-click.ts`, `hybrid-fallback.ts`, `region-scoped.ts`, `staged-anchor.ts` |
