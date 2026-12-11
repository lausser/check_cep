# Monitoring Configuration

Command, host and service definitions for check_cep, ready to copy. The server
must be [installed](install.md) first.

A service is red or UNKNOWN? → [Troubleshooting](troubleshooting.md)

- [The definitions](#the-definitions)
- [Add your own check](#add-your-own-check)
- [Recipes](#recipes): passwords, thresholds, shared test code, probe locations
- [Intervals and timeouts](#intervals-and-timeouts)
- [Where tests and results live](#where-tests-and-results-live)

## The definitions

This monitors the starter check `acme/portal`
([installed here](install.md#4-run-a-first-check-by-hand)). Put it into
`$OMD_ROOT/etc/naemon/conf.d/check_cep.cfg`:

```cfg
define command {
    command_name    check_cep
    command_line    $USER2$/check_cep \
                    --host-name '$HOSTNAME$' \
                    --service-description '$SERVICEDESC$' \
                    --image ghcr.io/lausser/check_cep:0.30.0 \
                    --probe-location '$ARG1$' \
                    --result-dir '$USER4$/var/tmp/check_cep/%h/%s/%t' \
                    --report-retention 168h \
                    --report-url '/$USER3$/thruk/cgi-bin/check_cep.cgi?host=%h&service=%s&ts=%t' \
                    --history-url '/$USER3$/thruk/cgi-bin/check_cep.cgi?host=%h&service=%s&show_history=1' \
                    --timeout 50 \
                    $ARG2$
}

define host {
    use                     generic-host
    host_name               acme
    alias                   Acme web shop
    address                 127.0.0.1
}

define service {
    use                     generic-service
    host_name               acme
    service_description     portal
    check_command           check_cep!datacenter-eu
    check_interval          5
    retry_interval          1
}
```

Then:

```bash
omd reload core
```

| Part | Meaning |
|---|---|
| `host_name` + `service_description` | select the test folder `etc/check_cep/tests/acme/portal/`. No path to configure |
| `$ARG1$` | probe location: a free label for the place the check runs from |
| `$ARG2$` | any further options for one service, see the recipes. Empty is fine |
| `$USER2$`, `$USER3$`, `$USER4$` | OMD macros: local plugin directory, site name, site directory |
| `--image` | pinned release; change it in one place when you upgrade |
| `%t` and `--report-retention` | one result folder per run, kept for 7 days |
| `--report-url`, `--history-url` | links to the [report viewer](report-viewer.md) in the service output |

## Add your own check

1. Put the test into `$OMD_ROOT/etc/check_cep/tests/<host>/<service>/`
   ([how to write it](writing-tests.md), or [let an AI write it](ai-authoring.md)).
2. Define a service with that `host_name` and `service_description`, using
   `check_command check_cep!<probe location>`.
3. `omd reload core`

One command definition serves all checks.

## Recipes

Each recipe is a service that uses the command above.

### A password

The test reads it from `process.env.APP_PASSWORD`. Put the value into the
environment of the site, in `$OMD_ROOT/etc/environment` (shell syntax, but
without `export`):

```bash
APP_PASSWORD='the secret'
```

Restart the site (`omd restart`) so that the core inherits it. The service only
names the variable, so the value appears on no command line:

```cfg
define service {
    use                     generic-service
    host_name               webshop
    service_description     login
    check_command           check_cep!datacenter-eu!--environ APP_PASSWORD
}
```

Simpler, but **the value is visible in the process list** to every local user:

```cfg
define service {
    use                     generic-service
    host_name               webshop
    service_description     login
    _APP_PASSWORD           the secret
    check_command           check_cep!datacenter-eu!--environ 'APP_PASSWORD=$_SERVICEAPP_PASSWORD$'
}
```

Where else a value can and cannot be seen:
[Secret exposure model](reference.md#secret-exposure-model).

### Alert when it gets slow

Warn when the whole test takes more than 20 s, go critical at 40 s, or when the
step `Login` alone takes more than 5 s. The test does not change:

```cfg
define service {
    use                     generic-service
    host_name               acme
    service_description     portal
    check_command           check_cep!datacenter-eu!--warningx TestDuration=20000 --criticalx TestDuration=40000 --criticalx Login=5000
}
```

Labels and range syntax: [Thresholds](reference.md#thresholds).

### Shared test code

Several checks can share a config and helpers. Give the shared folder and the
service folder as two [layers](reference.md#layers); the later one wins:

```cfg
define service {
    use                     generic-service
    host_name               webshop
    service_description     checkout
    check_command           check_cep!datacenter-eu!--test-artifact '$USER4$/etc/check_cep/layers/shared' --test-artifact '$USER4$/etc/check_cep/tests/%h/%s'
}
```

### Behind a proxy

The container gets no proxy variables from the host. See
[Proxies](reference.md#container-environment-and-proxies).

## Intervals and timeouts

- A browser check takes seconds, not milliseconds, and needs a few hundred MB of
  memory while it runs. Every 5 minutes is a good start.
- check_cep's `--timeout` (default 60 s) must be **lower** than the core's
  `service_check_timeout` (60 s on OMD). Else the core kills the plugin before
  it can report what happened. Hence `--timeout 50` above.
- For longer flows, raise both.

## Where tests and results live

Every path check_cep uses is built from four inputs: the site root, the
host name (`--host-name`, `%h`), the service description
(`--service-description`, `%s`) and, optionally, `--test-artifact`.

**The site root** is `$OMD_ROOT` inside an OMD site. When `OMD_ROOT` is
unset or empty, it is the current directory, so a repository clone or any
plain folder works as a site. Relative paths on the command line also
resolve against the current directory.

**The service folder** `<site root>/etc/check_cep/tests/<host>/<service>/`
is the one place a test lives. The scheduled check runs it, and an
authoring session writes into it. No copy or deployment step sits in
between, unless the check command names other sources with `--test-artifact`
or `--test-dir`.

```
<site root>/
├── etc/check_cep/tests/
│   └── <host>/                       host folder
│       ├── KNOWLEDGE.md              site knowledge, shared by the host's services
│       └── <service>/                service folder = the test
│           ├── <service>.ai          intent (AI authoring)
│           ├── <service>.test.ts     the test
│           ├── playwright.config.ts
│           ├── VERIFICATION.md
│           ├── assets/               screenshots, reference images
│           └── functions/            helpers
└── var/
    ├── tmp/check_cep/<host>/<service>/   results: report, steps.json, packages
    ├── tmp/check_cep.<host>__<service>.pid
    └── log/check_cep.log
```

### What a run reads and writes

| | Scheduled check | `--authoring` session |
|---|---|---|
| Tests come from | `--test-artifact` layers (repeatable, directories or `.tgz`), merged in order into a per-run copy; default the service folder | the service folder itself, mounted read-write; or exactly **one** `--test-artifact` directory instead (no archives, not with `--test-dir`) |
| Inside the container | `/home/pwuser/tests` (a copy; the sources stay untouched) | `/home/pwuser/tests` = the service folder; the shell starts there |
| Results go to | `--result-dir`, default `<site root>/var/tmp/check_cep/%h/%s` (`%t` adds one folder per run) | the same results folder: progress, metrics, the package from `cep_package` |
| Site knowledge | — | a copy of `KNOWLEDGE.md` from the **parent** of the workspace, at `$CEP_KNOWLEDGE_FILE`; written back at the end |
| Scratch output | — | `/home/pwuser/scratch`, discarded with the container |
| PID file | `<site root>/var/tmp/check_cep.<host>__<service>.pid` | the same file, plus a second line `authoring` |

The two modes share the PID file on purpose. A scheduled check that starts
during a session ends `UNKNOWN - authoring in progress for <service> (PID N)`
instead of running a half-written test.

### The same service, three ways

**Inside an OMD site** (`OMD_ROOT=/omd/sites/prod`):

```bash
check_cep --host-name acme --service-description Login …
# tests:   /omd/sites/prod/etc/check_cep/tests/acme/Login
# results: /omd/sites/prod/var/tmp/check_cep/acme/Login
```

**From a repository clone**, without `OMD_ROOT`:

```bash
cd ~/git/check_cep
env -u OMD_ROOT src/check_cep --host-name acme --service-description Login …
# tests:   ./etc/check_cep/tests/acme/Login
# results: ./var/tmp/check_cep/acme/Login
```

**With an explicit `--test-artifact`**, for a folder outside the standard
tree, or layers in a scheduled check:

```bash
check_cep --host-name acme --service-description Login \
          --test-artifact /srv/cep/shared \
          --test-artifact /srv/cep/acme/Login.tgz …
# scheduled check: shared/ first, then the archive on top
# results: still <site root>/var/tmp/check_cep/acme/Login
```

In an authoring session, the single `--test-artifact` directory takes the
place of the service folder. Its parent folder supplies `KNOWLEDGE.md`.

`%h` and `%s` work in `--test-artifact`, `--test-dir` and `--result-dir`, so
one service definition in the monitoring configuration covers every
host/service pair.
