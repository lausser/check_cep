# Debugging a Test

For test writers at a desktop: get more log output, open a shell in the
container, or watch the browser. A service is red on a monitoring server and you
only have SSH? Start with [Troubleshooting](troubleshooting.md).

The examples use a test in `/tmp/my-check`; replace it with yours.
What happens behind `--headed`: [Technical Details](how-it-works.md#how-headed-mode-works).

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

### Slow it down

Set `CEP_SLOW_MO` (milliseconds between actions) to slow a headed run down:

```bash
CEP_SLOW_MO=400 python3 src/check_cep … --headed --timeout 300
```

On Wayland, tests that match images also need `--vnc`; see
[Debugging](#vnc-fallback-for-wayland--vision-tests---vnc).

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
a VNC viewer on the host to watch the browser. The VNC screen is 1920x1080, so
the browser window with its toolbar and the whole 1280x720 page fit on it; the
page viewport stays the one the test sets.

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

The same works for `--authoring --vnc` and `--shell --vnc`: the session starts
the VNC server before the prompt, so the agent's exploration browser and
`npx playwright test --headed` appear on it.

If the browser looks stretched or squeezed, the viewer window is smaller than
the 1920x1080 screen and the viewer scales it without keeping the aspect ratio.
Switch the viewer to full screen (TigerVNC: F8 → Full screen) or turn its
scaling off (F8 → Options → Screen).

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
| `crun: make '…/overlay/…/merged' private: Permission denied` | See [Troubleshooting](troubleshooting.md#permission-denied-making-overlay-merged-private) |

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

## Recording Tests with Codegen

The fastest way to start a new test is to record your interactions.
Playwright's **codegen** tool watches what you do in the browser and
generates the corresponding test code in real time.

Inside a `--headed --shell` container session, run:

```bash
cep_codegen https://example.com
```

Or equivalently:

```bash
npx playwright codegen https://example.com
```

Two windows appear on your desktop:

1. **The browser** — navigate and interact with the target site as a
   normal user would.
2. **The Playwright Inspector** — shows the generated code as you click,
   type, and navigate.  Use the toolbar to:
   - **Record** — start/stop recording interactions
   - **Pick locator** — hover over elements to see Playwright's
     suggested selector
   - **Assert visibility / text / value** — add assertions without
     writing code

When you're done, copy the generated code from the Inspector into your
`*.test.ts` file.  The output is standard Playwright — wrap it in a
`test()` block, adjust selectors if needed, and you have a working test.

**Tip**: Codegen is especially useful for navigating complex forms,
cookie consent dialogs, and multi-step wizards where figuring out the
right selectors by hand would be tedious.  Record the flow first, then
refine the selectors and add assertions.
