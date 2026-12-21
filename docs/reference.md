# Reference

Options, output and behaviour of the `check_cep` plugin. For ready-made
Naemon definitions see [Monitoring configuration](monitoring.md).

- [Command line options](#command-line-options)
- [Exit codes](#exit-codes)
- [Performance data](#performance-data) and [thresholds](#thresholds)
- [Test layers](#layers)
- [Result files](#result-files)
- [Secrets and `--environ`](#secrets-and---environ)
- [Proxies](#container-environment-and-proxies)

## Command Line Options

### Required Arguments

| Argument | Description |
|----------|-------------|
| `--host-name` | Naemon `$HOSTNAME$` macro |
| `--service-description` | Naemon `$SERVICEDESC$` macro |
| `--image` | Container image name with tag |
| `--probe-location` | A free label for the place the check runs from, e.g. `datacenter-eu` |

### Common Options

| Argument | Default | Description |
|----------|---------|-------------|
| `--test-source` | `local` | `local` or `s3` |
| `--result-dest` | `local` | `local` or `s3` |
| `--logging` | `none` | `none` or `loki` |
| `--test-artifact` | `$OMD_ROOT/etc/check_cep/tests/%h/%s` (`./etc/…` without `OMD_ROOT`) | Test layer: directory or `.tgz`/`.tar.gz` (local), `/bucket/key.tgz` (S3). Repeatable for local sources; merged in order, later wins. Supports `%h`/`%s`. See [Layers](#layers) |
| `--test-dir` | — | Deprecated single test directory (supports `%h`/`%s`); mutually exclusive with `--test-artifact` |
| `--environ NAME[=VALUE]` | — | Pass an environment variable to the test container in every mode (repeatable). Values are masked as `***` in the output, except `CEP_LOCALE` and `CEP_TIMEZONE`. See [Secrets](#secrets-and---environ) |
| `--result-dir` | `$OMD_ROOT/var/tmp/check_cep/%h/%s` (`./var/…` without `OMD_ROOT`) | Host-side result directory. Supports `%h` (hostname), `%s` (service), `%t` (Unix epoch of process start — creates a new directory per run) |
| `--report-retention` | off | Delete run directories older than this duration after each run (e.g. `24h`, `168h`). Requires `%t` in `--result-dir`. |
| `--timeout` | `60` | Budget of the whole run in seconds, at least `5` (not for `--shell`/`--authoring`). See [Time budget](#time-budget) |
| `--memory-limit` | `2g` | Container memory limit |
| `--debug` | off | Verbose logging |
| `--shell` | off | Interactive bash shell |
| `--headed` | off | Headed browser on your desktop (Wayland/X11 auto-detected, debug only) |
| `--browser` | `chromium` | `chromium` or `lightpanda` ([experimental](how-it-works.md#lightpanda-browser-experimental)) |
| `--report-url` | — | URL template for the Report link in the output, see [Report viewer](report-viewer.md#plugin-options) |
| `--history-url` | — | URL template for a History link after it |
| `--href-target` | `_blank` | HTML target of these links |
| `--authoring` | off | AI-assisted test authoring session, see [AI authoring](ai-authoring.md) |
| `--opencode-config FILE` | — | Extra AI providers and models for `--authoring` |
| `--version` | — | Print the plugin version |
| `--warningx LABEL=RANGE` | — | WARNING if a perfdata value breaches RANGE (Nagios range syntax). Repeatable; a LABEL with `*` is a regular expression; an exact LABEL beats a regex, else the longest regex wins. See [Thresholds](#thresholds) |
| `--criticalx LABEL=RANGE` | — | Same, CRITICAL |
| `--vnc` | off | VNC fallback for headed mode — use with `--headed` on Wayland when vision tests must match headless references (see [VNC Fallback](debugging.md#vnc-fallback-for-wayland--vision-tests---vnc)) |

### Remote sources, results and logs

| Argument | Description |
|----------|-------------|
| `--s3-endpoint`, `--aws-access-key-id`, `--aws-secret-access-key` | S3 access for `--test-source s3` / `--result-dest s3` |
| `--s3-report-bucket`, `--s3-report-path`, `--s3-report-url` | Where reports go in S3, and the URL they are reachable at |
| `--testscripts-cache` | Host-side cache directory for test scripts from S3 |
| `--loki-endpoint`, `--loki-user`, `--loki-password`, `--loki-proxy` | Log shipping with `--logging loki` |
| `--registry-username`, `--registry-password` | Login to pull the image from a private registry |

## Exit Codes

| Exit Code | Meaning |
|-----------|---------|
| 0         | OK — all tests passed |
| 1         | WARNING — tests passed but stderr was found |
| 2         | CRITICAL — test failure, timeout, or OOM |
| 3         | UNKNOWN — configuration error, missing files |

## Time budget

`--timeout N` is the budget of the whole run: check_cep returns within `N`
seconds, with the report written and no container left behind. `N` must be at
least `5`. Keep it below the monitoring core's check timeout
([Intervals and timeouts](monitoring.md#intervals-and-timeouts)).

| When (N = 60) | What happens |
|---|---|
| ≈ 51 s | the test budget `N − min(10, N/3)` is used up: Playwright is interrupted. The report and `steps.json` are still written and the output shows file, line and code of the stuck step |
| ≈ 54 s | a test that ignores the interrupt (an endless loop) is killed; there is no report |
| ≈ 58 s | Podman removes the container if it is still running (`N − 2`) |
| ≤ 60 s | check_cep prints the result |

Reading the status:

- `CRITICAL - test S timed out`: the test was running when the time ran out.
- `UNKNOWN - test S: timed out before the test started`: fetching the tests
  used up the budget, or Podman ended the run before the test began.
- A result that was already known when Podman ended the run keeps its status,
  with the extra line `RESULT UPLOAD OR LOG SHIPPING DID NOT FINISH WITHIN
  --timeout`. Old reports that could not be deleted in time add
  `REPORT CLEANUP DID NOT FINISH WITHIN --timeout`; the status stays.

A timeout in your Playwright config (`timeout`, `test.setTimeout()`) that is
shorter than the budget still applies; a longer one does not extend it.

Limits: pulling the image and logging in to the registry happen before the
container starts and are not bounded by `--timeout`; pull the image once
beforehand. Use plugin and image of the same release: an older image does not
send the progress lines, so a run that Podman ends is always UNKNOWN.

## Performance Data

Each successful run produces by default these metrics in the Nagios perfdata:

| Metric | Unit | Description |
|--------|------|-------------|
| `test_duration` | ms | Playwright test execution time |
| `run_duration` | s | Total wall-clock time of the run |
| `podman_cpu_usage` | s | Total CPU seconds consumed |
| `podman_peak_cpu` | % | Peak CPU utilization |
| `podman_memory_current` | B | Memory at container exit |
| `podman_memory_peak` | B | Peak memory usage |
| `podman_io_bytes_read` | B | Disk I/O read (only if the `io` controller is delegated) |
| `podman_io_bytes_write` | B | Disk I/O written (only if the `io` controller is delegated) |
| `podman_oom_killed` | 0/1 | Whether the container was OOM-killed |

Every value with the unit `%` (such as `podman_peak_cpu`, or a percentage a
test prints) carries min `0` and max `100` in the perfdata, e.g.
`'podman_peak_cpu'=37.5%;;;0;100`.

Every label check_cep generates is lowercase ASCII snake_case (`a-z`, `0-9`,
`_`): `open_product_page`, `leave_as_auswaehlen_empty` (`ä ö ü ß` become
`ae oe ue ss`). With several tests in one run, the duration is
`<name>_test_duration`. Labels a test prints itself with `NagiosPerfData:` are
never converted.

Using Playwright's `test.step()` to group actions in your test produces
additional per-step duration metrics automatically.  See
[Writing tests](writing-tests.md#structuring-tests-with-teststep)
for details.

### Thresholds

`--warningx LABEL=RANGE` and `--criticalx LABEL=RANGE` turn a passing run
WARNING or CRITICAL when a perfdata value breaches a limit, without
touching the test. Example for the hosted demo portal
(`DEMOHOST/DEMOPORTAL`, test in `demo-portal/check/`): warn above 20 s,
critical above 40 s for the whole test, and critical when the `login`
step takes longer than 5 s:

```bash
check_cep --host-name DEMOHOST --service-description DEMOPORTAL ... \
  --warningx test_duration=20000 --criticalx test_duration=40000 \
  --criticalx login=5000
```

RANGE uses the Nagios plugin range syntax. Values are compared in the unit
in which they are printed (`ms` for steps and `test_duration`, `s` for
`run_duration`, `B` for memory); there is no unit conversion.

| RANGE | Alerts when the value v … |
|-------|---------------------------|
| `10` | v < 0 or v > 10 |
| `10:` | v < 10 |
| `~:10` | v > 10 |
| `10:20` | v < 10 or v > 20 |
| `@10:20` | 10 ≤ v ≤ 20 (inside, bounds included) |

Numbers are digits with an optional sign and an optional fraction after a
point (`-5:5`, `0.5:1.5`). Everything else is malformed, for example `:10`,
`~:`, `@` alone, `1e3`, `.5`, `5.`, `10k`, `20:10` (start > end) or `-5`
(the bare form starts at 0).

**Labels** are matched against the perfdata labels as printed, case-
sensitively, the same way as in the `check_*_health` plugins
(Monitoring::GLPlugin):

- A LABEL containing `*` is a **regular expression** (Python `re`, which
  covers the Perl syntax in common use), matched unanchored like Perl's
  `$label =~ /LABEL/`: `'submit.*'`, `'^order.*'`. Mind that `c*` alone
  means "zero or more c" and matches every label; write `c.*` or `'^c.*'`.
- Any other LABEL matches only the identical label.
- For each label and each option, an exact LABEL wins over a regular
  expression; otherwise the longest matching regular expression applies.
  On a tie, the later rule on the command line applies. Apart from that
  the order does not matter:

```bash
  --warningx 'submit.*=3000' --warningx 'submit_and_approval=10000'
```

Quote the rule for the shell. One pair of quotes around the label is
removed (`'login.*'=5000`); the rule is split at the last `=`. An invalid
regular expression is a malformed rule.

**Output.** Every item a rule applies to carries the limits in the standard
perfdata fields, for graphers: `'test_duration'=45000ms;20000;40000`,
`'login'=6200ms;;5000`, `'podman_peak_cpu'=37.5%;80;95;0;100`. When a threshold raises the status, only the status
word of the first line changes, and the long output starts with one line per
breached value:

```
CRITICAL - test DEMOPORTAL succeeded | 'login'=6200ms;;5000 ... 'test_duration'=45000ms;20000;40000 ...
CRITICAL - login=6200ms (critical range 5000)
CRITICAL - test_duration=45000ms (critical range 40000)
<the usual long output>
```

**Rules of precedence.**

- Thresholds only raise a passed run (OK → WARNING/CRITICAL, WARNING →
  CRITICAL). A failed run stays CRITICAL and a broken run stays UNKNOWN,
  with unchanged output; only their perfdata carries the limits.
- A malformed rule ends the check with UNKNOWN before any container starts,
  naming the rule (`UNKNOWN - --criticalx test_duration=40k: invalid
  threshold range '40k'`).
- A rule whose label matches nothing has no effect and leaves no trace.
- A value that is not a finite number (for example `1..2` from a malformed
  annotation) is evaluated and printed as `0` when a rule applies to it;
  without a matching rule it is printed as before.

## Layers

`--test-artifact` is repeatable. Each value is a *layer*: a directory or a
`.tgz`/`.tar.gz` archive. check_cep merges the layers, in command-line order,
into one tree, the check root `/home/pwuser/tests` inside the container:

- For the same relative path, the later layer wins; directories merge
  recursively; dotfiles are included. With `--debug`, every override is
  logged (`override: playwright.config.ts layer 2 wins over layer 1`).
- `%h` (host name) and `%s` (service description) are expanded in every
  value, so one Naemon command can serve every service.
- The sources are mounted read-only and never modified. The merged tree is a
  writable copy per run (tests may write into it, e.g.
  `playwright/.auth/user.json`) and is discarded after the run.
- The run mode is decided on the merged tree, never on a single layer.
- Layers are local only. `--test-source s3` takes exactly one
  `--test-artifact`. `--authoring` mounts no layers: it takes at most one
  `--test-artifact` directory as its workspace and refuses archives or
  several artifacts.
- Without `--test-artifact`, the implicit default
  `$OMD_ROOT/etc/check_cep/tests/%h/%s` (or the deprecated `--test-dir`) is
  the only layer.
- Layers have no roles; only their order matters. Typical arrangements:
  - *enterprise → project → service*: a shared layer with
    `playwright.config.ts`, `tsconfig.json` and helpers; a project layer;
    the service's tests.
  - *final override layer*: a last, probe-specific layer that replaces one
    file, e.g. a `playwright.config.ts` with this probe location's proxy.
  - *single layer*: one directory or archive, as before.
- `package.json` and `node_modules` in a layer are ignored; only the packages
  in the image are available.

A misconfigured layer gives UNKNOWN before or instead of a test run: a
missing path or an unsupported type (`--test-artifact #2 (<path>): does not
exist`), a corrupt or unsafe archive, a symbolic link pointing outside the
tree, a file in one layer where another has a directory (`type conflict at
functions`), or a merged tree without tests.

A Naemon service with a shared layer: [Shared test code](monitoring.md#shared-test-code).

## Result Files

After a run, the result directory contains:

```
/tmp/my-check-results/
  steps.json              # Structured test results (durations, errors, stdout/stderr)
  test-meta.json          # Runtime metadata (hostname, status, duration, timestamp)
  playwright-report/
    index.html            # Interactive HTML report — open in a browser
  test-results/           # Screenshots and traces (on failure)
```

All files are owned by the user who called `check_cep` — not by a container
internal uid. See [File ownership](how-it-works.md#file-ownership-in-local-mode) for
details.

### View the HTML Report

```bash
xdg-open /tmp/my-check-results/playwright-report/index.html
# or on macOS:
open /tmp/my-check-results/playwright-report/index.html
```

### Inspect test-meta.json

```bash
cat /tmp/my-check-results/test-meta.json
```

```json
{
    "started": "1772635407",
    "finished": "1772635413",
    "hostname": "testhost",
    "servicedescription": "MyCheck",
    "exitcode": 0,
    "duration": "6.513",
    "probe_location": "local",
    "status": "OK",
    "layers": [
        {"position": 1, "path": "/tmp/my-check", "type": "directory"}
    ],
    "versions": {
        "plugin": "0.34.0",
        "image": "0.34.0",
        "playwright": "1.65.2",
        "chrome": "159.0.8154.107"
    }
}
```

`layers` lists the test layers in merge order with their host paths (for S3:
`s3:/<bucket>/<key>`). Both `started` and `finished` are Unix epoch integer strings. `started` reflects
the host-side `check_cep` process start time; `finished` is when the container
wrote the file. The directory name matches `started` when `%t` is used.
`versions` names the plugin, the image, its Playwright and the image's Google
Chrome (used only by tests with `channel: 'chrome'`); a value that cannot be
determined is `"unknown"`.

### Inspect steps.json

`steps.json` contains the full Playwright JSON reporter output — test durations,
individual step timings, stdout, stderr, and error messages. This is the primary
data source for the performance data (`'test_duration'=...`) in the Nagios output.

### Per-Run Directories with `%t`

Add `%t` to `--result-dir` to create an isolated, timestamped directory for each
run instead of overwriting results from previous runs:

```bash
check_cep \
  --host-name DEMOHOST \
  --service-description DEMOPORTAL \
  --result-dir /omd/sites/cep/var/tmp/check_cep/%h/%s/%t \
  --report-url http://cep-host/reports/%h/%s/%t/playwright-report/index.html \
  ...
```

Each run creates a directory named after the Unix epoch of its start time
(e.g. `/omd/.../DEMOPORTAL/1710763200/`), keeping all runs independent.

To automatically delete old run directories, add `--report-retention`:

```bash
# Keep only the last 24 hours of reports; delete everything older
check_cep \
  --result-dir .../check_cep/%h/%s/%t \
  --report-retention 24h \
  ...
```

Cleanup runs after each check, deleting oldest-first, and always stops with at
least 10 seconds remaining before the plugin timeout.

## Secrets and `--environ`

Tests read secrets from `process.env`. `--environ` passes a variable into the
test container in **every** mode — scheduled checks, `--shell`, `--headed`,
`--vnc` and `--authoring` (repeatable):

| Form | Effect |
|---|---|
| `--environ APP_PASSWORD` (bare) | forwards the value check_cep itself has in its environment; unset → UNKNOWN before the container starts |
| `--environ APP_PASSWORD=s3cret` (explicit) | sets the value byte-for-byte (spaces, quotes, `=`, newlines) |
| `--environ APP_PASSWORD=` | sets the empty string (not masked) |

The last occurrence of a name wins. Only named variables reach the container;
nothing from the host environment is forwarded implicitly.

**Recommendation**: put the secret into the environment of check_cep and use
the bare form — then the value never appears on any command line. How to do
that on a monitoring server, with the value kept in the Naemon vault:
[A password](monitoring.md#a-password).

### Browser language and time zone

`CEP_LOCALE` (a language tag, e.g. `en-US`) and `CEP_TIMEZONE` (an IANA name,
e.g. `UTC`) are ordinary `--environ` variables with a meaning by convention:

| Mode | Effect |
|---|---|
| `--authoring` | names the value the session and the new test use; the intent file's `## Browser` section wins over it. See [Language and time zone](ai-authoring.md#language-and-time-zone) |
| a check | replaces the value written in the test, each variable on its own: `--environ CEP_LOCALE=en-US` |

- An empty value counts as not set.
- A test that does not read them is not affected. Authored tests read them;
  in your own tests use
  [this pattern](writing-tests.md#browser-language-and-time-zone).
- check_cep does not check the values of a check run; Playwright rejects an
  invalid one and the check turns CRITICAL. Whoever overrides a test's
  language is responsible for its labels still matching.
- They are not secrets, so the output shows them unmasked.

### Secret exposure model

| Where a value can be seen | Bare `--environ NAME` | Explicit `--environ NAME=VALUE` |
|---|---|---|
| check_cep's own command line (`ps`, visible to **all** local users) | not visible | **visible** — unavoidable, documented |
| Container runtime command line (`ps`, all users) | not visible | not visible (FR-004) |
| Plugin debug log (`--debug`) | not visible | not visible (FR-004) |
| Process/container environment (`/proc/<pid>/environ`, `podman inspect`; same user or root only) | visible | visible |
| Nagios status line and long output (GUI, notifications, history) | masked (FR-009) | masked (FR-009) |
| Playwright reports, traces, screenshots, videos | test author's responsibility | test author's responsibility |

The plugin's own credentials (`--aws-access-key-id`,
`--aws-secret-access-key`, `--loki-password`, `--registry-password`) follow
the explicit-form column: they are passed to podman by name only (the
registry login reads the password from stdin), never logged, and masked in
the output.

### Output masking

Every non-empty `--environ` value (except `CEP_LOCALE` and `CEP_TIMEZONE`) and
plugin credential is replaced by `***` in the Nagios status line and long
output (including container output forwarded with `--debug`). Perfdata and the
files in the results directory are not masked. Masking replaces *every* occurrence, so a short or common
value (`1`, `admin`, `true`) also masks unrelated text — use distinctive
values. Values typed into pages or printed by tests can still appear in
traces, screenshots, videos and HTML reports, which masking does not cover.

### Reserved names

check_cep sets these variables itself; `--environ` rejects them with UNKNOWN
(`--environ NAME: reserved, check_cep sets this variable itself`):

- exact names: `TEST_SOURCE`, `RESULT_DEST`, `LOGGING`, `PWTIMEOUT`,
  `PROBE_LOCATION`, `TESTIDENT`, `TERM`, `FORCE_COLOR`, `CEP_STARTED`,
  `DEBUG`, `HEADED`, `BROWSER`, `REPORT_PATH`, `CEP_SLOW_MO`,
  `CEP_VISION_HIGHLIGHT_MS`, `CEP_PLUGIN_VERSION`,
  `PLAYWRIGHT_MCP_HEADLESS`, `CEP_KNOWLEDGE_FILE`, `CEP_HOST_LOCALE`,
  `CEP_HOST_TIMEZONE`
- prefixes: `NAGIOS_`, `TEST_ARTIFACT`, `S3_`, `AWS_`, `LOKI_`

The display variables (`DISPLAY`, `WAYLAND_DISPLAY`, `XDG_RUNTIME_DIR`,
`XAUTHORITY`) are not reserved, but in `--headed`/`--vnc` mode the plugin's
own values win. `OPENCODE_CONFIG` is allowed; with `--authoring
--opencode-config` the overlay path wins. With `--authoring`,
`--environ OPENCODE_MODEL=<provider>/<model>[#<variant>]` makes that model
opencode's default in the shell; a model that does not resolve only warns
there, while an unattended `cep_authoring` run stops with exit code 2. See
[Other AI models](ai-authoring.md#other-ai-models) and the
[exit codes of an unattended run](ai-authoring.md#exit-codes-of-an-unattended-run).

### Container environment and proxies

The container environment has exactly three sources: the image defaults
(plus `container`, `HOSTNAME` and `HOME`, which podman always sets), the
variables check_cep sets itself, and the `--environ` names. Every
`podman run` gets `--http-proxy=false --env-host=false`, so podman no longer
forwards host proxy variables (`http_proxy`, `https_proxy`, `ftp_proxy`,
`no_proxy`, either case) or a site's `env_host = true` environment.

A check behind a proxy names it explicitly:

1. **Traffic to the application under test** (the browser and Playwright's
   `request` fixture): set `use.proxy` in `playwright.config.ts`, preferably
   in a shared layer or a probe-specific final override layer. `bypass`
   replaces `NO_PROXY`; credentials come from `--environ`:

   ```ts
   use: {
     proxy: {
       server: 'http://proxy.corp:3128',
       bypass: 'localhost,.corp',
       username: process.env.PROXY_USER,
       password: process.env.PROXY_PASSWORD,
     },
   },
   ```

   This covers the browser and the `request` fixture, not plain Node
   `fetch()` in test code. Whether `use.proxy` reaches `--browser lightpanda`
   is unverified.
2. **Everything outside Playwright** — the S3 source/destination (boto3) and
   your own `fetch()`/`http` calls: `--environ HTTPS_PROXY --environ NO_PROXY`
   (and `HTTP_PROXY` if needed). Node ignores proxy variables by default, so
   own `fetch` calls need explicit proxy handling in the test code. Loki keeps
   its dedicated `--loki-proxy`.
