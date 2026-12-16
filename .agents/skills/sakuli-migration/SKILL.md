---
name: sakuli-migration
description: Migrate Sakuli v1 (Sahi/SikuliX) and v2 browser test scripts to Playwright tests that run in the check_cep container, keeping each step's locator strategy - image steps become check-cep-vision calls, DOM steps become Playwright locators. Use it whenever a task contains a Sakuli testcase or functions such as _navigateTo, _click, _setValue, _textbox, screen.find, env.paste, testCase.endOfStep or TestCase, or asks to port, convert or replace a Sakuli check. Not for new tests without a Sakuli original (use cep-test-authoring) and not for only explaining a Sakuli script.
---

# sakuli-migration

Convert a Sakuli script into a check_cep Playwright test that does what the
original did, the way the original did it. Build the test in the service
workspace following the cep-test-authoring skill (workspace layout,
credentials, perfdata rule, quality gate); this skill adds the migration
rules.

## The rule: migrate locator intent, not just the outcome

| Original step | Migrated step |
|---|---|
| image matching (`screen.find("x.png")`) | `vision.clickByImage` / `vision.typeByImage` |
| DOM selection (`_click`, `_setValue`, `_textbox`) | `page.locator()`, `getByRole()`, `getByText()` |
| image first, DOM fallback | `vision.clickByImageOr` / `vision.typeByImageOr` |

Replacing `screen.find("plz.png")` with `page.locator('input[name*="plz"]')`
is a shortcut: the original author did not rely on the DOM there, and the
migration then claims knowledge of the page it does not have. Where you
deviate (Rule 3a), say so in a comment.

## When to use, when not

- Use for a Sakuli v1 or v2 script (`.js`/`.ts`) that is to run as a
  check_cep test.
- For a new test without a Sakuli original, use cep-test-authoring.
- To only analyse or explain a Sakuli script, use the
  `sakuli-expert-ultimate` skill where it is installed.

## Workflow

1. Read the whole Sakuli script.
2. Classify every step: strict image, image with DOM fallback, DOM,
   framework boilerplate, or not migratable.
3. Translate each step with `docs/translation-table.md`.
4. Create the workspace files (`docs/project-structure.md`): the test,
   `playwright.config.ts`, `functions/`, `assets/`.
5. Capture fresh templates for every image step (Rule 6).
6. Put cookie and overlay handling into a helper in `functions/`
   (`docs/cookie-consent.md`).
7. Run the test in the container until it is green, and check each step
   against the original.

```javascript
// Sakuli v1
_navigateTo("contact.html");
await screen.find("first_name.png").mouseMove().click().type("Max");
```

```typescript
import { test, expect } from '@playwright/test';
import { vision } from 'check-cep-vision';

test('image step stays an image step', async ({ page }) => {
  await page.goto('contact.html');                       // _navigateTo → goto
  await vision.typeByImage(page, 'assets/first-name-row.png', 'Max', {
    region: 'main',
    clickOffset: { x: 280, y: 18 },                      // from the label into the input
  });
  await expect(page.locator('#first-name')).toHaveValue('Max');
});
```

This is `examples/image-step.ts`; it runs against `examples/fixture/`.

## Migration rules

Details, reasons and examples for each rule: `docs/migration-rules.md`.

1. **Preserve locator intent.** See the table above.
2. **No route shortcuts.** If the script clicks from the start page through
   menus to a form, the test does too. The path is part of what is checked.
3. **Fallback only where it existed.** Add `clickByImageOr`/`typeByImageOr`
   only where the original had a fallback.
   - 3a. If image matching is unstable or impossible on the live site
     (animations, rotating content, frequent redesigns), switching that step
     to DOM or hybrid is allowed as a documented decision: a comment says why.
4. **Site helpers in `functions/`.** Cookie consent and login are site
   helpers. Generic click, fill and highlight logic belongs to
   check-cep-vision, not to `functions/`.
5. **Highlight.** Sakuli users expect to see what is clicked:
   `vision.highlightLocator()` for DOM steps; image calls highlight on their own.
6. **Re-capture templates.** Old Sakuli images were taken under other
   rendering conditions. Capture new ones under the render baseline of the
   check-cep-vision skill, inside the container.
7. **Flag non-migratable steps.** SikuliX desktop automation (`Environment`,
   `Region` outside the browser) has no Playwright equivalent. List those
   steps as not migratable; do not drop them silently.
8. **Staged image location.** If a small template is not found reliably,
   locate a larger anchor first and search the target in the region derived
   from it (check-cep-vision `examples/staged-anchor.ts`).
9. **Step timings become step titles; nothing is added.** Each
   `testCase.endOfStep("Name", warn, crit)` becomes a
   `test.step('name', …)` around the actions before it, with a short
   snake_case title; check_cep records its duration. The warning and
   critical times are not coded in the test: hand them to the operator as
   `--warningx name=<ms>` / `--criticalx name=<ms>`. Emit a value as custom
   perfdata only if the original recorded it or the operator asks, following
   the perfdata rule of cep-test-authoring
   ([details](docs/migration-rules.md#rule-9-step-timings-become-step-titles-nothing-is-added)).

Regions are named presets, derived from an anchor, or rectangles measured at
the render baseline with a comment saying what they cover. Examples and
notes use anonymised URLs, names and values.

## Decision tree

```
What did the Sakuli step do?
├── navigate (_navigateTo)                 → page.goto(url)
├── wait                                   → expect() on the awaited state
│                                            (waitForTimeout only if nothing observable ends the wait)
├── DOM click (_click, _link, _button)     → page.locator(...).click()
├── DOM type (_setValue, _textbox)         → page.locator(...).fill(value)
├── image click (screen.find().click())    → vision.clickByImage(page, template, options)
├── image type (screen.find().type())      → vision.typeByImage(page, template, text, options)
├── image with DOM fallback                → vision.clickByImageOr / vision.typeByImageOr
├── assert (_assertExists)                 → expect(locator).toBeVisible()
├── keyboard (env.paste, keyDown/Up)       → page.keyboard.type / press
├── popup (switchTo().window)              → page.context().waitForEvent('page')
├── step timing (testCase.endOfStep)       → test.step('snake_case_name') (Rule 9)
└── framework (TestCase, saveResult)       → remove; Playwright and check_cep handle it
```

## Definition of done

- [ ] The Sakuli flow is preserved, or each deviation is documented with its reason.
- [ ] Every step is classified: strict image, image with DOM fallback, DOM, or not migratable.
- [ ] Cookie and overlay handling works and lives in `functions/`.
- [ ] The test runs green in the check_cep container.
- [ ] Image steps set `debugDir`/`debugLabel`, so a failure leaves debug images.
- [ ] Every `endOfStep` is a snake_case `test.step()` title, its times are handed over as `--warningx`/`--criticalx`, and the test emits no custom perfdata the original did not record.
- [ ] Someone who knows the Sakuli script can read the migration and see why each locator was chosen.

## Where to look

| Question | File |
|---|---|
| Sakuli API → Playwright, with snippets | `docs/translation-table.md` |
| The rules in detail | `docs/migration-rules.md` |
| Cookie banners in several layers | `docs/cookie-consent.md` |
| Workspace layout of a migrated test | `docs/project-structure.md` |
| Runnable examples (with `examples/fixture/`) | `examples/image-step.ts`, `dom-step.ts`, `fallback-step.ts`, `cookie-handler.ts`, `complete-migration.ts` |
| Vision functions, templates, render baseline | the check-cep-vision skill |
