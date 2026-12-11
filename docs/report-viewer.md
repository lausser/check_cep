# Report Viewer

The report viewer is a Thruk plugin (`check_cep`) that serves check_cep's
Playwright reports on an OMD site. It does three things:

- **History.** It lists every stored run of one host/service, newest first.
  Each row shows the start time, the result, the duration and a link to that
  run's report.
- **Forwarding.** It is the plugin's `--report-url`. A click on "Report" goes
  to the report of exactly that run, as before.
- **Access control.** It delivers report files only to users whose Naemon
  contact may see the service in Thruk.

![History page](report-viewer-history.png)

The page uses the logged-in user's Thruk theme. The result colours are
Thruk's state colours.

## URLs and parameters

Base: `/<site>/thruk/cgi-bin/check_cep.cgi`

| URL | Shows |
|---|---|
| `check_cep.cgi?host=H&service=S&show_history=1` | the history of H / S |
| `check_cep.cgi?host=H&service=S&ts=T` | a redirect to the report of run `T` |
| `check_cep.cgi?host=H&service=S` | a redirect to the newest run that has a report |
| `check_cep.cgi/<host>/<service>/<ts>/<path>` | a file of a run, such as `playwright-report/index.html` or `test-meta.json` |

- `host` and `service` are required. `ts` is the run's epoch, which is the
  folder name.
- `show_history` selects the history page when it is present, in any form:
  `show_history=1`, `show_history=` or a bare `show_history`.
- A parameter that is given twice is invalid (`host=a&host=b`).
- Values are percent-encoded. Path segments of file URLs are decoded once.
  A name can never contain `/`.

When no report can be shown, the viewer shows a page in the Thruk look
instead:

| Situation | Status | Page |
|---|---|---|
| Run deleted by `--report-retention` | 404 | "This report has expired", with a link to the history |
| Run incomplete, or no Playwright report produced | 404 | "No Playwright report was produced for this run", with the run's result and a history link |
| No run has a report yet (link without `ts`) | 200 | Result of the newest run, with links to the history and the service details |
| No runs stored | 200 | "No reports stored for H / S" |
| Not authorized, unknown service, invalid parameters | 404 | "Reports for H / S are not available." |
| Authorization could not be checked | 503 | "Authorization could not be checked." |
| Report store unreadable | 503 | "The report store is temporarily unavailable." |

## Plugin options

Use the viewer as the report link and add a history link:

```text
--report-url  '/<site>/thruk/cgi-bin/check_cep.cgi?host=%h&service=%s&ts=%t'
--history-url '/<site>/thruk/cgi-bin/check_cep.cgi?host=%h&service=%s&show_history=1'
```

Both options accept the placeholders `%h` (host), `%s` (service),
`%i` (test ident), `%l` (probe location), `%b` (S3 bucket) and `%t`
(run epoch). They are expanded in one pass, so a host named `a%sb` stays
`a%sb`. Before 0.26.0 that `%s` was expanded a second time.

Encoding depends on where a placeholder sits:

- **Path** (before the first `?`): as in 0.25.0. Values are inserted, then
  the path is percent-encoded. Existing static `--report-url` templates
  produce byte-identical output.
- **Query** (after the first `?`): every value is encoded as a query value.
  `&`, `=`, `#`, `?`, `+`, `%`, `/`, spaces and non-ASCII characters are
  each encoded exactly once. `shop & co` becomes `shop%20%26%20co`.

`--history-url` adds
` <a href="…" target="<--href-target>">History</a>` after the Report link,
or after the summary when `--report-url` is not set. Without
`--history-url` the output does not change.

## The history page

One row per run folder `<report root>/<host>/<service>/<epoch>/`. Entries
whose name is not an epoch are ignored.

| Column | Content |
|---|---|
| Started | `started` from `test-meta.json`, else the folder name, in the server's local time with the zone |
| Result | OK, WARNING, CRITICAL, UNKNOWN in Thruk's colours, or *incomplete* |
| Source | see below |
| Duration | `duration` from `test-meta.json`, rounded to one decimal, `–` if missing or invalid |
| Probe location, Versions | from `test-meta.json` (`probe_location`, `versions.plugin/image/playwright`), `unknown` if missing |
| Report | link if the run is complete and has `playwright-report/index.html` |

The summary line counts the runs per result and shows the time span. The
link "Service details" opens Thruk's service page.

### Result and source

Since 0.26.0 the plugin writes the final Nagios status of every run into
`cep-result.json` in the run folder. That status is the one Thruk shows.
The container's view in `test-meta.json` can differ, for example a visible
stderr turns a passed test into WARNING. The source column shows where a
row's result comes from:

| Source | Meaning |
|---|---|
| `final` | the plugin's final status from `cep-result.json` |
| `container` | no usable `cep-result.json` (older check_cep, damaged or untrusted file); `status`/`exitcode` from `test-meta.json` |
| `incomplete` | neither file yields a result: the run is still running, or it was killed |

`cep-result.json` is used only when it is a regular file that belongs to the
site user and is not writable by group or others (mode 0644). The result
tree itself stays world-writable, so the container user can write there.

