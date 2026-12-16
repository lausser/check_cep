# Contributing

How to work on check_cep itself: the plugin and the container image. To test
your own websites, see [Writing tests](writing-tests.md). How releases are
made: [Releasing](releasing.md). Please follow the
[code of conduct](code-of-conduct.md).

## Project layout

| Path | What it is |
|---|---|
| `src/check_cep` | the plugin that runs on the monitoring server. One file, Python 3.6+, stdlib only |
| `src/container/` | the container image: `Dockerfile`, version pins (`versions.env`) |
| `src/container/image/run.py` | the entry point inside the container: merges the test layers, runs Playwright, writes the results |
| `src/container/image/plugins/` | where tests come from, where results and logs go (local, S3, Loki) |
| `src/container/check-cep-vision/`, `check-cep-helpers/` | JavaScript libraries available to tests |
| `src/thruk-plugin/` | the report viewer (Perl) |
| `tests/unit/` | fast tests of plugin and container code, no Podman needed |
| `tests/integration/` | end-to-end tests of check_cep with real containers |
| `tests/fixtures/` | Playwright tests used as input by the integration tests |
| `etc/check_cep/tests/` | the two starter checks of the README. Everything else under `etc/` is ignored by git |
| `omd-demo/`, `demo-portal/` | demo configuration for an OMD site, demo web shop |
| `.agents/skills/` | instructions for the AI that authors tests. Only the skills listed in `PROJECT_SKILLS` (Makefile) are tracked and shipped in the `ai` image; a new project skill goes into that list and into the allowlist in `.gitignore`. Personal skills placed here stay local. To use the project skills in Claude Code in this repository: `for s in cep-test-authoring check-cep-vision sakuli-migration; do ln -s ../../.agents/skills/$s .claude/skills/$s; done` (OpenCode finds `.agents/skills/` on its own) |
| `scripts/` | release and version checks |
| `docs/` | this documentation |

## Unit tests

Start here. They need no Podman and no network, and take seconds. CI runs them
on every pull request.

```bash
pip install pytest pyyaml boto3
python3 -m pytest tests/unit -q
```

## Integration tests

These run check_cep for real, with containers.

| Test file | What it covers |
|-----------|----------------|
| `test_check_cep.py` | Core scenarios: passing test, failing test, timeout, syntax error, perfdata, result files |
| `test_modes.py` | Fixtures × local mode and S3 mode (parametrized) |
| `test_collision.py` | Concurrent duplicate run is blocked within seconds |
| `test_loki.py` | Loki log forwarding: entry received; dead endpoint is non-fatal |

More files in `tests/integration/` cover layers, S3 sources, `--environ`, exit
status, report management and AI authoring.

Some fixtures target `https://practice.expandtesting.com/`, a public site
designed for end-to-end test practice.

## Prerequisites

- **Podman** installed and working (rootless)
- **Python 3.9+** with `pytest` (`pip install pytest`)
- **For S3 and Loki tests only**: `podman-compose` and `boto3`
  (`pip install podman-compose boto3`)
- **Internet access** for `tc_pass` and `tc_register_pass` fixture tests

## Makefile Targets

A `Makefile` at the repository root provides convenient entry points:

```bash
make help          # Show all available targets
make test-image    # Build check_cep:test image (for development iteration)
make test-image-ai # Build the AI-enhanced test image (check_cep:test-ai)
make test-local    # Build test image + run tests without external services
make test-all      # Build test image + run full suite including S3 and Loki tests
make test-clean    # Stop and remove the SeaweedFS (S3) + Loki compose stack
```

## Quick Start: Local-Only Tests

```bash
# Run local-mode tests — no S3, no Loki required
# (automatically builds check_cep:test if src/container/ changed)
make test-local
```

This runs `SKIP_INTEGRATION=1 pytest tests/integration/ -v`, which covers all
of `test_check_cep.py`, all `test_local[*]` cases in `test_modes.py`, and
`test_collision.py`. S3 and Loki tests are automatically skipped.

