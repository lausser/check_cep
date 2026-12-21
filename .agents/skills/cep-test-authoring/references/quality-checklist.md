# Authoring Quality Checklist

The scorable gate evaluated before a test may be packaged. **All thirteen items
are binary and all must be YES.** A single NO means the test is not ready —
fix the cause, do not weaken the check to force a pass.

The authoring session walks this list before invoking `cep_package`. The
`cep_authoring` orchestrator's GATE checks only part of it mechanically: the
consecutive clean runs, the critic verdict, that `VERIFICATION.md` exists, and
`cep_browser verify`.

| # | Gate item | Pass when… |
|---|-----------|-----------|
| 1 | **Robustness patterns** | Every interactive action on an element that could move/re-render/vary uses a sanctioned fallback (`clickBestEffort`, `clickByImageOr`/`typeByImageOr`, or an equivalent chain) — not a bespoke sleep/retry. |
| 2 | **Every interaction validated** | After every meaningful action the test asserts the observable consequence (navigation, element/text appeared, value present). No unasserted clicks. |
| 3 | **Credentials handled as the author chose** | The test reads them from `process.env`, or uses a cleartext value that is in the intent and the author accepted (unattended: no choice possible). A cleartext value is announced with a `WARNING: CLEARTEXT PASSWORD` line in `VERIFICATION.md`. Never copy a value into `README.md`, `KNOWLEDGE.md` or `VERIFICATION.md`. |
| 4 | **Requested values emitted** | Every value requested in the intent's `## Values to Capture` or by the operator in the session is emitted as perfdata (`NagiosPerfData:` stdout line or a `perfdata_*` annotation) under the requested name in snake_case (`available_balance`); a value that cannot be read fails the test, no placeholder. `test.step()` titles are short snake_case. No thresholds. |
| 5 | **No unrequested perfdata** | No unrequested perfdata: every custom metric traces to a request recorded in VERIFICATION.md (`## Custom metrics`, origin quoted). Ideas for other values are listed there as suggestions, not emitted. |
| 6 | **KNOWLEDGE.md updated** | New site-general findings from this session are appended to the site knowledge file `$CEP_KNOWLEDGE_FILE` (no credentials); no `KNOWLEDGE.md` was created in the workspace. |
| 7 | **Screenshots honored** | Each `@`-attached screenshot was tried as a vision template or replaced by a fresh crop; every template the test actually uses is in `assets/`. |
| 8 | **Consecutive clean runs** | The required number of consecutive clean `npx playwright test` runs was achieved (default 2; recommend 3 for volatile sites). |
| 9 | **Critic pass / resolved** | The independent critic verdict is `pass`, or every finding it raised has been explicitly resolved. The critic also flags apparent edits to the immutable intent region (convention-based, no hash). |
| 10 | **VERIFICATION.md complete** | `VERIFICATION.md` exists with all mandatory sections (Verified / Assumed / Could not verify / Deviations / Human inspection advisory / Custom metrics / Browser), skimmable in 60 seconds. |
| 11 | **Browser language and time zone** | `cep_browser verify` passes: `playwright.config.ts` carries each value of `cep_browser show` as the fallback of `CEP_LOCALE`/`CEP_TIMEZONE` and sets none that is not resolved. Every label the intent quotes is used as quoted, never as a translation; the site's own wording in the same language only where the quoted label does not exist, with a comment in the test and an entry under Deviations. |
| 12 | **Start address** | The test opens the intent's `## Target URL` first; no other path, host or language version of the site. |
| 13 | **Consent dialog as the intent says** | Checked in fresh sessions (count under Verified). Required when a success criterion names it; otherwise handled whenever it appears (`page.addLocatorHandler`) and recorded as shown or not shown. A required dialog missing in a fresh session is listed under Deviations, not made optional. See `consent-dialogs.md`. |

If any item is NO, the test is **not** packaged. In orchestrator mode this
consumes an iteration; the loop tries again up to the iteration cap and, if
the cap is reached without all-YES, writes a progress report and produces no
package.
