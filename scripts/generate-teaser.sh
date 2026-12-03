#!/usr/bin/env bash
# generate-teaser.sh — regenerate docs/teaser.gif (spec 027).
#
# Boots a disposable OMD site (privileged systemd container with nested Podman),
# deploys four demo E2E services, builds a five-run history for
# cloudops-portal/E2E_Login (OK, OK, OK, CRITICAL, OK, forced 60 s apart),
# records the Thruk / report-viewer / Playwright-report scenes, assembles an
# 800x450 GIF with ffmpeg, runs the gates and only then replaces docs/teaser.gif.
#
# Scenes: 1 services list (E2E_Login CRITICAL, zoom) -> 2 test script glimpse and
# the failing browser run -> 3 service OK again, History, incident row ->
# 4 Report link, Playwright report with error and screenshot.
#
# Prerequisites: podman, ffmpeg+ffprobe (libx264 or libopenh264), python3,
#   make test-image (CEP_IMAGE), make teaser-site-image (TEASER_SITE_IMAGE).
# Environment (all optional): CEP_IMAGE, TEASER_SITE_IMAGE, TEASER_FRAMES=1,
#   TEASER_KEEP_WORKDIR=1. Contract: specs/027-monitoring-teaser/contracts/generator.md
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO"

CEP_IMAGE="${CEP_IMAGE:-check_cep:test}"
TEASER_SITE_IMAGE="${TEASER_SITE_IMAGE:-localhost/check_cep-teaser-site:latest}"
TEASER_KEEP_WORKDIR="${TEASER_KEEP_WORKDIR:-}"
TEASER_FRAMES="${TEASER_FRAMES:-}"
[[ "$TEASER_FRAMES" == 1 ]] && TEASER_KEEP_WORKDIR=1

SITE=demo
STORAGE_VOLUME=check_cep-teaser-storage
CTR="check_cep-teaser-$$"
CHECK="python3 $REPO/scripts/teaser/check_teaser.py"
GIF="$REPO/docs/teaser.gif"
GIF_NEW="$REPO/docs/.teaser.gif.new"
WORKDIR=""
SITE_STARTED=""

err() { echo "ERROR: $*" >&2; exit 1; }
log() { echo "[teaser $(date +%H:%M:%S)] $*" >&2; }

cleanup() {
    local rc=$?
    trap - EXIT INT TERM
    [[ -n "$SITE_STARTED" ]] && podman rm -f -t 2 "$CTR" >/dev/null 2>&1 || true
    rm -f "$GIF_NEW"
    if [[ -n "$WORKDIR" ]]; then
        if [[ -n "$TEASER_KEEP_WORKDIR" ]]; then
            echo "Work dir kept: $WORKDIR" >&2
        else
            rm -rf "$WORKDIR"
        fi
    fi
    exit "$rc"
}

# --- prerequisites (nothing is created before they hold) ----------------------
command -v podman  >/dev/null || err "podman not found"
command -v ffmpeg  >/dev/null || err "ffmpeg not found"
command -v ffprobe >/dev/null || err "ffprobe not found"
command -v python3 >/dev/null || err "python3 not found"
command -v flock   >/dev/null || err "flock not found"
encoders="$(ffmpeg -hide_banner -encoders 2>/dev/null || true)"
grep -qE ' (libx264|libopenh264) ' <<<"$encoders" \
    || err "no H.264 encoder in ffmpeg (need libx264 or libopenh264)"
podman image exists "$CEP_IMAGE" \
    || err "image $CEP_IMAGE not found (run: make test-image)"
podman image exists "$TEASER_SITE_IMAGE" \
    || err "image $TEASER_SITE_IMAGE not found (run: make teaser-site-image)"

# --- locks: one generation at a time, per checkout and per Podman store --------
mkdir -p "$REPO/docs"
exec 8>"$REPO/docs/.teaser.lock"
flock -n 8 || err "another teaser generation is running (lock $REPO/docs/.teaser.lock)"
exec 9>"/tmp/check_cep-teaser-$(id -u).lock"
flock -n 9 || err "another teaser generation is running (lock /tmp/check_cep-teaser-$(id -u).lock)"

