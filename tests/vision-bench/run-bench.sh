#!/usr/bin/env bash
# Vision benchmark driver (spec 032, contracts/bench-cli.md).
#
#   ENGINE=<id> [BASELINE=<id>] [SKIP_FEATURE_CASES=1] [IMAGE=<tag>] [BASELINE_IMAGE=<tag>] \
#   [RESOURCE_RUN_ID=<run id>] [BENCH_ROUNDS=<n>] tests/vision-bench/run-bench.sh
#
# Runs protocol.rounds rounds. Each round runs one check_cep check per engine,
# the engines in a seeded random order (recorded), each in a fresh container:
# the first match of a round is that engine's cold sample. Merges the rounds
# into maintainer/benchmarks/vision/reports/<engine>/<run id>/report.json +
# summary.md. With BASELINE the
# baseline and the candidate share one run id and the candidate's report says
# protocol.pairedWith = baseline/<run id>.
#
# Exit: 0 complete, 2 inconclusive (a round missing, variability), 3 run error.
set -uo pipefail

REPO=$(cd "$(dirname "$0")/../.." && pwd)
BENCH="$REPO/tests/vision-bench"
REPORTS="$REPO/maintainer/benchmarks/vision/reports"
IMG_TOOLS=${TOOLS_IMAGE:-check_cep:test}
ENGINE=${ENGINE:?ENGINE=<id> is required}
BASELINE=${BASELINE:-}
SKIP=${SKIP_FEATURE_CASES:-0}
[ "$SKIP" = "1" ] || SKIP=0

die() { echo "run-bench: $*" >&2; exit 3; }

# Node inside the image, repository mounted under /home/pwuser (ESM resolution).
node_ro() {
  podman run --rm --network=none --security-opt label=disable -v "$REPO:/home/pwuser/repo:ro" \
    --entrypoint node "$IMG_TOOLS" "$@"
}
node_rw() {
  podman run --rm --network=none --userns=keep-id:uid=1001,gid=1001 --security-opt label=disable \
    -v "$REPO:/home/pwuser/repo" --entrypoint node "$IMG_TOOLS" "$@"
}

[ -f "$BENCH/gate/gate.json" ] || die "gate/gate.json missing"
[ -f "$BENCH/corpus/manifest.json" ] || die "corpus/manifest.json missing"

ENGINES=("$ENGINE")
[ -n "$BASELINE" ] && ENGINES=("$BASELINE" "$ENGINE")
declare -A IMAGES
IMAGES[$ENGINE]=${IMAGE:-check_cep:bench-$ENGINE}
[ -n "$BASELINE" ] && IMAGES[$BASELINE]=${BASELINE_IMAGE:-check_cep:bench-$BASELINE}
for e in "${ENGINES[@]}"; do
  podman image exists "${IMAGES[$e]}" || die "image ${IMAGES[$e]} missing (make bench-image ENGINE=$e)"
done

# Protocol values, timeout and the per-round engine order, computed once.
eval "$(node_ro --input-type=module -e '
  import fs from "node:fs";
  import { caseOrder } from "/home/pwuser/repo/tests/vision-bench/harness/classify.mjs";
  const [skip, ...engines] = process.argv.slice(1);
  const gate = JSON.parse(fs.readFileSync("/home/pwuser/repo/tests/vision-bench/gate/gate.json", "utf8"));
  const manifest = JSON.parse(fs.readFileSync("/home/pwuser/repo/tests/vision-bench/corpus/manifest.json", "utf8"));
  const p = gate.protocol;
  const cases = manifest.cases.filter((c) => !(skip === "1" && c.feature)).length;
  const timeout = Math.ceil(120 + (1 + cases * (p.warmupPerCase + p.measuredPerCasePerRound)) * p.caseTimeLimitMs / 1000);
  console.log(`ROUNDS=${p.rounds}; SEED=${p.seed}; TIMEOUT=${timeout}; CASES=${cases}`);
  for (let r = 1; r <= p.rounds; r += 1) {
    console.log(`ORDER_${r}="${caseOrder(engines, p.seed, r).join(" ")}"`);
  }
