#!/usr/bin/env bash
# setup-omd-site.sh — Install check_cep into the active OMD site.
#
# Site-user mode (no argument):
#   cd /path/to/check_cep
#   bash setup-omd-site.sh
#
# Root mode (pass the site name):
#   bash setup-omd-site.sh testsite
#
# Requirements:
#   - Site-user mode: $OMD_ROOT must be set (it is when logged in as site user)
#   - Root mode: run as root; the site must already exist (omd create <site>)
#   - The script must be run from the root of the check_cep repository

set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
SITE_NAME="${1:-}"

# ---------------------------------------------------------------------------
# Sanity checks
# ---------------------------------------------------------------------------

ROOT_MODE=0
if [[ -n "$SITE_NAME" ]]; then
    # Root mode
    if [[ "$EUID" -ne 0 ]]; then
        echo "ERROR: pass a site name only when running as root." >&2; exit 1
    fi
    ROOT_MODE=1
    OMD_ROOT="/omd/sites/$SITE_NAME"
    if [[ ! -d "$OMD_ROOT" ]]; then
        echo "ERROR: $OMD_ROOT does not exist. Run 'omd create $SITE_NAME' first." >&2; exit 1
    fi
else
    # Site-user mode
    if [[ -z "${OMD_ROOT:-}" ]]; then
        echo "ERROR: \$OMD_ROOT is not set. Run as site user or pass the site name." >&2; exit 1
    fi
    SITE_NAME="${OMD_SITE:-$(basename "$OMD_ROOT")}"
fi

if [[ ! -f "$REPO_DIR/src/check_cep" ]]; then
    echo "ERROR: src/check_cep not found. Run this from the repository root." >&2
    exit 1
fi

# ---------------------------------------------------------------------------
# Report viewer: checks before anything is changed (spec 026, research R-03)
#
# Reports must only be reachable through the viewer's contact check. Abort
# if any web server mapping reaches the report tree around it; nothing has
# been changed at that point.
# ---------------------------------------------------------------------------

THRUK_CONF="$OMD_ROOT/etc/thruk/thruk_local.d/check_cep.conf"
REPORT_ROOT="$OMD_ROOT/var/tmp/check_cep"
if [[ -f "$THRUK_CONF" ]]; then
    configured="$(sed -n 's/^[[:space:]]*report_root[[:space:]]*=[[:space:]]*//p' "$THRUK_CONF" | tail -n 1)"
    [[ -n "$configured" ]] && REPORT_ROOT="$configured"
fi
REPORT_ROOT_REAL="$(realpath -m -- "$REPORT_ROOT")"
LEGACY_LINK="$OMD_ROOT/var/www/check_cep"
conflicts=()

