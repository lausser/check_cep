# Troubleshooting

A service is red or UNKNOWN. Everything here works over SSH.

What the four states mean: [Exit codes](reference.md#exit-codes). In short,
**CRITICAL** says the website failed the test, **UNKNOWN** says the check itself
could not run.

## First steps

1. Open the **Report** link of the service. It shows the failed step, the error
   and a screenshot of the page.
2. Run the check by hand, as the site user, with `--debug`:

   ```bash
   $OMD_ROOT/local/lib/nagios/plugins/check_cep \
     --host-name acme --service-description portal \
     --image ghcr.io/lausser/check_cep:0.30.0 --probe-location local --debug
   ```

   Add the options your service uses (`--environ`, `--test-artifact`, …).
3. Still unclear: replace `--debug` with `--shell` to get a prompt inside the
   container and run `npx playwright test --reporter=line` there.

## Messages and what to do

| You see | Cause | Fix |
|---|---|---|
| `CRITICAL - test … failed` with an `expect(...)` error | the website did not do what the test expects | open the report; if the website changed on purpose, update the test |
| `CRITICAL - … timed out` | the flow did not finish within `--timeout`; the long output is the runner's own: test name, file, line and code of the step that was stuck | is the website slow? Else raise [the timeouts](monitoring.md#intervals-and-timeouts) |
| `UNKNOWN - … timed out before the test started` | fetching the tests used up the budget, or Podman stopped the run before the test began (an older image gives this for every stopped run) | raise `--timeout`, or check the test source and the image; use plugin and image of the same release |
| `UNKNOWN - --timeout must be at least 5` | `--timeout` is too small to run a test | raise it, see [Time budget](reference.md#time-budget) |
| `UNKNOWN - authoring in progress for <service> (PID N)` | an AI authoring session holds the service | end the session with `exit` |
| `--environ NAME` with "bare form requires the host environment" | the variable is not set when the plugin starts: the command line lacks the `NAME='…'` assignment in front of the plugin | see [A password](monitoring.md#a-password) |
| `--environ NAME: reserved` | check_cep sets this variable itself | rename it, see [Reserved names](reference.md#reserved-names) |
| `--test-artifact #N (<path>): does not exist` | wrong path in the service definition | fix the path |
| `no *.test.ts/*.test.js found after merging N layer(s)` | the test folder is empty, or the file names do not end in `.test.ts` | check `etc/check_cep/tests/<host>/<service>/` |
| `Playwright configuration … matched no tests` | `testDir` or `testMatch` in the config selects nothing | fix the config |
| `UNKNOWN - --criticalx …: invalid threshold range` | typo in a threshold | see [Thresholds](reference.md#thresholds) |
| `OCI permission denied` on `…/overlay/…/merged`, with `'run_duration'=0s` | the site directory is not traversable for the container's user | [see below](#permission-denied-making-overlay-merged-private) |
| no I/O values in the performance data | the `io` cgroup controller is not delegated | [step 3 of the Podman setup](install.md#1-rootless-podman-setup-for-the-site-user) |
| the Report link shows as HTML text | Thruk escapes HTML in plugin output | run `setup-omd-site.sh`, or set `escape_html_tags=0` in `etc/thruk/cgi.cfg` |
| a problem with the report page itself | | [Report viewer troubleshooting](report-viewer.md#troubleshooting) |

The check works by hand but not from monitoring: you probably ran it with another
user, another environment or other options than the core does.

## Permission denied making overlay merged private

`--headed`, `--vnc`, and `--authoring` add `--userns=keep-id` so the container
user maps to the user who runs `check_cep` (display sockets, writable authoring
workspace). In an OMD site, run `--authoring` as the site user, or the scheduled
check may not be able to read the authored files. Headless scheduled checks do **not** use keep-id and are unaffected.

With keep-id, the container's root is a **subordinate UID** from `/etc/subuid`.
That UID must walk from `/` to Podman's overlay store:

```text
$OMD_ROOT/.local/share/containers/storage/overlay/<id>/merged
```

OMD site homes are typically mode `750` (group-executable, not world) and
Podman creates `.local/share/containers/…` as `700`. Neither grants `x` to
*other*, so the subuid cannot enter the path. `crun` then fails before the
container starts:

```text
Error: crun: make `$OMD_ROOT/.local/share/containers/storage/overlay/…/merged` private: Permission denied: OCI permission denied
```

Typical companion signs: Nagios `CRITICAL`, `'run_duration'=0s`,
`'podman_metric_collection_failed'=1`. The Playwright test never ran.

**Confirm** (as the site user):

```bash
namei -l "$OMD_ROOT/.local/share/containers/storage"
stat -c '%a %n' "$OMD_ROOT" "$OMD_ROOT/.local" \
  "$OMD_ROOT/.local/share" \
  "$OMD_ROOT/.local/share/containers" \
  "$OMD_ROOT/.local/share/containers/storage"
```

A last digit of `0` on any of those directories (no execute for other) is the
problem. `750` on `$OMD_ROOT` is the same hole: the site group can traverse,
the subuid is not in that group.

Many sites keep `$OMD_ROOT` at `700` or `750` **on purpose**. You do not have
to open it to the world. Pick one of the following; they all satisfy the
subuid traverse without making the site world-readable.

**Option A (preferred) — move rootless storage off the site home.**
Podman has no switch that turns keep-id's subuid walk off, but it *does*
let you put the overlay store on a path that is already traversable (the
usual reason `rootless_storage_path` exists is NFS homes; it works here
too). As the site user:

```bash
mkdir -p ~/.config/containers /var/tmp/containers-$USER
cat > ~/.config/containers/storage.conf <<EOF
[storage]
driver = "overlay"
graphroot = "/var/tmp/containers-$USER/storage"
EOF
# existing images live under $OMD_ROOT/.local/share/containers — either
# `podman system reset` (wipes them) or copy that tree to the new graphroot
podman info --format '{{.Store.GraphRoot}}'   # must print /var/tmp/…
```

`/var/tmp` is typically `1777`, so the subuid can walk to the new store.
`$OMD_ROOT` can stay `700`/`750`. Headless scheduled checks keep working;
`--headed`/`--vnc`/`--authoring` now look at the new graphroot.

**Option B — POSIX ACL for the one subuid, site mode unchanged.**
Container root is the *first* ID in the site user's `/etc/subuid` range.
Grant that UID execute on the path; `other` stays without `x`:

```bash
SUBUID=$(awk -F: -v u="$(id -un)" '$1==u {print $2; exit}' /etc/subuid)
# filesystem must be mounted with the `acl` option (ext4/xfs usually are)
setfacl -m "u:${SUBUID}:--x" \
  "$OMD_ROOT" "$OMD_ROOT/.local" "$OMD_ROOT/.local/share" \
  "$OMD_ROOT/.local/share/containers" \
  "$OMD_ROOT/.local/share/containers/storage"
# so overlay dirs Podman creates later inherit the ACE:
setfacl -d -m "u:${SUBUID}:--x" \
  "$OMD_ROOT/.local/share/containers/storage"
getfacl "$OMD_ROOT"   # unix mode still 750; extra user:${SUBUID}:--x
```

`stat` will still show `750`/`700`; `getfacl` shows the extra ACE. This is
not world-readable.

**Option C — `chmod o+x` on the chain** if policy allows execute-for-other
(not write, not `777`):

```bash
chmod o+x "$OMD_ROOT" \
          "$OMD_ROOT/.local" \
          "$OMD_ROOT/.local/share" \
          "$OMD_ROOT/.local/share/containers" \
          "$OMD_ROOT/.local/share/containers/storage"
```

If `/omd/sites/<site>` and `/opt/omd/sites/<site>` are distinct directories
(not a symlink), apply the same change on the real path too.

`fuse-overlayfs` (`mount_program` in `storage.conf`) does **not** remove
the need to traverse to the overlay dir; `skip_mount_home` skips a
different mount (the storage home), not crun's `make-private` on `merged`.

After A, B, or C:

```bash
podman run --rm --userns=keep-id:uid=1001,gid=1001 ghcr.io/lausser/check_cep:latest true
```

Silence and exit 0 means the overlay is reachable; re-run the headed/VNC
or authoring command.

Why the subuid must traverse at all is in
[How it works](how-it-works.md#keep-id-and-directory-traverse-bits).