' "$SKIP" "${ENGINES[@]}")" || die "cannot read gate/manifest"

# BENCH_ROUNDS: try the pipeline with fewer rounds; such a report is always
# inconclusive ("missing rounds") and must not be committed.
ROUNDS=${BENCH_ROUNDS:-$ROUNDS}
RUN_ID=$(date -u +%Y%m%dT%H%M%SZ)
MANIFEST_SHA=$(sha256sum "$BENCH/corpus/manifest.json" | cut -d' ' -f1)
GATE_SHA=$(sha256sum "$BENCH/gate/gate.json" | cut -d' ' -f1)
echo "run-bench: run $RUN_ID, engines ${ENGINES[*]}, $ROUNDS rounds, $CASES cases, check timeout ${TIMEOUT}s"

# The protocol travels inside the corpus layer (git-ignored copy).
node_rw --input-type=module -e '
  import fs from "node:fs";
  const g = JSON.parse(fs.readFileSync("/home/pwuser/repo/tests/vision-bench/gate/gate.json", "utf8"));
  fs.writeFileSync("/home/pwuser/repo/tests/vision-bench/corpus/gate-protocol.json",
    JSON.stringify({ protocol: g.protocol, tolerances: g.tolerances }, null, 2) + "\n");
' || die "cannot write corpus/gate-protocol.json"

OMD_TMP=$(mktemp -d /tmp/vision-bench-omd.XXXXXX)
trap 'rm -rf "$OMD_TMP"' EXIT
declare -A ROUND_FILES COMMAND
SEQUENCE=()
for ((r = 1; r <= ROUNDS; r++)); do
  order_var="ORDER_$r"
  for e in ${!order_var}; do
    SEQUENCE+=("$e")
    rounds_dir="$REPORTS/$e/$RUN_ID/rounds/r$(printf %02d "$r")"
    mkdir -p "$rounds_dir" && chmod 777 "$rounds_dir"
    cmd=(python3 "$REPO/src/check_cep" --image "${IMAGES[$e]}"
      --host-name vision-bench --service-description "$e" --probe-location bench
      --test-artifact "$BENCH/harness" --test-artifact "$BENCH/corpus"
      --result-dir "$rounds_dir/%t" --timeout "$TIMEOUT"
      --environ "VISION_BENCH_ENGINE=$e" --environ "VISION_BENCH_ROUND=$r" --environ "VISION_BENCH_SEED=$SEED"
      --environ "VISION_BENCH_BUDGET_S=$TIMEOUT" --environ "VISION_BENCH_SKIP_FEATURE_CASES=$SKIP")
    [ -n "${COMMAND[$e]:-}" ] || COMMAND[$e]="${cmd[*]}"
    started=$(date +%s)
    output=$(OMD_ROOT="$OMD_TMP" "${cmd[@]}" 2>&1)
    status=$?
    found=$(find "$rounds_dir" -path '*/vision-bench/round.json' | head -1)
    if [ "$status" -eq 0 ] && [ -n "$found" ]; then
      ROUND_FILES[$e]="${ROUND_FILES[$e]:-} ${found#"$REPO"/}"
      echo "run-bench: round $r/$ROUNDS $e ok ($(( $(date +%s) - started ))s)"
    else
      echo "run-bench: round $r/$ROUNDS $e MISSING (check_cep exit $status): $(echo "$output" | head -1)"
    fi
  done
done

