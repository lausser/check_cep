# Debugging a Check

When a check fails and the HTML report doesn't tell the whole story: get more
log output, open a shell in the container, or watch the browser on your desktop.

The examples use a test in `/tmp/my-check`; replace it with yours.
What happens behind `--headed`: [Technical Details](TECHNICAL-DETAILS.md#how-headed-mode-works).

## Add `--debug` for Verbose Logging

```bash
python3 src/check_cep \
  --host-name testhost \
  --service-description MyCheck \
  --image ghcr.io/lausser/check_cep:latest \
  --probe-location local \
  --test-source local \
  --result-dest local \
  --test-artifact /tmp/my-check \
  --result-dir /tmp/my-check-results \
  --timeout 60 \
  --debug
```

This shows the full `podman run` command and container debug output.

## Use `--shell` to Enter the Container

```bash
python3 src/check_cep \
  --host-name testhost \
  --service-description MyCheck \
  --image ghcr.io/lausser/check_cep:latest \
  --probe-location local \
  --test-source local \
  --result-dest local \
  --test-artifact /tmp/my-check \
  --result-dir /tmp/my-check-results \
  --timeout 60 \
  --shell
```

Before the prompt appears, check_cep builds the check root exactly as a
check run does (all layers merged, archives extracted) and prints
`check root ready: /home/pwuser/tests (<run mode>)`. A merge error
prints its reason and exits 3 without opening a shell. From the shell you can
run Playwright manually:

```bash
cd ~/tests
npx playwright test --reporter=line
```

## Headed Mode — Watch Tests Live on Your Desktop

When a test fails and the HTML report doesn't tell the whole story, you can watch
Playwright drive a real browser window on your desktop. The `--headed` flag
forwards the display connection from the container to your host.

### Prerequisites

- A **Linux desktop session** (KDE Plasma, GNOME, Xfce, etc.)
- **Wayland** (modern default on Fedora, Ubuntu 22.04+, KDE 6): works out of the
  box — `check_cep` auto-detects `WAYLAND_DISPLAY` and mounts the Wayland socket
- **X11**: needs `xhost` installed (usually part of `xorg-x11-server-utils` or
  `x11-xserver-utils`) and the `DISPLAY` variable set

`check_cep` auto-detects which display server is active and configures the
container accordingly. Wayland is preferred when both are available.

### Watch a Test Run

```bash
python3 src/check_cep \
  --headed \
  --host-name testhost \
  --service-description MyCheck \
  --image ghcr.io/lausser/check_cep:latest \
  --probe-location local \
  --test-source local \
  --result-dest local \
  --test-artifact /tmp/my-check \
  --result-dir /tmp/my-check-results \
  --timeout 60
```

A Chromium window opens on your desktop, navigates to the target site, and you
can watch every click and assertion happen in real time. When the test finishes,
the window closes and `check_cep` produces its normal Nagios output.

> **Tip**: If your test runs too fast to follow, add `slowMo` to your
> `playwright.config.ts` to insert a delay between each Playwright action:
>
> ```typescript
> export default defineConfig({
>   use: {
>     launchOptions: {
>       slowMo: 500,   // 500ms pause between each action
>     },
>   },
> });
> ```

### Interactive Test Development with `--headed --shell`

The most powerful debug workflow: `--headed --shell` drops you into a bash shell
inside the container with the display connection already configured. Your test
directory is mounted at `~/tests` and a visible browser is available. This lets
you run tests manually, re-run individual tests, tweak selectors, and use the
Playwright UI tools — all while watching what happens in the browser.

```bash
python3 src/check_cep \
  --headed --shell \
  --host-name testhost \
  --service-description MyCheck \
  --image ghcr.io/lausser/check_cep:latest \
  --probe-location local \
  --test-source local \
  --result-dest local \
  --test-artifact /tmp/my-check \
  --result-dir /tmp/my-check-results \
  --timeout 300
```

Once inside the container shell:

```bash
# Run all tests with a visible browser
cd ~/tests
npx playwright test --headed --reporter=line

# Run a single test by name
npx playwright test --headed -g "has title"

# Step-through debugging with Playwright Inspector
# (opens a second window with pause/resume/step controls)
npx playwright test --headed --debug

# Open the Playwright Test Generator (codegen)
# Records your clicks and generates test code automatically
npx playwright codegen https://www.example.com
```

The **Playwright Test Generator** (`codegen`) is especially useful for writing
new tests: it opens a browser and a code panel side by side. As you click
through the website, it records your actions as Playwright test code that you
can copy into a `.test.ts` file.

### VNC Fallback for Wayland + Vision Tests (`--vnc`)

On most desktops `--headed` is all you need: the browser window opens natively on
your Wayland or X11 session. There is one exception:

> **Wayland + vision image-matching tests**
>
> When `--headed` forwards the Wayland socket into the container, Chromium
> activates its `--ozone-platform=wayland` compositing pipeline. That pipeline
> produces slightly different pixel values in CDP screenshots (`page.screenshot()`)
> compared to headless mode. Vision tests compare against reference images
> captured headlessly, so the pixel difference causes them to fail even though
> the test logic is correct.

The `--vnc` flag is the workaround. Instead of forwarding the host's Wayland
socket, the container starts an internal Xtigervnc server (X11 + VNC in one
process) and Chromium connects to it. Because Chromium uses the X11 rendering
path, CDP screenshots match the headless reference images and vision tests pass.
The container publishes the VNC server on `127.0.0.1:5900`; connect to it with
a VNC viewer on the host to watch the browser.

```bash
# 1. Start the test with --vnc  (the hint appears on stderr)
python3 src/check_cep \
  --headed --vnc \
  --host-name testhost \
  --service-description MyCheck \
  --image ghcr.io/lausser/check_cep:latest \
  --probe-location local \
  --test-source local \
  --result-dest local \
  --test-artifact /tmp/my-check \
  --result-dir /tmp/my-check-results \
  --timeout 60

# 2. In a second terminal, connect to the VNC server
vncviewer SecurityTypes=None 127.0.0.1::5900
```

`check_cep` prints `VNC: connect with: vncviewer SecurityTypes=None 127.0.0.1::5900`
to stderr before the container starts, so you know when to connect. Xtigervnc
takes about 4 seconds to start; the VNC viewer may need to reconnect once.

**When to use `--headed` vs `--headed --vnc`:**

| Situation | Use |
|-----------|-----|
| Debugging any test on Wayland or X11 | `--headed` |
| Vision tests on Wayland (screenshots must match headless) | `--headed --vnc` |
| Interactive shell (`--shell`) | `--headed --shell` (VNC not supported with `--shell`) |
| X11 desktop (no Wayland) | `--headed` (VNC unnecessary) |

**Host requirement**: `tigervnc` must be installed for the VNC viewer
(`dnf install tigervnc` on Fedora, `apt install tigervnc-viewer` on Debian/Ubuntu).
The container already includes `tigervnc-standalone-server`.

### Error Messages

If the environment doesn't support headed mode, `check_cep` exits UNKNOWN:

| Message | Fix |
|---------|-----|
| `--headed requires WAYLAND_DISPLAY or DISPLAY to be set` | Run from a desktop terminal, not an SSH session |
| `--headed: X11 socket /tmp/.X11-unix/X0 not found` | Your X server isn't running; log in to a graphical desktop |
| `--headed requires xhost to be installed (X11 mode)` | Install `xorg-x11-server-utils` (Fedora) or `x11-xserver-utils` (Debian) |
| `crun: make '…/overlay/…/merged' private: Permission denied` | See [Installing](INSTALL.md#permission-denied-making-overlay-merged-private) |

### When to Use Headed Mode (and When Not To)

**Good uses:**
- Debugging a flaky test — watch what happens visually
- Writing a new test — iterate with `--headed --shell` and `playwright codegen`
- Investigating timing issues — see if the page loaded before the assertion ran
- Step-through debugging with Playwright Inspector (`--debug`)
- Cookie consent banners and popups — see what's blocking your selectors

**Not appropriate for:**
- Production monitoring (headless is the default for a reason)
- CI pipelines (no display)
- Automated test runs (adds overhead and requires a desktop session)

> **Next step — writing your own tests**: For advanced test authoring
> including the `check-cep-vision` API, persistent template images,
> regions, click offsets, and choosing between DOM and vision selectors,
> see [WRITING-TESTS.md](WRITING-TESTS.md).
