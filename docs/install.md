# Installing on a Monitoring Server

For the admin of an OMD site. Do this once per site, then continue with
[Monitoring configuration](monitoring.md). To try check_cep on your own
machine, the [README](../README.md#try-it) is enough.

1. [Rootless Podman setup](#1-rootless-podman-setup-for-the-site-user) (as root)
2. [Install the plugin](#2-install-the-plugin) (as the site user)
3. [Get the container image](#3-get-the-container-image)
4. [Run a first check by hand](#4-run-a-first-check-by-hand)

## Requirements

- An OMD site (plain Nagios or Naemon works too, see [below](#without-omd))
- **Podman** (rootless is fine), on linux/amd64
- **Python 3.6 or newer** (stdlib only, so the stock `python3` of CentOS 7,
  SLES 15 or Rocky 8 is enough)
- Internet access, to pull the image and to reach the monitored websites

## 1. Rootless Podman setup for the site user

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

Then log in as `cep` in a **new SSH session** (not `su`) for the next steps.

> Why each step is needed: [Rootless Podman internals](how-it-works.md#rootless-podman-internals).

## 2. Install the plugin

As the site user:

```bash
git clone https://github.com/lausser/check_cep.git
cd check_cep
bash setup-omd-site.sh
omd reload apache
```

The script installs:

- the plugin, to `$OMD_ROOT/local/lib/nagios/plugins/check_cep`
- the [report viewer](report-viewer.md), a Thruk plugin for run history and
  reports, and it allows the report links in Thruk (`escape_html_tags=0`)
- a demo host `DEMOHOST` with two services and the command `cep_execute`

> On a site that is already in use, check first: the script overwrites files of
> the same name under `etc/`, among them
> `etc/naemon/conf.d/consol/cep/custom/cep-demo.cfg`. An own host `DEMOHOST` or
> command `cep_execute` would clash with the demo.

**Only the plugin**, without viewer and demo: it is a single file.

```bash
cp src/check_cep $OMD_ROOT/local/lib/nagios/plugins/
```

## 3. Get the container image

As the site user:

Released images are published to the GitHub Container Registry
(linux/amd64 only):

```bash
podman pull ghcr.io/lausser/check_cep:0.30.0
```

It is about 4.5 GB. In production, pin a release number like this, and use the
same version for plugin and image (`python3 src/check_cep --version`).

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
releases are made: [Releasing](releasing.md).

You do not have to build anything. If you want to build the image yourself, for
example to add npm packages for your tests, see
[Building the image yourself](how-it-works.md#building-the-image-yourself).

## 4. Run a first check by hand

Copy the two starter checks into the site and run one, as the site user:

```bash
mkdir -p $OMD_ROOT/etc/check_cep/tests
cp -r etc/check_cep/tests/acme etc/check_cep/tests/consol $OMD_ROOT/etc/check_cep/tests/

$OMD_ROOT/local/lib/nagios/plugins/check_cep \
  --host-name acme --service-description portal \
  --image ghcr.io/lausser/check_cep:0.30.0 --probe-location local
```

A line starting with `OK - test portal succeeded` means the server is ready.
Anything else: [Troubleshooting](troubleshooting.md).

Next: [put it into your monitoring configuration](monitoring.md).

## Without OMD

Without `OMD_ROOT`, every default path resolves against the current directory:
`./etc/check_cep/tests/%h/%s`, `./var/tmp/check_cep/%h/%s`,
`./var/tmp/testscripts_cache`, the PID file `./var/tmp/check_cep.<id>.pid` and
the log `./var/log/check_cep.log` (skipped if `./var/log/` is missing). On a
plain Nagios server, give `--test-artifact` and `--result-dir` as absolute
paths in the command definition.
