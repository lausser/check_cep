# Writing Tests

You know Playwright. This page tells you what is different when check_cep runs
your test as a monitoring check.

New here? Run the [starter checks](../README.md#try-it) first. Would you rather
describe the check and let an AI write it? See [AI authoring](ai-authoring.md).

- [What happens when a check runs](#what-happens-when-a-check-runs)
- [What is different from plain Playwright](#what-is-different-from-plain-playwright)
- [Your first own check](#your-first-own-check)
- [Folder structure](#folder-structure)
- [Secrets in tests](#secrets-in-tests)
- [Browser language and time zone](#browser-language-and-time-zone)
- [Timings in your monitoring: `test.step()`](#structuring-tests-with-teststep)
- [Recording and debugging](#recording-and-debugging)

## What happens when a check runs

check_cep is a thin wrapper around a Playwright container. Your test is an
ordinary Playwright test.

```text
Naemon / Nagios            runs the plugin on a schedule
  └─ check_cep             Python, on the monitoring server
       └─ podman run       a fresh container: Playwright + browsers
            └─ npx playwright test      your test, in /home/pwuser/tests
       ◄─ report, steps.json
  ◄─ one status line, timings, exit code (OK / WARNING / CRITICAL / UNKNOWN)
```

Your test folder lives on the monitoring server under the name of the host and
the service that monitor it, and is copied into the container for every run:

| On the server | In the container |
|---|---|
| `etc/check_cep/tests/<host>/<service>/` | `/home/pwuser/tests/` (a fresh copy per run) |
| `var/tmp/check_cep/<host>/<service>/` | `/home/pwuser/results/` |

Both paths are relative to the OMD site, or to the current directory outside
one. Details: [Where tests and results live](monitoring.md#where-tests-and-results-live).

## What is different from plain Playwright

| Topic | In a check_cep check |
|---|---|
| A failing test | the service turns CRITICAL; the error and a link to the report are in the alert |
| `test.step()` | every step becomes a timing graph in monitoring |
| Browsers | exactly **one** per check. Another browser is another service |
| npm packages | only those in the image: `@playwright/test`, `check-cep-helpers`, `check-cep-vision`, `opencv-wasm`, `pngjs`. `package.json` and `node_modules` are ignored |
| Time | the whole run must fit into `--timeout` (default 60 s) |
| Secrets | `process.env`, filled by [`--environ`](reference.md#secrets-and---environ) |
| Several test folders without a root config | only the first one runs, see [Discovery mode](#discovery-mode) |
| Language and time zone | `en-US` and UTC unless your config says otherwise, whatever the server uses; see [Browser language and time zone](#browser-language-and-time-zone) |
| GPU and display flags | set by the container; none needed in your config |

## Your first own check

Copy a starter check and change it. `mysite` and `login` are the host and
service names you pick:

```bash
mkdir -p etc/check_cep/tests/mysite/login
cp etc/check_cep/tests/consol/homepage/playwright.config.ts etc/check_cep/tests/mysite/login/
$EDITOR etc/check_cep/tests/mysite/login/login.test.ts

python3 src/check_cep --host-name mysite --service-description login \
  --image ghcr.io/lausser/check_cep:latest --probe-location local
```

The report is in `var/tmp/check_cep/mysite/login/playwright-report/index.html`.

**Bringing an existing Playwright project?** Copy it into the service folder, or
pass it with `--test-artifact /path/to/project`. Then check three things: the
config selects only the tests that belong to this one check, it names one
browser, and it imports no package outside the list above.

## Folder Structure

Every check runs on one tree, the *check root*: check_cep merges all
`--test-artifact` layers, in order, into `/home/pwuser/tests` inside the
container (see
[Reference — Layers](reference.md#layers)). The tree is a writable copy per run;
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
[AI authoring](ai-authoring.md)), plus its intent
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
[Reference — Secrets](reference.md#secrets-and---environ)):

```ts
const password = process.env.APP_PASSWORD;
if (!password) throw new Error('APP_PASSWORD not set (pass --environ APP_PASSWORD)');
await page.fill('#password', password);
```

In production, pass passwords and tokens with `--environ`. A `.env` file next
to the config is also allowed; protecting it is the monitoring admin's
responsibility. Node's built-in loader needs no extra package and never
overrides a variable that is already set, so `--environ` always wins:

```ts
import { existsSync } from 'node:fs';
if (existsSync('.env')) process.loadEnvFile('.env'); // never overrides --environ
```

Avoid printing
secrets or typing them where traces, screenshots or videos record them:
masking (`***`) covers only the Nagios output.


## Browser language and time zone

Many websites choose their language from the browser's. Without a setting,
Playwright presents `en-US` and the container's time zone, UTC. The settings of
the monitoring server never reach the test. If your users see another page, name
their language and time zone in `playwright.config.ts`:

```ts
use: {
  locale: process.env.CEP_LOCALE || 'en-US',
  timezoneId: process.env.CEP_TIMEZONE || 'UTC',
},
```

`locale` also sets the `Accept-Language` header and the number and date formats.
The check then presents these values on every host. A single run can use others
without a change to the test:
`--environ CEP_LOCALE=en-GB --environ CEP_TIMEZONE=Europe/London`. With `||`
(not `??`) an empty variable counts as not set. Tests written by the
[AI authoring](ai-authoring.md#language-and-time-zone) use the same pattern.

**Dates.** `timezoneId` sets only the browser's clock. Your test code runs in
UTC, so for part of every night its "today" is not the day your users see. Read
the date from the page, or compute it in the browser's time zone:

```ts
const today = new Intl.DateTimeFormat('en-US', {
  dateStyle: 'medium',
  timeZone: process.env.CEP_TIMEZONE || 'UTC',   // the same value as in the config
}).format(new Date());
```

**Lightpanda** ignores both settings without an error (measured with 1.0.7). Run
a check that depends on them on Chromium.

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
'test_duration'=4523ms 'open_product_page'=1200ms 'add_to_cart'=823ms 'complete_checkout'=2500ms 'run_duration'=7s
```

Each `test.step()` title is converted to snake_case (lowercase ASCII letters,
digits and `_`; `ä ö ü ß` become `ae oe ue ss`) and reported with its duration
in milliseconds.  The overall test duration (`test_duration`) and the
wall-clock time (`run_duration`) are always included.

### Best Practices

- **Name steps after business actions**, not technical details:
  `'submit order'` rather than `'click button and wait for response'`.
- **Keep steps coarse-grained** — one step per logical user action.
  Too many fine-grained steps create noisy perfdata.
- **Steps can be nested** — inner steps appear as separate metrics too,
  so use nesting sparingly.
- **Step names become metric labels** — keep them short and stable.
  Renaming a step changes the metric name, which breaks dashboards.
  Write them in snake_case yourself (`set_destination`), so the title and the
  label are the same.
- **Values you print with `NagiosPerfData:`** keep the label exactly as you
  write it, so use snake_case there too (`available_balance`).


## Recording and debugging

Record a first draft with codegen, then refine it. Everything about `--debug`,
`--shell`, headed mode and VNC is in [Debugging](debugging.md).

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

### Google Chrome instead of Chromium

Checks run on Playwright's Chromium (the headless shell when headless). A test
that needs Google Chrome itself, for example for a feature Chromium lacks,
opts in per test:

```typescript
test.use({ channel: 'chrome' });
```

- Chrome needs about twice the memory and browser processes of the headless
  shell, so keep it to the checks that need it.
- The image carries Chrome's stable release from the day the image was built;
  it is not pinned. The version of each run is in `test-meta.json`
  (`versions.chrome`, see [Inspect test-meta.json](reference.md#inspect-test-metajson)).
- Microsoft Edge is not in the image: `channel: 'msedge'` fails with
  Playwright's "not found" error. If you need it, build a derived image:

  ```dockerfile
  FROM ghcr.io/lausser/check_cep:<version>
  RUN npx playwright install --with-deps msedge
  ```

AI test authoring explores such tests in Chromium; the authoring session's
RUN phase then runs them on Chrome.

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

## Visual matching

When no locator can reach an element (canvas, maps, legacy widgets),
check_cep can find it by a picture of it: see [Visual matching](vision.md).
