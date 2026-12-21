# VERIFICATION — ConsentSometimes

## Verified

- The cookie dialog appears on about half of all loads, 0.3–1.5 s after loading,
  before the "Open statement" button (1.8 s); the intent tolerates it ("If a cookie dialog appears, accept it").
- A locator handler accepts it whenever it blocks an action; the run records
  `consent_dialog: shown` or `not shown`.
- The statement opens and shows its text.

## Cannot / must NOT verify

- Whether the dialog appears on a given run: the test passes either way.

## How to run offline

```bash
NM="$PWD/../../../../src/container/node_modules"
NODE_PATH="$NM" node "$NM/.bin/playwright" test --config playwright.config.ts
```