stale="$(podman ps -a --filter name=check_cep-teaser- --format '{{.Names}}')"
[[ -z "$stale" ]] || err "container ${stale%%$'\n'*} exists (a running or killed generation); remove it with: podman rm -f ${stale%%$'\n'*}"

WORKDIR="$(mktemp -d)"
trap cleanup EXIT INT TERM
mkdir -p "$WORKDIR/texts" "$WORKDIR/out"

# --- site helpers ---------------------------------------------------------------
site_sh() { podman exec "$CTR" su - "$SITE" -c "$1"; }       # run as the site user
live()    { podman exec -i "$CTR" su - "$SITE" -c 'unixcat tmp/run/live'; }

# live_query <table> <columns,space separated> [filter lines...] -> ';'-separated rows
live_query() {
    local table="$1" cols="$2"; shift 2
    local q="GET $table"$'\n'"Columns: $cols"$'\n'
    local f; for f in "$@"; do q+="$f"$'\n'; done
    printf '%s\n' "$q" | live
}

force_check() { # host service
    local now; now="$(date +%s)"
    printf 'COMMAND [%s] SCHEDULE_FORCED_SVC_CHECK;%s;%s;%s\n' "$now" "$1" "$2" "$now" | live
}

newest_ts() { # host service -> newest run folder name or empty
    site_sh "ls var/tmp/check_cep/$1/$2 2>/dev/null | sort -n | tail -n 1" || true
}

# wait_run <host> <service> <expected status> <ts before the forced check>
# Sets RUN_TS to the folder of the new run once cep-result.json reports the status.
wait_run() {
    local host="$1" svc="$2" want="$3" before="$4" i ts status
    for ((i = 0; i < 120; i++)); do
        ts="$(newest_ts "$host" "$svc")"
        if [[ -n "$ts" && "$ts" != "$before" ]]; then
            status="$(site_sh "cat var/tmp/check_cep/$host/$svc/$ts/cep-result.json 2>/dev/null" \
                | python3 -c 'import json,sys
try: print(json.load(sys.stdin).get("status",""))
except ValueError: print("")' || true)"
            if [[ -n "$status" ]]; then
                [[ "$status" == "$want" ]] \
                    || err "$host/$svc run $ts has status $status, expected $want"
                RUN_TS="$ts"
                return 0
            fi
        fi
        sleep 1
    done
    err "$host/$svc: no new run with a result within 120 s"
}

# run_check <host> <service> <expected status> -> forces a check and waits (sets RUN_TS)
run_check() {
    local before; before="$(newest_ts "$1" "$2")"
    force_check "$1" "$2"
    wait_run "$1" "$2" "$3" "$before"
}

set_backend() { # true|false
    site_sh "printf '{\"accept\": %s}\n' $1 > var/teaser-webroot/backend.json"
}

# sleep_until <epoch>
sleep_until() {
    local now; now="$(date +%s)"
    (( $1 > now )) && sleep $(( $1 - now ))
    return 0
}


# >>> assembly functions
VENC=libx264
grep -qE ' libx264 ' <<<"$encoders" || VENC=libopenh264
venc_args() { if [[ "$VENC" == libopenh264 ]]; then echo "-b:v 4M"; else echo "-crf 18 -preset veryfast"; fi; }

# card <text> <out.mp4>: 1.5 s title card, 800x450, 25 fps
card() {
    local text="${1//:/\\:}"
    ffmpeg -loglevel error -y -f lavfi -i "color=c=0x1a1a2e:s=800x450:r=25:d=1.5" \
        -vf "drawtext=text='$text':font=sans:fontcolor=white:fontsize=34:x=(w-text_w)/2:y=(h-text_h)/2,format=yuv420p" \
        -c:v "$VENC" $(venc_args) -an "$2" || err "cannot render title card '$1'"
}