# $1 target path, $2 "map" (URL mapping) or "dir" (<Directory> block), $3 origin
check_web_target() {
    local target="$1" kind="$2" origin="$3" real
    target="${target//\$\{OMD_ROOT\}/$OMD_ROOT}"
    target="${target//\$\{OMD_SITE\}/$SITE_NAME}"
    target="${target%%\$*}"                     # AliasMatch: cut at the first $1
    [[ "$target" == /* ]] || return 0
    real="$(realpath -m -- "$target")"
    if [[ "$real" == "$REPORT_ROOT_REAL" || "$real" == "$REPORT_ROOT_REAL"/* ]]; then
        conflicts+=("$origin: $target is or lies inside the report root $REPORT_ROOT_REAL")
    elif [[ "$kind" == map && ( "$real" == / || "$REPORT_ROOT_REAL" == "$real"/* ) ]]; then
        conflicts+=("$origin: $target contains the report root $REPORT_ROOT_REAL")
    fi
}

# Alias/AliasMatch/ScriptAlias/DocumentRoot/<Directory> in the site's Apache
# config. apache-own.conf is read by the system Apache (OMD-owned; its site
# Alias is a "Deny from all" fallback) and is not part of the site server.
while IFS= read -r -d '' conf; do
    while IFS=$'\t' read -r kind target; do
        check_web_target "$target" "$kind" "${conf#"$OMD_ROOT"/}"
    done < <(awk '
        { sub(/^[ \t]+/, ""); sub(/[ \t]*#.*$/, "") }
        tolower($1) ~ /^(alias|aliasmatch|scriptalias|scriptaliasmatch|documentroot)$/ && NF >= 2 {
            t = $NF; gsub(/"/, "", t); print "map\t" t }
        tolower($1) == "<directory" && NF >= 2 {
            t = $2; sub(/>$/, "", t); gsub(/"/, "", t); print "dir\t" t }
    ' "$conf")
done < <(find "$OMD_ROOT/etc/apache" -type f -name '*.conf' ! -name apache-own.conf -print0)

# Symlinks below var/www (served with +FollowSymlinks). The legacy link is
# exempt only while it points exactly at the report root; it is removed below.
if [[ -d "$OMD_ROOT/var/www" ]]; then
    while IFS= read -r -d '' link; do
        real="$(realpath -m -- "$link")"
        if [[ "$link" == "$LEGACY_LINK" && "$real" == "$REPORT_ROOT_REAL" ]]; then
            continue
        fi
        if [[ "$real" == "$REPORT_ROOT_REAL" || "$real" == "$REPORT_ROOT_REAL"/* \
              || "$real" == / || "$REPORT_ROOT_REAL" == "$real"/* ]]; then
            conflicts+=("${link#"$OMD_ROOT"/} -> $real reaches the report root $REPORT_ROOT_REAL")
        fi
    done < <(find "$OMD_ROOT/var/www" -type l -print0)
fi

if [[ -e "$LEGACY_LINK" && ! -L "$LEGACY_LINK" ]]; then
    conflicts+=("${LEGACY_LINK#"$OMD_ROOT"/} is a real file or directory, not the old symlink")
fi

if (( ${#conflicts[@]} )); then
    echo "ERROR: the report tree would stay reachable around the report viewer's contact check:" >&2
    printf '  - %s\n' "${conflicts[@]}" >&2
    echo "Remove these mappings and run the setup again. Nothing was changed." >&2
    exit 1
fi

echo "Installing check_cep into OMD site: $OMD_ROOT"

# ---------------------------------------------------------------------------
# 1. Plugin binary
# ---------------------------------------------------------------------------

PLUGIN_DIR="$OMD_ROOT/local/lib/nagios/plugins"
mkdir -p "$PLUGIN_DIR"
cp "$REPO_DIR/src/check_cep" "$PLUGIN_DIR/check_cep"
chmod 755 "$PLUGIN_DIR/check_cep"
echo "  [ok] plugin -> $PLUGIN_DIR/check_cep"

# ---------------------------------------------------------------------------
# 2. Runtime directories and Thruk settings
# ---------------------------------------------------------------------------

mkdir -p "$OMD_ROOT/etc/check_cep/tests"
echo "  [ok] test source dir   -> $OMD_ROOT/etc/check_cep/tests"

mkdir -p "$OMD_ROOT/var/tmp/check_cep"
echo "  [ok] result dir        -> $OMD_ROOT/var/tmp/check_cep"

sed -i 's/^escape_html_tags=1$/escape_html_tags=0/' $OMD_ROOT/etc/thruk/cgi.cfg
echo "  [ok] enable html tags  -> $OMD_ROOT/etc/thruk/cgi.cfg"

# ---------------------------------------------------------------------------
# 2b. Report viewer (Thruk plugin check_cep, spec 026)
# ---------------------------------------------------------------------------

# Close the static path first: the old symlink bypasses the contact check.
if [[ -L "$LEGACY_LINK" ]]; then
    rm -f "$LEGACY_LINK"
    echo "  [ok] removed static    -> $LEGACY_LINK"
fi

VIEWER_SRC="$REPO_DIR/src/thruk-plugin/check_cep"
VIEWER_DIR="$OMD_ROOT/local/share/check_cep/thruk-plugin/check_cep"
mkdir -p "$(dirname "$VIEWER_DIR")"
rm -rf "$VIEWER_DIR"
cp -r "$VIEWER_SRC" "$VIEWER_DIR"
mkdir -p "$OMD_ROOT/etc/thruk/plugins-enabled"
ln -sfn "../../../local/share/check_cep/thruk-plugin/check_cep" "$OMD_ROOT/etc/thruk/plugins-enabled/check_cep"
echo "  [ok] report viewer     -> $VIEWER_DIR (enabled in etc/thruk/plugins-enabled)"

if [[ ! -f "$THRUK_CONF" ]]; then
    mkdir -p "$(dirname "$THRUK_CONF")"
    sed "s|###OMD_ROOT###|$OMD_ROOT|" "$VIEWER_SRC/check_cep.conf" > "$THRUK_CONF"
    echo "  [ok] viewer settings   -> $THRUK_CONF"
else
    echo "  [keep] viewer settings -> $THRUK_CONF (exists)"
fi

APACHE_CONF="$OMD_ROOT/etc/apache/conf.d/check_cep.conf"
cp "$VIEWER_SRC/apache/check_cep.conf.tmpl" "$APACHE_CONF"
echo "  [ok] legacy redirect   -> $APACHE_CONF (/$SITE_NAME/check_cep/ -> report viewer)"

# ---------------------------------------------------------------------------
# 3. Demo configuration (from omd-demo/ in the repository)
# ---------------------------------------------------------------------------

DEMO_SRC="$REPO_DIR/omd-demo"
if [[ ! -d "$DEMO_SRC" ]]; then
    echo "ERROR: $DEMO_SRC not found. The omd-demo/ folder is missing from the repository." >&2
    exit 1
fi

if [[ -z "$(ls -A "$DEMO_SRC/etc/" 2>/dev/null)" ]]; then
    echo "  [skip] omd-demo/etc/ is empty — skipping demo installation"
else
    cp -r "$DEMO_SRC/etc/." "$OMD_ROOT/etc/"
    echo "  [ok] demo config     -> copied omd-demo/etc/ to $OMD_ROOT/etc/"
fi

# Smoke check of the demo portal, used by the DEMOPORTAL service (spec 028).
# Files of the same name are overwritten, as for omd-demo/.
PORTAL_CHECK_SRC="$REPO_DIR/demo-portal/check"
if [[ ! -d "$PORTAL_CHECK_SRC" ]]; then
    echo "ERROR: $PORTAL_CHECK_SRC not found. The demo-portal/check/ folder is missing from the repository." >&2
    exit 1
fi
mkdir -p "$OMD_ROOT/etc/check_cep/demo-portal/check"
cp -r "$PORTAL_CHECK_SRC/." "$OMD_ROOT/etc/check_cep/demo-portal/check/"
echo "  [ok] demo portal check -> $OMD_ROOT/etc/check_cep/demo-portal/check"

# ---------------------------------------------------------------------------
# 4. Container build context  ($OMD_ROOT/etc/check_cep/container/)
#    Contains everything needed to build the check_cep container image.
# ---------------------------------------------------------------------------

CONTAINER_DIR="$OMD_ROOT/etc/check_cep/container"
# Image build-args (spec 024): release version and the source revision.
CEP_VERSION="$(cat "$REPO_DIR/VERSION")"
VCS_REF="$(git -C "$REPO_DIR" rev-parse HEAD 2>/dev/null || echo unknown)"
mkdir -p "$CONTAINER_DIR/image/plugins"

cp -r "$REPO_DIR/src/container/." "$CONTAINER_DIR/"

echo "  [ok] container build context -> $CONTAINER_DIR"

# ---------------------------------------------------------------------------
# 5. Root mode: transfer ownership to the site user
# ---------------------------------------------------------------------------

if (( ROOT_MODE )); then
    chown -R "$SITE_NAME:$SITE_NAME" \
        "$OMD_ROOT/etc/check_cep" \
        "$OMD_ROOT/etc/naemon/conf.d/consol" \
        "$OMD_ROOT/var/tmp/check_cep" \
        "$PLUGIN_DIR/check_cep" \
        "$OMD_ROOT/local/share/check_cep" \
        "$THRUK_CONF" \
        "$APACHE_CONF"
    chown -h "$SITE_NAME:$SITE_NAME" "$OMD_ROOT/etc/thruk/plugins-enabled/check_cep"
    echo "  [ok] ownership -> $SITE_NAME:$SITE_NAME"
fi

# ---------------------------------------------------------------------------
# 6. Summary
# ---------------------------------------------------------------------------

cat <<EOF

Done. Next steps:

  Build the container image (or run 'make image' in the repository; the
  Playwright version and base digest come from $CONTAINER_DIR/versions.env):
    cd $CONTAINER_DIR
    . ./versions.env
    podman build --target base \\
      --build-arg PLAYWRIGHT_VERSION=\$PLAYWRIGHT_VERSION \\
      --build-arg PLAYWRIGHT_BASE_DIGEST=\$PLAYWRIGHT_BASE_DIGEST \\
      --build-arg CEP_VERSION=$CEP_VERSION \\
      --build-arg VCS_REF=$VCS_REF \\
      --build-arg BUILD_DATE=\$(date -u +%Y-%m-%dT%H:%M:%SZ) \\
      -t localhost/check_cep:$CEP_VERSION -t localhost/check_cep:latest .

  A demo test (DEMOHOST/DEMOSERVICE) and Naemon config were deployed from omd-demo/:
    $OMD_ROOT/etc/check_cep/tests/DEMOHOST/DEMOSERVICE/
    $OMD_ROOT/etc/naemon/conf.d/consol/cep/custom/cep-demo.cfg
  DEMOHOST/DEMOPORTAL checks the hosted demo portal with the smoke check in:
    $OMD_ROOT/etc/check_cep/demo-portal/check/
  Files of the same name in these places were overwritten by this setup.

  Place your Playwright tests under:
    $OMD_ROOT/etc/check_cep/tests/<hostname>/<service>/

  The plugin is ready at:
    $PLUGIN_DIR/check_cep

  Activate the report viewer and the legacy-path redirect:
    omd reload apache
  Then use the viewer as report and history link (docs/REPORT-VIEWER.md):
    --report-url  '/$SITE_NAME/thruk/cgi-bin/check_cep.cgi?host=%h&service=%s&ts=%t'
    --history-url '/$SITE_NAME/thruk/cgi-bin/check_cep.cgi?host=%h&service=%s&show_history=1'

EOF
