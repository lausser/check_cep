# How It Works Inside

For the curious: what happens inside. You need none of this to use check_cep.

- [Building the image yourself](#building-the-image-yourself)
- [What happens during a run](#what-happens-during-a-run)
- [File ownership of results](#file-ownership-in-local-mode)
- [How headed mode works](#how-headed-mode-works)
- [Rootless Podman internals](#rootless-podman-internals)
- [Lightpanda browser](#lightpanda-browser-experimental)

## Building the Image Yourself

The usual way is `podman pull` of the published image (see
[Installing](install.md#3-get-the-container-image)). To build it from a clone of
this repository instead:

```bash
make image
```

This takes a few minutes on the first run (downloading browsers); later builds
are fast thanks to layer caching. The result is `localhost/check_cep:latest`:
pass that name to `--image`.

The Playwright version and the pinned base-image digest come from
`src/container/versions.env`, the release version from `VERSION`. `make image`
first runs `scripts/check-versions.py`, which fails when `versions.env`,
`src/container/package.json` and `package-lock.json` disagree on the Playwright
version, or `VERSION` differs from the plugin's `CEP_VERSION`.

Without `make`, pass all five build-args (the Dockerfile has no defaults):

```bash
. src/container/versions.env
podman build --target base \
  --build-arg PLAYWRIGHT_VERSION=$PLAYWRIGHT_VERSION \
  --build-arg PLAYWRIGHT_BASE_DIGEST=$PLAYWRIGHT_BASE_DIGEST \
  --build-arg CEP_VERSION=$(cat VERSION) \
  --build-arg VCS_REF=$(git rev-parse HEAD) \
  --build-arg BUILD_DATE=$(date -u +%Y-%m-%dT%H:%M:%SZ) \
  -t localhost/check_cep:latest src/container/
```

The image carries OCI labels (`org.opencontainers.image.version`, `.revision`,
`.created`, `.source`, `.title`) and `io.consol.check_cep.playwright.version`.

### Custom npm Dependencies

If your tests need additional npm packages (e.g. `@axe-core/playwright`), add
them to `src/container/package.json` and run `make package-lock` before
building; the Dockerfile installs from `package-lock.json` with `npm ci`.
Keep `@playwright/test` pinned to the exact version from `versions.env` —
the build fails otherwise.

## What Happens During a Run

1. `check_cep` creates the result directory
2. It starts a Podman container with:
   - your test directory mounted read-only as a layer, which `run.py` copies
     into the writable check root `/home/pwuser/tests` before each run
   - the result directory mounted read-write at `/home/pwuser/results`
3. Inside the container, `run.py` runs `npx playwright test`
4. Playwright writes `steps.json`, an HTML report, and (on failure) screenshots
5. The container fixes result file ownership (see below)
6. `check_cep` reads the results and prints a Nagios status line

## File Ownership in Local Mode

When `--result-dest local` is used, Podman mounts the result directory into the
container. Playwright runs as `pwuser` (a non-root user inside the image), so all
written files initially appear on the **host** owned by an unpredictable sub-uid
— typically a large number like `525287` — that is not your user:

```
-rw-r--r--. 1 525287 525287 2615 Mar  4 16:44 steps.json   ← hard to delete!
```

`check_cep` solves this automatically. Before the container exits,
`dest_local.py` runs:

```bash
sudo chown -R root:root ~/results
sudo chmod -R u+rwX,go+rX ~/results
```

**Why `chown root` works**: in rootless Podman, `root` inside the container maps
exactly to the uid of the user who invoked `podman run` on the host. So `chown
root` from inside the container transfers ownership to your user outside it.

After a successful run, result files are owned normally:

```
-rw-r--r--. 1 yourusername yourusername 2615 Mar  4 17:02 steps.json
```

This requires `pwuser` to have passwordless `sudo`, which the Dockerfile
configures via `/etc/sudoers.d/pwuser`.

## How Headed Mode Works

`check_cep` auto-detects the display server and configures the container:

**Wayland sessions** (modern default):

| Container setting | Purpose |
|-------------------|---------|
| `--volume $XDG_RUNTIME_DIR/wayland-0:…:ro` | Mounts the Wayland compositor socket into the container |
| `--env WAYLAND_DISPLAY=wayland-0` | Tells Chromium where to find the Wayland socket |
| `--env XDG_RUNTIME_DIR=/run/user/1001` | Points to the mounted socket directory |
| `--env PLAYWRIGHT_BROWSER_ARGS=…` | Injects `--enable-features=UseOzonePlatform --ozone-platform=wayland` so Chromium uses native Wayland rendering |

**X11 sessions** (fallback):

| Container setting | Purpose |
|-------------------|---------|
| `--volume /tmp/.X11-unix:/tmp/.X11-unix:ro` | Mounts the X11 unix socket |
| `--env DISPLAY=$DISPLAY` | Tells the browser which X display to connect to |
| `--volume ~/.Xauthority:/tmp/.Xauthority:ro` | X11 authentication cookie (if the file exists) |

Both modes also add:

| Container setting | Purpose |
|-------------------|---------|
| `--userns=keep-id:uid=1001,gid=1001` | Maps your host UID to `pwuser` inside the container, so the process can access the display socket |
| `--security-opt label=disable` | Disables SELinux labeling — the display socket cannot use `:z` relabeling since it's shared with the host |
| `--ipc=host` | Shares the host IPC namespace — Chromium uses MIT-SHM for fast rendering |

> **Note on Chromium vs Chrome**: The browser you see is **Chromium** (blue icon),
> not Google Chrome (multicolor icon). Playwright bundles its own Chromium build —
> it does not use your system browser. This is by design and ensures consistent
> test behavior.

### Browser Args Injection

When `PLAYWRIGHT_BROWSER_ARGS` is set by the host (e.g. with the Wayland Ozone
flags), the container generates a thin config wrapper (`_headed_config.ts` in the
results directory) that extends the user's `playwright.config.ts` and appends the
extra Chromium launch arguments. This means your test configs do not need any
display-specific flags — the container handles it transparently.

### File Ownership in Headed Mode

In headed mode, `--userns=keep-id` maps your host UID directly to `pwuser`
inside the container. Files written by `pwuser` already appear on the host with
your ownership — no `chown` needed. This differs from normal (headless) mode
where `chown root:root` inside the container transfers ownership to the host
user (see [File Ownership](#file-ownership-in-local-mode)).

## Rootless Podman Internals

Three separate Linux subsystems must cooperate for rootless Podman to work
correctly as an OMD site user. Each prerequisite fixes a failure in a different
layer of the stack.

### User namespaces and subordinate ID maps

Rootless Podman isolates containers using Linux user namespaces
(`clone(CLONE_NEWUSER)`). Inside the container, processes appear to run as a
range of UIDs (root at UID 0, `pwuser` at UID 1000, etc.). On the host these
map to a contiguous block of *subordinate* UIDs owned by the site user.

The kernel learns about this mapping from `/etc/subuid` and `/etc/subgid`.
`usermod --add-subuids` appends the entry. `newuidmap(1)` and `newgidmap(1)`
(setuid helpers, part of `shadow-utils`) then write the actual
`/proc/self/uid_map` inside the new namespace. Without a subuid entry the
kernel refuses the `uid_map` write and Podman aborts before the container
even starts.

The range `100000–165535` (65536 entries) is the conventional default. It is
wide enough to map a full 16-bit UID space inside the container and avoids
collisions with real system UIDs (< 1000) and typical user UIDs (1000–60000).

### Systemd linger and the user session unit

Podman's cgroup v2 support relies on the *systemd user bus*
(`/run/user/UID/bus`), which is only available when `user@UID.service` is
running. Normally systemd starts this unit when the user opens a session and
stops it when the last session ends.

`loginctl enable-linger cep` creates a marker in `/var/lib/systemd/linger/`
that causes `systemd-logind` to start `user@UID.service` at boot and keep it
alive indefinitely — regardless of whether the user is logged in. Without
linger, a Naemon check running as `cep` via `sudo -u cep` or `su -s /bin/sh`
has no systemd session, Podman falls back to the raw `cgroupfs` driver, and
cgroup v2 resource tracking is unreliable.

### Cgroup controller delegation and io.stat

This is the subtlest of the three. Cgroup v2 uses a *controller delegation*
model: a parent cgroup explicitly lists which resource controllers it passes
down to children by writing to `cgroup.subtree_control`. A controller that is
not listed there is simply absent from all descendant cgroups — the
corresponding pseudo-files (`io.stat`, `cpu.stat`, etc.) do not exist.

The delegation chain for the site user looks like this:

```
/sys/fs/cgroup/                         ← root cgroup (kernel-managed)
  └── user.slice/                        ← all user sessions
        └── user-999.slice/              ← sessions for uid 999 (cep)
              └── user@999.service/      ← the user manager itself
                    └── app.slice/       ← transient container cgroups land here
                          └── libpod-<ID>.scope/
```

Systemd reads `Delegate=` from the unit file and writes those controller names
into `cgroup.subtree_control` when it starts the unit. The stock
`user@.service` in most distributions ships with:

```
Delegate=pids memory cpu
```

This is intentionally conservative — `io` throttling interacts with the block
layer and can degrade I/O performance if misused, so upstream chose not to
delegate it by default.

The consequence: `io.stat` does not exist anywhere in the
`user-999.slice/` subtree. `check_cep` detects this and leaves out the two
`podman_io_bytes_*` perfdata values; all other metrics are collected as usual.

The drop-in `/etc/systemd/system/user@.service.d/delegate.conf` overrides the
`Delegate=` line for every user session on the host. After
`systemctl daemon-reload` + `systemctl restart user@999.service`, systemd
writes `cpuset cpu io memory pids` into
`/sys/fs/cgroup/user.slice/cgroup.subtree_control` and propagates it down the
slice tree, making `io.stat` available inside every container cgroup created
under that user session.

Note that `Delegate=` is *additive across drop-ins* only within a single
`[Service]` section — it does **not** merge with the base file. The drop-in
must therefore list the complete desired set, not just `io`.

`cpuset` is included so that Podman can honour CPU-pinning requests
(`--cpuset-cpus`); it is a no-op if unused.

### keep-id and directory traverse bits

`--headed`, `--vnc`, and `--authoring` pass `--userns=keep-id:uid=1001,gid=1001`.
That maps the user who runs `check_cep` to `pwuser` (uid 1001) inside the container, and
maps **container root** to the first subordinate UID from `/etc/subuid`.

`crun` then has to `mount --make-private` the overlay `merged` directory under
`$OMD_ROOT/.local/share/containers/storage/`. The process doing that mount is
the subuid, not the site user. Linux directory traverse (`x`) is required on
every path component from `/` down to that store.

A site home of `750` (`rwxr-x---`) lets the site *group* through and blocks
everyone else. Podman's default `700` on `.local/share/containers/…` blocks
even the group. The subuid is in neither set, so the mount fails with
`OCI permission denied` and the container never starts.

There is no Podman/check_cep flag that disables this walk: keep-id *means*
container root is a subuid. What you can change is **where** the overlay
lives, or **who** may traverse there:

- relocate `graphroot` / `rootless_storage_path` off `$OMD_ROOT` (preferred
  when the site home must stay `700`/`750`);
- POSIX ACL `u:<first-subuid>:--x` on the path (`setfacl`), unix mode
  unchanged;
- or `chmod o+x` on the chain if policy allows execute-for-other.

The operator-facing steps live under
[Permission denied making overlay merged private](troubleshooting.md#permission-denied-making-overlay-merged-private).

## Lightpanda Browser (Experimental)

> **Work in progress — no guarantees.**  Lightpanda is an alternative
> headless browser engine that promises 9x less memory and 11x faster
> execution than Chromium for DOM-only workloads.  CDP compatibility is
> still incomplete, so it only works for really simple web pages today.
> If it doesn't work for your test, use Chromium (the default).
>
> The container ships Lightpanda **1.0.7** (native binary, pinned in
> `src/container/Dockerfile`). The capability notes below were verified on
> 0.3.4; on 1.0.2, 1.0.5 and again on 1.0.7 the integration lane
> (navigation/DOM queries, failure, timeout and syntax verdicts) passes
> unchanged. `tc_pass` is still an expected failure on 1.0.7.

### What Works

Single navigation + read-only DOM queries, and the failure/timeout verdict
paths (a failing assertion or a timeout produces the same Nagios verdict as
Chromium):

```typescript
test('simple page check', async ({ page }) => {
  await page.goto('https://example.com');
  await expect(page.locator('h1')).toContainText('Example Domain');
  await expect(page.locator('p').first()).toContainText('documentation examples');
});
```

Integration coverage (see `FIXTURES_LIGHTPANDA` in
`tests/integration/test_modes.py`): a passing read-only check (`tc_lp_pass`),
a syntax-error check (`tc_syntax`), a failing-assertion check (`tc_fail`), and
a timeout check (`tc_timeout` → `CRITICAL - ... timed out` within its limit).

### What Now Works on 0.3.4 (that didn't before)

- **Text input fills.** `page.locator('#text').fill('hello')` writes the DOM
  value on 0.3.4 (confirmed via `page.evaluate`) — the old 0.2.6 "`fill()`
  crashes" note is obsolete for text/password fields.
- **Clicks work on simple/static pages.** A plain `locator.click()` that
  navigates works on a lightweight page — e.g. clicking the link on
  `example.com` navigates. This matches the official `lightpanda-io/demo`, whose
  Playwright example clicks `getByText('Campfire Commerce')` on its own static
  demo site.

### What Does NOT Work Reliably

Verified against **0.3.4** (spec 018), cross-checked against the Lightpanda
changelog and demo:

- **`locator.click()` HANGS on complex / JS-heavy pages.** On a real app page
  (e.g. `practice.expandtesting.com`) the element is *found* (count = 1) but
  Playwright's click actionability handshake never completes and the action
  times out. Simple pages click fine; heavy framework pages do not — this is why
  `tc_pass` and `tc_register_pass` stay Chromium-only. If your interactive check
  targets a heavy web app, keep it on Chromium.
- `page.locator(sel).fill(text)` on `<input type=number>` / `<input type=date>`
  — throws `InvalidStateError` (text-selection semantics). Plain text/password
  inputs are fine; these specific field types are not.
- `getByText(...)` / `expect(locator).toHaveValue(...)` — matcher results are
  unreliable on some pages (e.g. `getByText('More information')` matched 0 on
  `example.com` even though the link exists). Prefer CSS/id locators and assert
  against the page's own visible output.
- `page.goto()` a second time (multi-page flow)
- Vision matching (no rendering engine — permanent Chromium-only boundary)
- Headed mode (headless only)

A check the engine cannot handle still returns a verdict **within its time
limit** (a clear `CRITICAL`, no indefinite hang), so it never wedges monitoring.

> **Bottom line:** Lightpanda 0.3.4 genuinely improved — text fill and
> simple-page clicks work — but interactive checks against heavy web apps still
> hang on click actionability. Use Lightpanda for lightweight/static targets and
> read-mostly checks; keep heavy-app interaction on Chromium.

### Running with Lightpanda

```bash
python3 src/check_cep ... --browser lightpanda
```

No changes to your test files are needed — a monkey-patch redirects
Playwright's `chromium.launch()` to Lightpanda's CDP endpoint
transparently.

### Why This Matters

Should Lightpanda's CDP support mature, it could dramatically reduce
the resource footprint of check_cep monitoring.  A Chromium container
needs ~500 MB RAM; Lightpanda targets ~50 MB for the same DOM workload.
For monitoring setups running dozens of browser checks, this would be
a significant improvement.