# norm <in> <out.mp4> [ffmpeg input options...]: 800x450, 25 fps, H.264
norm() {
    local in="$1" out="$2"; shift 2
    ffmpeg -loglevel error -y "$@" -i "$in" \
        -vf "fps=25,scale=800:450:flags=lanczos,setsar=1,format=yuv420p" \
        -c:v "$VENC" $(venc_args) -an "$out" || err "cannot convert $in"
}

# lead_in <video>: seconds of leading frames before the page is drawn full size.
# Playwright's recording starts with the page drawn small on grey; the corner
# pixel turns light only once the page fills the frame.
lead_in() {
    ffmpeg -hide_banner -i "$1" -vf "fps=25,crop=16:16:780:430,signalstats,metadata=print:key=lavfi.signalstats.YAVG" \
        -an -f null - 2>&1 | python3 -c '
import re, sys
t = None
for line in sys.stdin:
    m = re.search(r"pts_time:([0-9.]+)", line)
    if m:
        t = float(m.group(1))
    m = re.search(r"YAVG=([0-9.]+)", line)
    if m and t is not None and float(m.group(1)) > 180:
        print(max(t - 0.1, 0)); break
else:
    print(0)'
}

# gif_from <concat.mp4> <out.gif> <fps> <colors>
gif_from() {
    ffmpeg -loglevel error -y -i "$1" \
        -vf "fps=$3,split[a][b];[a]palettegen=max_colors=$4:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle" \
        -loop 0 "$2"
}
# <<< assembly functions

# --- site -----------------------------------------------------------------------
log "starting site container $CTR"
SITE_STARTED=1
podman run -d --name "$CTR" --privileged --systemd=always --hostname cep-demo \
    --add-host cloudops-portal:127.0.0.1 --add-host webshop:127.0.0.1 \
    -v "$STORAGE_VOLUME":/var/lib/teaser-storage \
    "$TEASER_SITE_IMAGE" >/dev/null || err "cannot start the site container from $TEASER_SITE_IMAGE"

log "provisioning site $SITE"
podman exec "$CTR" mkdir /tmp/repo
tar -c --exclude=node_modules --exclude=__pycache__ -C "$REPO" \
    setup-omd-site.sh VERSION src omd-demo demo-portal/check scripts/teaser/site \
    | podman exec -i "$CTR" tar -x --no-same-owner -C /tmp/repo \
    || err "cannot copy the repository into the site"
podman exec "$CTR" bash /tmp/repo/scripts/teaser/site/provision.sh >&2 \
    || err "site provisioning failed"

# --- check_cep image in the nested store (cached in the storage volume) ---------
cep_id="$(podman image inspect --format '{{.Id}}' "$CEP_IMAGE")"
cached_id="$(podman exec "$CTR" cat /var/lib/teaser-storage/.cep-teaser-image-id 2>/dev/null || true)"
if [[ "$cached_id" != "$cep_id" ]]; then
    log "loading $CEP_IMAGE into the site (not cached)"
    podman save "$CEP_IMAGE" | podman exec -i "$CTR" su - "$SITE" -c 'podman load >/dev/null' \
        || err "cannot load $CEP_IMAGE into the site"
    podman exec "$CTR" bash -c "printf '%s\n' '$cep_id' > /var/lib/teaser-storage/.cep-teaser-image-id" \
        || err "cannot record the cached image id"
fi
site_sh "podman tag '$cep_id' localhost/check_cep:teaser" 2>/dev/null \
    || err "cannot tag the check_cep image in the site"


# --- the glimpse of the deployed test file (research R-07) ---------------------
site_sh "cat etc/check_cep/tests/cloudops-portal/E2E_Login/E2E_Login.test.ts" > "$WORKDIR/E2E_Login.test.ts" \
    || err "cannot read the deployed E2E_Login test"
$CHECK glimpse "$WORKDIR/E2E_Login.test.ts" > "$WORKDIR/out/glimpse.txt" || err "test script glimpse check failed"