# Environment, once per engine.
cpu=$(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2- | sed 's/^ *//')
kernel=$(uname -r)
podman_version=$(podman version --format '{{.Client.Version}}')
commit="$(git -C "$REPO" rev-parse HEAD)$( [ -n "$(git -C "$REPO" status --porcelain)" ] && echo -dirty)"
cep_version=$(cat "$REPO/VERSION")
worst=0
for e in "${ENGINES[@]}"; do
  image=${IMAGES[$e]}
  out="$REPORTS/$e/$RUN_ID"
  read -r node_version pw_version < <(podman run --rm --network=none --entrypoint bash "$image" -lc \
    'echo "$(node --version) $(npx playwright --version | cut -d" " -f2)"')
  meta="$out/rounds"
  paired=""
  [ -n "$BASELINE" ] && [ "$e" != "$BASELINE" ] && paired="$BASELINE/$RUN_ID"
  node_rw --input-type=module -e '
    import fs from "node:fs";
    const [dir, engineId, cpu, kernel, podman, digest, size, node, playwright, cep, commit, command,
      runId, manifestSha, gateSha, pairedWith, sequence, skip, resourceRunId] = process.argv.slice(1);
    const bench = "/home/pwuser/repo/tests/vision-bench";
    const engines = JSON.parse(fs.readFileSync(`${bench}/engines.json`, "utf8")).engines;
    const base = engineId.startsWith("feature-")
      ? { ...engines.find((x) => x.id === "baseline"), id: engineId, kind: "refresh" }
      : engines.find((x) => x.id === engineId);
    if (!base) { console.error(`unknown engine ${engineId}`); process.exit(1); }
    const smokeFile = `/home/pwuser/repo/maintainer/benchmarks/vision/reports/${engineId}/smoke.json`;
    const engine = { ...base, smoke: fs.existsSync(smokeFile) ? JSON.parse(fs.readFileSync(smokeFile, "utf8")) : base.smoke };
    delete engine.adapter;
    fs.writeFileSync(`${dir}/engine.json`, JSON.stringify(engine));
    fs.writeFileSync(`${dir}/environment.json`, JSON.stringify({ cpuModel: cpu, kernel, podman, imageDigest: digest,
      imageSizeBytes: Number(size), node, playwright, cepVersion: cep, commit, command }));
    fs.writeFileSync(`${dir}/run.json`, JSON.stringify({ runId, manifestSha256: manifestSha, gateSha256: gateSha,
      pairedWith: pairedWith || null, roundOrder: sequence.split(" "), skipFeatureCases: skip === "1",
      resourceRunId: resourceRunId || null }));
  ' "/home/pwuser/repo/${meta#"$REPO"/}" "$e" "$cpu" "$kernel" "$podman_version" \
    "$(podman image inspect --format '{{.Id}}' "$image")" "$(podman image inspect --format '{{.Size}}' "$image")" \
    "$node_version" "$pw_version" "$cep_version" "$commit" "${COMMAND[$e]:-}" \
    "$RUN_ID" "$MANIFEST_SHA" "$GATE_SHA" "$paired" "${SEQUENCE[*]}" "$SKIP" "${RESOURCE_RUN_ID:-}" \
    || die "cannot write run metadata for $e"
  rel_out="/home/pwuser/repo/${out#"$REPO"/}"
  rounds_args=()
  for f in ${ROUND_FILES[$e]:-}; do rounds_args+=("/home/pwuser/repo/$f"); done
  node_rw /home/pwuser/repo/tests/vision-bench/harness/merge.mjs report \
    --manifest /home/pwuser/repo/tests/vision-bench/corpus/manifest.json \
    --gate /home/pwuser/repo/tests/vision-bench/gate/gate.json \
    --engine "$rel_out/rounds/engine.json" --environment "$rel_out/rounds/environment.json" \
    --run "$rel_out/rounds/run.json" --out "$rel_out" "${rounds_args[@]}"
  status=$?
  case $status in
    0) ;;
    2) [ $worst -lt 2 ] && worst=2 ;;
    *) die "merge failed for $e (exit $status)" ;;
  esac
  echo "run-bench: report $out/report.json"
done
exit $worst
