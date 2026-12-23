# AI Test-Authoring Hardening (spec 021/022)

This tree proves — and keeps proving — that the spec-020 AI authoring workflow
reliably produces *good*, deterministic Playwright tests for *hard*, realistic
pages. It contains three things:

- **`sample-app/`** — a self-contained, deterministic target: a realistic,
  distraction-rich multi-page fake-bank **journey site** plus isolated
  single-difficulty **probe routes**. See `sample-app/README.md` for the
  hard-case catalogue.
- **`golden/<Capability>/`** — hand-written (intent, ideal test) pairs. The
  ideal tests are *proven*, not aspirational: each passes deterministically
  against its sample-app page offline.
- The **gated behavioural eval** (`tests/integration/test_authoring_eval.py`)
  that runs the real `cep_authoring` orchestrator against the sample app and
  asserts capability *outcomes* — never the generated source text.

## A. Serve the sample app (offline, no AI, free)

The app is static HTML with **relative links**, served by `file://`. Nothing to
install, no server to start — just open a page:

```bash
# open in a browser to eyeball the journey
xdg-open tests/authoring-eval/sample-app/journey/index.html
```

**One exception:** the `probes/iframe/` case needs a real HTTP origin (so parent
and frame share an origin — `file://` documents have an opaque/null origin). It
ships a `playwright.config.ts` with a `webServer` (`python3 -m http.server`) that
starts automatically when its test runs. Every other page works under `file://`.

## B. Run the golden ideal tests (offline, no AI, free)

The golden tests resolve `@playwright/test` and `check-cep-vision` from the
container's bundled `node_modules`. On a host that has them (this repo ships them
under `src/container/node_modules/`), run a golden pair offline like this:

```bash
NM="$PWD/src/container/node_modules"        # from repo root
# one-time: install the browser binary Playwright expects
node "$NM/.bin/playwright" install chromium

cd tests/authoring-eval/golden/MultiPageJourney
NODE_PATH="$NM" node "$NM/.bin/playwright" test --config playwright.config.ts
```

> **Note:** image-template fallback probes (`no-stable-locator`,
> `moving-element`) match against a tightly-cropped PNG. Exact pixel matching can
> differ across host fonts/rendering; those pairs are verified authoritatively
> **inside the AI container**, where fonts match the authored-test runtime. Every
> other golden test passes on a plain host.

## ⚠ Verification status

**The gated eval has been run to completion on the opencode backend
(spec 022)**: all 12 cases pass — 9/9 positive cases (SC-001, SC-003) and all
3 adversarial cases (SC-002), each correctly refusing/flagging rather than
fabricating a passing package. That pass was on `opencode-ai` 1.18.4.
The default free `opencode/big-pickle` model is keyless, so this required
no paid key — only patience across a couple of transient rate-limit
windows on the free tier (a quota/rate-limit hit is classified
`quota_error` and **fails** the run immediately; there is no skip/retry
— see the gating knobs below).

On `@opencode/cli` 2.4.1 the free `opencode/big-pickle` model finished
9 passed and 3 failed: `ConsentFirstVisit` and `Iframe` hit the 900s
harness limit, and `MovingElement` stopped on the free-tier quota.
The same image with `OPENCODE_MODEL=in-house/bench-model` and
`CEP_OPENCODE_CONFIG` pointing at an OpenAI-compatible overlay finished
3 passed and 9 failed in 10696s. Those nine were killed at 900s before
packaging. Both runs are in the 0.25.0 chapter of `CHANGES.md`. The pin
is 2.4.1.

## C. Run the gated behavioural eval (needs AI image + `CEP_AI_EVAL=1`)

The eval is gated **solely by the explicit `CEP_AI_EVAL=1` opt-in** — the
default model is keyless, so credential presence can no longer be the gate.
With the flag unset the eval cases `skip` and the fast/offline suite stays
green.

```bash
# needs the AI image, see ../../docs/ai-authoring.md
export CEP_AI_EVAL=1                            # THE gate (explicit opt-in)
# optional: export OPENCODE_MODEL=opencode/big-pickle   # already the default

# flagship case only (conserves quota):
pytest -m authoring_eval tests/integration/test_authoring_eval.py -k MultiPageJourney -v

# full positive + adversarial set (nightly / on-demand):
pytest -m authoring_eval tests/integration/test_authoring_eval.py -v
```

Watch it happen (optional, headed + slow-motion):

```bash
export HEADED=1
export CEP_SLOW_MO=400        # FR-016: slows the verification RUN so it's watchable
# ...then run the eval as above. Exploration + verification run visible at 1280×720.
```

## Gating knobs (harness)

| Env | Default | Effect |
|---|---|---|
| `CEP_AI_EVAL` | unset | **The gate.** `1` ⇒ eval eligible; unset ⇒ all cases skip. |
| `CEP_AI_IMAGE` | `localhost/check_cep:ai-latest` | AI image; missing ⇒ skip. |
| `OPENCODE_MODEL` | `opencode/big-pickle` | Pinned model (FR-014); keyless by default. |
| `OPENCODE_API_KEY` / `GEMINI_API_KEY` / `OPENAI_API_KEY` | unset | Passed through if set on the host (paid Zen model, Gemini, or an OpenAI-compatible overlay). Never the gate. The value is not put on the podman command line. |
| `CEP_OPENCODE_CONFIG` | unset | Host path of an `opencode.json` overlay. Mounted at the same container path as `check_cep --opencode-config`, and `OPENCODE_CONFIG` points at it. |
| `CEP_MAX_ITERATIONS` | `5` | Passed to `cep_authoring -n` (pass bar). |
| `CEP_EVAL_TIMEOUT` | `900` | Seconds one case's `cep_authoring` run may take; raise it for a slow local model (2700 fits). Cases with their own limit keep it. |
| `CEP_SLOW_MO` | unset | With `HEADED=1`, slows the verification RUN (FR-016). |

A quota/rate-limit hit **fails** the eval immediately with a distinct
`quota_error` classification — there is no retry or skip/spread mode
(user decision 2026-07-20). The fix is more budget (another free model or a
Zen key via `OPENCODE_MODEL`), then a fresh run.

## D. Skills benchmark (spec 033)

A second gated suite measures whether a revision of the project skills
(`cep-test-authoring`, `check-cep-vision`, `sakuli-migration`) made them
better: eight frozen authoring tasks, three runs each, on the old and on the
revised skills, in the same image with the same model. Only the skills
differ; the runner mounts them over the image's copies.

- Tasks, scoring, mutation probes and the run commands:
  [`tasks/README.md`](tasks/README.md).
- Run it (gated by `CEP_AI_EVAL=1` **and** `CEP_BENCH_RUN=<run-id>`):
  `pytest -m skills_bench tests/integration/test_skills_bench.py -v`, then
  `python3 tests/authoring-eval/bench_compare.py <before> <after>`.
- Records and the comparison, in the maintainer folder:
  [`maintainer/benchmarks/authoring/`](../../maintainer/benchmarks/authoring/)
  (`<run-id>/`, `comparison.md`).
- Before revising a skill again, check its statements against
  [`maintainer/audits/skills-audit/claims.md`](../../maintainer/audits/skills-audit/claims.md), the audit of every claim
  with its evidence.

Unlike the eval above, the benchmark reruns a run that ended on a provider
quota or availability error (`quota_error` becomes `infra_error`), but only
when the session never recovered from it. The eval keeps its rule that a
quota error is never retried.

See `specs/022-opencode-authoring/` for the backend-migration spec, contracts,
and research (`specs/021-ai-test-hardening/` for the original hardening spec).