# --- run schedule (data-model.md "Run schedule") ----------------------------------
LOGIN_HOST=cloudops-portal
LOGIN_SVC=E2E_Login
GAP=62   # seconds between run starts; the history must show runs >= 1 min apart

log "run 1 (OK) + the three OK services"
set_backend true
before_login="$(newest_ts "$LOGIN_HOST" "$LOGIN_SVC")"
declare -A ok_before
for s in "cloudops-portal E2E_Dashboard" "webshop E2E_Search" "webshop E2E_Checkout"; do
    ok_before["$s"]="$(newest_ts ${s})"
    force_check ${s}
done
force_check "$LOGIN_HOST" "$LOGIN_SVC"
wait_run "$LOGIN_HOST" "$LOGIN_SVC" OK "$before_login"
RUN_TS_1="$RUN_TS"
for s in "cloudops-portal E2E_Dashboard" "webshop E2E_Search" "webshop E2E_Checkout"; do
    wait_run ${s} OK "${ok_before[$s]}"
done

log "run 2 (OK)"
sleep_until $(( RUN_TS_1 + GAP ))
run_check "$LOGIN_HOST" "$LOGIN_SVC" OK; RUN_TS_2="$RUN_TS"
log "run 3 (OK)"
sleep_until $(( RUN_TS_2 + GAP ))
run_check "$LOGIN_HOST" "$LOGIN_SVC" OK; RUN_TS_3="$RUN_TS"
log "run 4 (CRITICAL, the incident)"
sleep_until $(( RUN_TS_3 + GAP ))
set_backend false
run_check "$LOGIN_HOST" "$LOGIN_SVC" CRITICAL; RUN_TS_4="$RUN_TS"
set_backend true
for pair in "$RUN_TS_1 $RUN_TS_2" "$RUN_TS_2 $RUN_TS_3" "$RUN_TS_3 $RUN_TS_4"; do
    set -- $pair
    (( $2 - $1 >= 60 )) || err "runs $1 and $2 are less than 60 s apart"
done

# Livestatus validation (data-model.md "Validation" / "before phase services")
mix="$(live_query services state 'Filter: groups >= e2e')"
[[ "$(wc -l <<<"$mix")" -ge 3 ]] || err "fewer than 3 e2e services in Livestatus"
grep -qx 0 <<<"$mix" || err "no OK e2e service in Livestatus"
grep -qx 2 <<<"$mix" || err "no CRITICAL e2e service in Livestatus"
row="$(live_query services 'state state_type last_check' \
    "Filter: host_name = $LOGIN_HOST" "Filter: description = $LOGIN_SVC")"
IFS=';' read -r st stt lc <<<"$row"
[[ "$st" == 2 && "$stt" == 1 ]] || err "E2E_Login is not CRITICAL/HARD after run 4 (state=$st type=$stt)"
(( lc >= RUN_TS_4 - 30 && lc <= RUN_TS_4 + 120 )) || err "E2E_Login last_check $lc is not within run 4 ($RUN_TS_4)"
for ((i = 0; i < 15; i++)); do
    n="$(site_sh "grep -c '^PROBLEM $LOGIN_HOST $LOGIN_SVC ' var/log/teaser-notifications.log 2>/dev/null" || true)"
    [[ "${n:-0}" == 1 ]] && break
    sleep 1
done
[[ "${n:-0}" == 1 ]] || err "expected exactly one PROBLEM notification line for $LOGIN_SVC, found ${n:-0} (FR-016)"
log "incident in place: run 4 = $RUN_TS_4"

# --- recorder (runs in the check_cep image against the site's Thruk) ----------------
rec() {
    podman run --rm --network "container:$CTR" --userns=keep-id:uid=1001,gid=1001 \
        --security-opt label=disable -v "$WORKDIR/out":/out \
        -v "$REPO/scripts/teaser/record-ui.js":/rec/record-ui.js:ro \
        -e NODE_PATH=/home/pwuser/node_modules --entrypoint node "$CEP_IMAGE" /rec/record-ui.js \
        "$@" --base http://127.0.0.1/demo --out /out --host "$LOGIN_HOST" --service "$LOGIN_SVC" >&2
}

