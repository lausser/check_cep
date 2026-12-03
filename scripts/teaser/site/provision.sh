#!/usr/bin/env bash
# provision.sh — runs as root INSIDE the disposable teaser site container
# (spec 027, called by scripts/generate-teaser.sh via `podman exec`).
# Expects the repository subset at /tmp/repo (setup-omd-site.sh, VERSION, src,
# omd-demo, demo-portal/check, scripts/teaser/site). Creates and starts the OMD site "demo" with
# the four demo services and the demo web server.
set -euo pipefail

SITE=demo
REPO=/tmp/repo
TS=$REPO/scripts/teaser/site
ROOT=/omd/sites/$SITE

fail() { echo "ERROR: provision: $*" >&2; exit 1; }
as_site() { su - "$SITE" -c "$1"; }

# 1. systemd up (state "degraded" is expected: kernel mount units fail in a container)
state=""
for _ in $(seq 1 60); do
    state="$(systemctl is-system-running 2>/dev/null || true)"
    case "$state" in running|degraded) break ;; esac
    sleep 1
done
case "$state" in running|degraded) ;; *) fail "systemd did not come up (state: ${state:-unknown})" ;; esac

# 2. site, linger, storage
omd create "$SITE" >/dev/null || fail "omd create $SITE"
loginctl enable-linger "$SITE" || fail "loginctl enable-linger"
install -d -o "$SITE" -g "$SITE" /var/lib/teaser-storage
chown "$SITE:$SITE" /var/lib/teaser-storage
install -d -o "$SITE" -g "$SITE" "$ROOT/.config" "$ROOT/.config/containers"
install -o "$SITE" -g "$SITE" -m 0644 "$TS/containers.conf" "$ROOT/.config/containers/containers.conf"
install -o "$SITE" -g "$SITE" -m 0644 "$TS/storage.conf" "$ROOT/.config/containers/storage.conf"

# 3. check_cep via the real installer
(cd "$REPO" && bash setup-omd-site.sh "$SITE" >/dev/null) || fail "setup-omd-site.sh $SITE"

# 4. demo content: only the e2e services exist (cep-demo.cfg and DEMOHOST are removed)
rm -f "$ROOT/etc/naemon/conf.d/consol/cep/custom/cep-demo.cfg"
rm -rf "$ROOT/etc/check_cep/tests/DEMOHOST"
cp -r "$TS"/tests/. "$ROOT/etc/check_cep/tests/"
cp "$TS/naemon/e2e-demo.cfg" "$ROOT/etc/naemon/conf.d/e2e-demo.cfg"
install -d "$ROOT/var/teaser-webroot"
cp -r "$TS"/webroot/. "$ROOT/var/teaser-webroot/"
chown -R "$SITE:$SITE" "$ROOT/etc" "$ROOT/var/teaser-webroot"

# Thruk login for the recorder (the image's default omdadmin password is not documented)
as_site 'htpasswd -b "$OMD_ROOT/etc/htpasswd" omdadmin omd >/dev/null 2>&1' || fail "cannot set the omdadmin password"

# 5. nested Podman must work for the site user
as_site 'podman info >/dev/null' || fail "podman info as site user $SITE failed"

# 6. start; the viewer and the redirect need an apache reload
omd start "$SITE" >/dev/null || fail "omd start $SITE"
omd reload "$SITE" apache >/dev/null 2>&1 || as_site 'omd reload apache >/dev/null' || fail "omd reload apache"

# 7. demo web server (loopback only), detached, started via a PID file
as_site 'cd "$OMD_ROOT/var/teaser-webroot" && nohup python3 -m http.server --bind 127.0.0.1 8080 >"$OMD_ROOT/var/log/teaser-web.log" 2>&1 & echo $! >"$OMD_ROOT/tmp/teaser-web.pid"'
for _ in $(seq 1 20); do
    as_site 'curl -fsS http://127.0.0.1:8080/backend.json >/dev/null' && break
    sleep 0.5
done
as_site 'curl -fsS http://127.0.0.1:8080/backend.json >/dev/null' || fail "demo web server did not start"

# 8. no check may have run yet (research R-04: nothing is scheduled by itself)
as_site 'printf "GET services\nColumns: last_check\nFilter: groups >= e2e\n\n" | unixcat tmp/run/live' | grep -qv '^0$' \
    && fail "a demo service was checked before the first forced check"
exit 0