## Access

- Every page and every report file needs a Thruk login. A user without a
  session goes to the Thruk login and then back to the requested URL.
- A user sees history and reports of a host/service exactly when Thruk's
  service list shows that service to them. This covers contacts, contact
  groups and host contacts.
- Users with the role *authorized for all services* (for example
  `omdadmin`) see everything. That includes run folders of services that no
  longer exist in the configuration. Other users get "not available" for
  those folders.
- A user without access gets the same "not available" page for an existing
  service, an unknown service and an orphaned folder. The page does not
  reveal whether runs exist.
- If the status interface fails (core or LMD down), the viewer answers 503
  and denies access. Admins keep access, because their role check needs no
  status query.
- Only `GET` and `HEAD` are allowed. Other methods get 405.
- Files are opened without following symbolic links, so the viewer never
  delivers a file from outside the run folder.
- HTML, SVG and XML files from a run are sent with
  `Content-Security-Policy: sandbox`. Their scripts cannot act as the
  logged-in Thruk user. Playwright's own pages (`playwright-report/index.html`
  and `playwright-report/trace/…`) are the exception: they need their
  scripts. They are served without the sandbox, but only when the site user
  or a UID from the site user's `/etc/subuid` range owns the file. That
  range is the run's container.

### Old report links

Reports are no longer served statically below `/<site>/check_cep/`.
`setup-omd-site.sh` removes the symlink `var/www/check_cep`. It installs
`etc/apache/conf.d/check_cep.conf`, which redirects old links:

```text
/<site>/check_cep/<host>/<service>/<ts>/playwright-report/index.html
  → 302 → /<site>/thruk/cgi-bin/check_cep.cgi/<host>/<service>/<ts>/playwright-report/index.html
```

The path and query are passed on unchanged. Old links in notifications and
tickets keep working for authorized users. Other methods than `GET`/`HEAD`
on the old path get 405 and no redirect. The old directory listing no
longer exists.

## Installation

`setup-omd-site.sh` installs the viewer:

1. **Checks.** The setup stops without changing anything when a web server
   mapping would still reach the report tree:
   - an `Alias`, `AliasMatch`, `ScriptAlias`, `DocumentRoot` or
     `<Directory>` in `etc/apache/**` that points to, contains or lies
     inside the report root;
   - a symlink below `var/www` that does so;
   - `var/www/check_cep` exists as a real directory.
2. Removes the `var/www/check_cep` symlink.
3. Copies the plugin to `local/share/check_cep/thruk-plugin/check_cep` and
   enables it in `etc/thruk/plugins-enabled/check_cep`.
4. Writes `etc/thruk/thruk_local.d/check_cep.conf` if it does not exist yet.
5. Writes `etc/apache/conf.d/check_cep.conf`, the redirect.

Then activate it:

```bash
omd reload apache
```

Settings (`etc/thruk/thruk_local.d/check_cep.conf`):

```text
<Component Thruk::Plugin::CheckCep>
    report_root = /omd/sites/<site>/var/tmp/check_cep
    storage     = local
</Component>
```

`report_root` must match the `--result-dir` layout `…/%h/%s/%t`. `storage`
selects the storage backend; only `local` exists. Run
`omd reload apache` after a change. The viewer needs no packages beyond
what OMD ships.

## Retention

`--report-retention` deletes only run folders that contain
`test-meta.json`. It keeps two kinds of runs, and the history keeps
listing them:

- incomplete runs (no result files), listed as *incomplete*;
- runs with only `cep-result.json` (the container never started, podman
  exit 125/126/127), listed as UNKNOWN/final.

Remove such folders by hand if needed.

## Troubleshooting

| Symptom | Check |
|---|---|
| Old links return 404 | `etc/apache/conf.d/check_cep.conf` exists and `omd reload apache` ran without error. |
| "not available" for a service the user sees | Is the service name in the link the current one? Renamed services keep their old folders (admins only). |
| 503 "Authorization could not be checked" | Core or LMD is not running: `omd status`. Details are in `var/log/thruk.log`. |
| 503 "report store temporarily unavailable" | The report root cannot be read by the site user (permissions, missing mount). |
| The trace viewer or Playwright report shows a blank page | The file is not owned by the site user or a UID in its `/etc/subuid` range, so it is served sandboxed. Rootless Podman must work properly: the site user needs sub-UID and sub-GID ranges in `/etc/subuid` and `/etc/subgid` (see [Rootless Podman setup](install.md#1-rootless-podman-setup-for-the-site-user)). |
| A name with `?` cannot be opened | Apache 2.4.60 and newer reject `%3F` in a rewritten path. The site's Thruk cookie-auth rule lacks `UnsafeAllow3F`. Naemon's default `illegal_object_name_chars` excludes `?`, so only runs started by hand are affected. |
| A name with `/` is not listed | `/` creates nested folders through `--result-dir` and cannot be part of a viewer URL. |
| The history is slow | Many thousands of runs. Use `--report-retention`. On the reference site 1,500 runs load in about 0.3 s. |