notification_lines() { site_sh "cat var/log/teaser-notifications.log 2>/dev/null" || true; }

log "scene 1: services list while the incident is current"
rec services --script /out/glimpse.txt || err "recorder phase 'services' failed"
site_sh "cat \$(find var/tmp/check_cep/$LOGIN_HOST/$LOGIN_SVC/$RUN_TS_4/test-results -name video.webm | head -n 1)" \
    > "$WORKDIR/out/run4.webm" || err "cannot copy the video of run 4"
[[ -s "$WORKDIR/out/run4.webm" ]] || err "run 4 left no video (check the test's playwright.config.ts)"

log "run 5 (OK, the recovery)"
sleep_until $(( RUN_TS_4 + GAP ))
run_check "$LOGIN_HOST" "$LOGIN_SVC" OK; RUN_TS_5="$RUN_TS"
(( RUN_TS_5 - RUN_TS_4 >= 60 )) || err "runs 4 and 5 are less than 60 s apart"

# recovery notified, nothing else (FR-016)
for ((i = 0; i < 15; i++)); do
    notes="$(notification_lines)"
    grep -q "^RECOVERY $LOGIN_HOST $LOGIN_SVC " <<<"$notes" && break
    sleep 1
done
[[ "$(grep -c . <<<"$notes")" == 2 ]] \
    && grep -q "^PROBLEM $LOGIN_HOST $LOGIN_SVC " <<<"$notes" \
    && grep -q "^RECOVERY $LOGIN_HOST $LOGIN_SVC " <<<"$notes" \
    || err "unexpected notifications (want one PROBLEM and one RECOVERY for $LOGIN_SVC): $notes"

# before phase history: state OK, newest run is run 5; remember last_check
row="$(live_query services 'state last_check' "Filter: host_name = $LOGIN_HOST" "Filter: description = $LOGIN_SVC")"
IFS=';' read -r st L5 <<<"$row"
[[ "$st" == 0 ]] || err "E2E_Login is not OK before scenes 3/4 (state=$st)"
[[ "$(newest_ts "$LOGIN_HOST" "$LOGIN_SVC")" == "$RUN_TS_5" ]] || err "the newest run is not run 5"

log "scenes 3/4: history and report"
rec history --incident-ts "$RUN_TS_4" || err "recorder phase 'history' failed"

# after recording: nothing ran meanwhile, and the clicked report is the incident run
[[ "$(newest_ts "$LOGIN_HOST" "$LOGIN_SVC")" == "$RUN_TS_5" ]] || err "a check ran during the recording"
row="$(live_query services 'last_check is_executing' "Filter: host_name = $LOGIN_HOST" "Filter: description = $LOGIN_SVC")"
[[ "$row" == "$L5;0" ]] || err "E2E_Login was checked during the recording (last_check/is_executing: $row, expected $L5;0)"
forced="$(site_sh "grep -c 'SCHEDULE_FORCED_SVC_CHECK;$LOGIN_HOST;$LOGIN_SVC;' var/log/naemon.log" || true)"
[[ "$forced" == 5 ]] || err "Naemon log shows $forced forced checks of $LOGIN_SVC, expected 5"
opened="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["opened_ts"])' "$WORKDIR/out/marks.json")"
[[ "$opened" == "$RUN_TS_4" ]] || err "the recorder opened the report of run $opened, not of the incident run $RUN_TS_4"
started="$(site_sh "python3 -c 'import json; print(json.load(open(\"var/tmp/check_cep/$LOGIN_HOST/$LOGIN_SVC/$RUN_TS_4/test-meta.json\"))[\"started\"])'")" \
    || err "cannot read test-meta.json of run 4"
[[ "$started" == "$RUN_TS_4" ]] || err "test-meta.json of run 4 says started=$started, folder ts is $RUN_TS_4"

