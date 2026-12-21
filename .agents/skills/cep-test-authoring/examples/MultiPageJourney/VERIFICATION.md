# VERIFICATION — MultiPageJourney (flagship)

The 60-second report: what this ideal test verifies, assumes, and cannot verify.

## Verified

- The landing page has **no login form**; the actionable path starts elsewhere.
- The full journey is traversed via stable ids, not positions:
  landing → `#onlinebanking-entry` → onlinebanking → `#to-login` → login →
  fill demo credentials → **dashboard**.
- On the dashboard, the **stable** signals are asserted literally: account name
  ("Demo Checking Account") and IBAN.
- The **available balance** is read, confirmed to be a number > 0, and emitted
  as perfdata (`NagiosPerfData: 'available_balance'=<number>`) — the requested
  "Value to Capture".

## Assumed

- The demo credentials come from `DEMO_USER` / `DEMO_PASS` (the workspace `.env`
  or `--environ`).
- The pages are opened via `file://` with relative links (self-contained, no
  server). In a deployed package the journey pages travel alongside the test.

## Cannot / must NOT verify

- The **"Last login"** timestamp is dynamic (a real clock value, different every
  visit). The test asserts only that it is present — never its literal value.
  Asserting it would make the check flap.

## Custom metrics

- `available_balance` — from `## Values to Capture`: "The available balance
  shown on the dashboard, in EUR (e.g. "4250.00")."
- The step durations (`open_landing_page`, `enter_online_banking`,
  `go_to_the_login_wall`, `sign_in`, `verify_dashboard`) are recorded by
  check_cep automatically and are not custom metrics.

Suggestions (not emitted): none.

## Browser

- Language: none resolved, so the test runs with Playwright's default `en-US`.
- Time zone: none resolved, so the test runs in UTC.

## How it runs

In its workspace: this folder plus the sample app's `journey/` folder next to
the test and a `.env` with `DEMO_USER` / `DEMO_PASS`. Run `npx playwright test` there.