Expected output (abridged):

```
tests/integration/test_check_cep.py::test_passing PASSED
tests/integration/test_check_cep.py::test_failing PASSED
...
tests/integration/test_modes.py::test_local[tc_pass] PASSED
tests/integration/test_modes.py::test_local[tc_register_pass] PASSED
tests/integration/test_modes.py::test_local[tc_fail] PASSED
tests/integration/test_modes.py::test_local[tc_timeout] PASSED
tests/integration/test_modes.py::test_local[tc_syntax] PASSED
tests/integration/test_collision.py::test_collision PASSED
```

## Full Suite: Including S3 and Loki

```bash
make test-all      # builds test image, starts compose stack, runs everything, tears down
```

`make test-all` runs `pytest tests/integration/ -v`. The session-scoped
`compose_stack` fixture starts SeaweedFS (S3) and Loki automatically, waits for
them to become ready, creates the required buckets, runs all tests, and then
tears down the stack. No manual `podman-compose` invocation needed.

To leave the stack running between runs for faster iteration:

```bash
podman-compose -f tests/compose/docker-compose.yml up -d   # start once
pytest tests/integration/ -v                               # run tests repeatedly
make test-clean                                             # stop when done
```

## Overriding the Container Image

`make test-image` tags the image as `check_cep:test` — deliberately separate from
the images you use for monitoring so you can iterate on `run.py` or the
Dockerfile without affecting the production image.

```bash
# Use a specific image (e.g. the published one) instead of the test image
CEP_IMAGE=ghcr.io/lausser/check_cep:latest make test-local
CEP_IMAGE=ghcr.io/lausser/check_cep:latest make test-all
```

## Running a Single Test File or Case

```bash
pytest tests/integration/test_modes.py -v
pytest "tests/integration/test_modes.py::test_local[tc_fail]" -v
SKIP_INTEGRATION=1 pytest tests/integration/test_modes.py -k local -v
```

## Spectate Mode — Watch the Tests Live on Screen

Set `CEP_SPECTATE=1` to run the integration tests with visible browsers
on your desktop.  Every Playwright action is slowed down, and vision
highlight boxes linger so you can follow what is happening.

This requires a working X11 or Wayland display — either a local desktop
session or SSH with X11 forwarding (`ssh -X`).

```bash
# The nicest show — just the vision tests
CEP_SPECTATE=1 pytest tests/integration/test_modes.py -k "tc_vision and local" -v

# All local tests
CEP_SPECTATE=1 pytest tests/integration/test_modes.py -k local -v
```

You can tune the speed with environment variables:

```bash
# Slower — more time to watch each step
CEP_SLOW_MO=800 CEP_VISION_HIGHLIGHT_MS=3000 CEP_SPECTATE=1 pytest tests/integration/test_modes.py -k "tc_vision and local" -v

# Faster — just a quick glance
CEP_SLOW_MO=200 CEP_VISION_HIGHLIGHT_MS=1000 CEP_SPECTATE=1 pytest tests/integration/test_modes.py -k "tc_vision and local" -v
```

| Variable | Default (spectate) | Effect |
|----------|-------------------|--------|
| `CEP_SLOW_MO` | 400 | Milliseconds Playwright pauses between each action |
| `CEP_VISION_HIGHLIGHT_MS` | 2000 | How long the vision highlight box stays visible |
| `CEP_VNC` | (unset) | When set alongside `CEP_SPECTATE=1`, injects `--vnc` so the container uses Xtigervnc instead of forwarding the host display. Required on Wayland to keep vision tests passing. |

On a Wayland desktop, use `CEP_VNC=1` together with `CEP_SPECTATE=1`:

```bash
# Wayland: vision tests + spectate mode — connect manually with vncviewer
CEP_SPECTATE=1 CEP_VNC=1 pytest tests/integration/test_modes.py -k "tc_vision and local" -v
```

When `CEP_VNC=1` is set, `check_cep` prints the vncviewer connect command to
stderr. Open a second terminal and run it to watch the browser.