# --- assembly (data-model.md "Scene timeline") ------------------------------------
log "assembling"
SEG="$WORKDIR/seg"; mkdir -p "$SEG"
card "Your E2E tests as monitoring services" "$SEG/1.mp4"
norm "$WORKDIR/out/services.webm" "$SEG/2.mp4"
card "Inside a service" "$SEG/3.mp4"
norm "$WORKDIR/out/script.webm" "$SEG/4.mp4"
lead="$(lead_in "$WORKDIR/out/run4.webm")"
norm "$WORKDIR/out/run4.webm" "$SEG/5.mp4" -ss "$lead"
card "Back to OK: what happened?" "$SEG/6.mp4"
mark_s="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["report_click_ms"] / 1000)' "$WORKDIR/out/marks.json")"
norm "$WORKDIR/out/history-report.webm" "$SEG/7.mp4" -t "$mark_s"
card "Why it failed" "$SEG/8.mp4"
norm "$WORKDIR/out/history-report.webm" "$SEG/9.mp4" -ss "$mark_s"
: > "$SEG/list.txt"
for n in 1 2 3 4 5 6 7 8 9; do echo "file '$SEG/$n.mp4'" >> "$SEG/list.txt"; done
ffmpeg -loglevel error -y -f concat -safe 0 -i "$SEG/list.txt" -c copy "$WORKDIR/teaser.mp4" || err "cannot concatenate the scenes"

# conversion ladder: the first result within the gates wins
built=""
for step in "10 128" "8 128" "8 96"; do
    set -- $step
    gif_from "$WORKDIR/teaser.mp4" "$WORKDIR/teaser.gif" "$1" "$2" || err "GIF conversion failed"
    if $CHECK gif "$WORKDIR/teaser.gif" >/dev/null 2>"$WORKDIR/gate.err"; then built="$1 fps, $2 colours"; break; fi
    log "ladder step $1 fps/$2 colours rejected: $(cat "$WORKDIR/gate.err")"
done
[[ -n "$built" ]] || err "no conversion step fits the gates: $(cat "$WORKDIR/gate.err")"
log "GIF built with $built"

# publishability text scan (research R-10) before anything under docs/ is written
cp "$WORKDIR/out/glimpse.txt" "$WORKDIR/out/texts/glimpse.txt"
allow=()
while read -r addr; do [[ -n "$addr" ]] && allow+=(--allow-ip "$addr"); done < <(
    podman inspect --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{"\n"}}{{end}}' "$CTR" 2>/dev/null || true)
deny=()
host_fqdn="$(hostname -f 2>/dev/null || hostname)"
deny+=(--deny "$host_fqdn")
[[ "$host_fqdn" == *.* ]] && deny+=(--deny "${host_fqdn#*.}")
[[ -n "${OMD_SITE:-}" && "$OMD_SITE" != "$SITE" ]] && deny+=(--deny "$OMD_SITE")
$CHECK texts "$WORKDIR/out/texts" "${allow[@]}" "${deny[@]}" \
    || err "forbidden values in the recorded texts (FR-011), see the hits above"

if [[ "$TEASER_FRAMES" == 1 ]]; then
    mkdir -p "$WORKDIR/frames"
    ffmpeg -loglevel error -i "$WORKDIR/teaser.gif" -vf mpdecimate=hi=0:lo=0:frac=0 -fps_mode vfr \
        "$WORKDIR/frames/f%04d.png" || err "frame dump failed"
    echo "Frames: $WORKDIR/frames ($(find "$WORKDIR/frames" -type f | wc -l) distinct)" >&2
fi

# publish: same-directory copy, then an atomic rename
cp "$WORKDIR/teaser.gif" "$GIF_NEW" && mv -f "$GIF_NEW" "$GIF" || err "cannot write $GIF"
summary="$(ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0:s=x "$GIF")"
dur="$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$GIF")"
printf 'Generated docs/teaser.gif (%s bytes, %.1f s, %s)\n' "$(stat -c %s "$GIF")" "$dur" "$summary"
