# Installing check_cep

How to put check_cep on a monitoring server. To only try it on your own
machine, the [README](README.md#try-it) is enough.

1. [Get the plugin](#get-the-plugin)
2. [Get the container image](#get-the-container-image)
3. [Prepare the monitoring server](#rootless-podman-setup-for-omd-site-users) (once)
4. [Add a check to Naemon](#naemon-service-definition)

## Requirements

- **Podman** (rootless is fine)
- **Python 3.6 or newer** on the host (stdlib only, so the stock `python3` of
  CentOS 7, SLES 15 or Rocky 8 is enough)
- Internet access, to pull the image and to reach the monitored websites

## Get the Plugin

The plugin is a single file. As the site user, from a clone of this repository:

```bash
cp src/check_cep $OMD_ROOT/local/lib/nagios/plugins/
```

## Get the Container Image

Released images are published to the GitHub Container Registry
(linux/amd64 only):

```bash
podman pull ghcr.io/lausser/check_cep:latest
```

That is the simplest way to try it out. In production, pin a release number
instead, and use the same version for plugin and image
(`python3 src/check_cep --version`).

| Tag | Moves? | Use |
|---|---|---|
| `X.Y.Z` | never | **production** — pin this in `--image` |
| `X.Y.Z-pwP.Q.R` | never | same image, Playwright version visible in the tag |
| `X.Y` | yes | opt-in: follow patch releases of one minor version |
| `latest` | yes | trying things out only |

The strictest pin is the digest:
`--image ghcr.io/lausser/check_cep@sha256:…` (`podman image inspect
--format '{{.Digest}}'`). Release candidates (`X.Y.Z-rc.N`) get only the two
immutable tags. The plugin and image versions show up in every run's
`test-meta.json` (`versions`); `--debug` logs a line when they differ. How
releases are made: [RELEASING.md](RELEASING.md).

You do not have to build anything. If you want to build the image yourself, for
example to add npm packages for your tests, see
[Building the image yourself](TECHNICAL-DETAILS.md#building-the-image-yourself).

## OMD Integration

In a production OMD environment, the default paths are:

| Path | Purpose |
|------|---------|
| `$OMD_ROOT/etc/check_cep/tests/<HOSTNAME>/<SERVICE>/` | Test scripts |
| `$OMD_ROOT/var/tmp/check_cep/<HOSTNAME>/<SERVICE>/` | Results |

Both support `%h` (hostname) and `%s` (service description) template variables.

Outside an OMD site (`OMD_ROOT` unset or empty, e.g. a repository clone on a
notebook), every default resolves against the current directory instead:
`./etc/check_cep/tests/%h/%s`, `./var/tmp/check_cep/%h/%s`,
`./var/tmp/testscripts_cache`, the PID file `./var/tmp/check_cep.<id>.pid`
and the log `./var/log/check_cep.log` (skipped if `./var/log/` is missing).
Run check_cep from the clone root with only `--host-name` and
`--service-description`; `var/` is git-ignored.

### Rootless Podman Setup for OMD Site Users

**Only for an OMD monitoring server, once per site.** There, checks run as the
site user without anyone being logged in, and Podman needs two things set up for
that. Nothing here creates a user: it adjusts your existing site user, called
`cep` in this example.

Run as **root**, then open a fresh SSH session as the site user:

```bash
# 1. Subordinate UID/GID ranges — lets Podman create user namespaces
usermod --add-subuids 100000-165535 --add-subgids 100000-165535 cep

# 2. Linger — keeps the systemd user session alive without a login
loginctl enable-linger cep

# 3. Optional: delegate the io cgroup controller — only needed for I/O metrics
mkdir -p /etc/systemd/system/user@.service.d
cat > /etc/systemd/system/user@.service.d/delegate.conf << 'EOF'
[Service]
Delegate=cpu cpuset io memory pids
EOF
systemctl daemon-reload
systemctl restart user@$(id -u cep).service
```

Quick sanity check:

```bash
grep -q io /sys/fs/cgroup/user.slice/cgroup.subtree_control && echo "io: OK" || echo "io: MISSING"
```

Then log in as `cep` in a **new SSH session** (not `su`) and run a test check.

> **Want to know why each step is needed?** See
> [Rootless Podman internals](TECHNICAL-DETAILS.md#rootless-podman-internals).
>
> **`--headed` / `--vnc` / `--authoring` fail with `OCI permission denied`
> on `…/overlay/…/merged`?** The site home is too tight for `--userns=keep-id`.
> See [Permission denied making overlay merged private](#permission-denied-making-overlay-merged-private).

## Naemon Service Definition

```
define service {
    host_name               webserver01
    service_description     E2E_Login_Check
    check_command           check_cep!ghcr.io/lausser/check_cep:latest!datacenter-eu
    ...
}

define command {
    command_name    check_cep
    command_line    $OMD_ROOT/local/lib/nagios/plugins/check_cep \
                    --host-name '$HOSTNAME$' \
                    --service-description '$SERVICEDESC$' \
                    --image '$ARG1$' \
                    --probe-location '$ARG2$' \
                    --test-source local \
                    --result-dest local
}
```

This runs the tests at `$OMD_ROOT/etc/check_cep/tests/webserver01/E2E_Login_Check/`
and writes results to `$OMD_ROOT/var/tmp/check_cep/webserver01/E2E_Login_Check/`.

## Report Viewer

`setup-omd-site.sh` installs a Thruk plugin that lists the run history of a
service and serves the Playwright reports to authorized contacts only. Use it
with `--report-url` and `--history-url`; see
[REPORT-VIEWER.md](REPORT-VIEWER.md).

## Troubleshooting

### Permission denied making overlay merged private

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

Typical companion signs: Nagios `CRITICAL`, `'duration'=0s`,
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
[Technical Details](TECHNICAL-DETAILS.md#keep-id-and-directory-traverse-bits).
