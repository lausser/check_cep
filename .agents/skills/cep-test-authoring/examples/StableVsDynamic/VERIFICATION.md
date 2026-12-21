# VERIFICATION — StableVsDynamic

## Verified

- The fixed account number is asserted literally.
- The balance is captured as perfdata and confirmed > 0.

## Assumed

- The account number is genuinely stable across runs.

## Cannot / must NOT verify

- The session clock is dynamic (ticks every second) — it is present but never asserted for a specific value.

## Custom metrics

- `available_balance` — from `## Values to Capture`: "The available balance,
  in EUR (e.g. "3120.75")."

Suggestions (not emitted): none.

## Browser

- Language: none resolved, so the test runs with Playwright's default `en-US`.
- Time zone: none resolved, so the test runs in UTC.

## How it runs

In its workspace: this folder plus the sample app's `probes/` folder next to
the test. Run `npx playwright test` there.
