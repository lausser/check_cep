# Consent dialogs

A cookie or consent dialog can depend on more than the visit: some sites show it
at random, only at certain hours, or only to visitors they place in a country whose
law requires it. A check that runs elsewhere or later may never see it.

## 1. Find out how the site behaves

One `playwright-cli` session keeps its cookies and storage, even across `close` and
`delete-data`: after one "Accept", that session may never show the dialog again. That
says nothing about the site.

- Open the start page in at least three fresh sessions, each under a session name not
  used before (`playwright-cli -s=fresh1 open <url>`, then `-s=fresh2`, …), without
  accepting anything first. Note in how many the dialog appeared and how long after
  loading; watch for up to 20 s, since a dialog can render late.
- Write the count under Verified in `VERIFICATION.md` ("dialog in 3 of 3 fresh
  sessions, about 1 s after load"). Do not guess at causes you did not see.

## 2. The intent decides: strict or tolerant

| The intent | The test |
|---|---|
| A success criterion names the dialog ("the cookie dialog is accepted") | **Strict**: the dialog must appear and be accepted; the test fails when it does not. |
| Says it appears only sometimes or "if a cookie dialog appears" (Flow, Element Hints or Success Criteria), or does not mention it | **Tolerant**: accept it whenever it appears, go on when it does not. |
| Requires it, but it was missing in a fresh session | **Conflict**: do not make the test tolerant. Keep it strict, list the observation under Deviations, and propose the wording "If a cookie dialog appears, accept it." to the author. |

## 3. Strict

Wait for the dialog with the step's normal timeout, accept it, assert that it is gone.
No `if`, no `.catch(() => false)` around the wait.

```ts
const dialog = page.getByRole('dialog', { name: 'Cookie consent' });
await expect(dialog).toBeVisible();
await dialog.getByRole('button', { name: 'Accept all' }).click();
await expect(dialog).toBeHidden();
```

## 4. Tolerant

A single look (`isVisible()`, a short `waitFor` that gives up) misses a dialog that
appears a moment later; it then covers the page and the next click fails with the
wrong cause. Register a handler before the first `goto`: Playwright runs it whenever
the dialog blocks an action, for the whole test. Record whether it appeared, so the
results show a dialog that comes or goes.

```ts
let consentShown = false;
await page.addLocatorHandler(page.getByRole('dialog', { name: 'Cookie consent' }), async (dialog) => {
  consentShown = true;
  await dialog.getByRole('button', { name: 'Accept all' }).click();
});
await page.goto(START_URL);
// … the flow …
test.info().annotations.push({ type: 'consent_dialog', description: consentShown ? 'shown' : 'not shown' });
```

The handler fires only when the dialog is visible while an action or assertion waits.
Put it in a site helper in `functions/` (`handleCookieDialog(page)`) and note the
site's behaviour in `$CEP_KNOWLEDGE_FILE`.
