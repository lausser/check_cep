#!/usr/bin/env python3
"""Compare two runs of the spec-033 skills benchmark (contracts/benchmark.md).

    python3 tests/authoring-eval/bench_compare.py before after > maintainer/benchmarks/authoring/comparison.md
    python3 tests/authoring-eval/bench_compare.py --allow-differ image after-2 after-034

`--allow-differ image` compares runs whose image differs by design (a new
release); every other condition must still agree.

Prints the comparison as markdown (data-model.md "Comparison").
Exit codes: 0 after total >= before total and no task went down;
1 otherwise (the table is printed anyway; the maintainer adds explanations);
2 the runs are not comparable (differing conditions are named) or unreadable.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parents[1] / "maintainer" / "benchmarks" / "authoring"
COMPARABLE_KEYS = ("image", "model", "effort", "reps", "time_limit_s")
ALLOW_DIFFER = ("image",)
SCORE_KEYS = ("S1", "S2", "S3", "S4", "S5")


def load_run(results: Path, run_id: str) -> tuple[dict, dict]:
    """(run.json, {(task, rep): record})."""
    run_dir = results / run_id
    conditions = json.loads((run_dir / "run.json").read_text())
    records = {}
    for path in sorted(run_dir.glob("*-r*.json")):
        rec = json.loads(path.read_text())
        records[(rec["task"], rec["rep"])] = rec
    return conditions, records


def load_task_meta(tasks_dir: Path) -> dict:
    meta = {}
    for manifest in sorted(tasks_dir.glob("*/task.json")):
        data = json.loads(manifest.read_text())
        meta[data["name"]] = data
    return meta


def max_score(task: dict) -> int:
    return 1 if task.get("kind") == "refusal" else len(SCORE_KEYS)


def exclusions(conditions: dict, records: dict, meta: dict, reps: int) -> dict:
    """task -> reason, for one run."""
    out = {e["task"]: e["reason"] for e in conditions.get("excluded", [])}
    for name, task in meta.items():
        if name in out:
            continue
        recs = [records.get((name, r)) for r in range(1, reps + 1)]
        if any(rec is None or rec["status"] not in ("scored", "timeout") for rec in recs):
            out[name] = "incomplete (missing or infra_error record)"
            continue
        skill = task.get("required_skill")
        if skill and any(skill not in (rec.get("skills_loaded") or []) for rec in recs):
            out[name] = f"skill not loaded ({skill})"
    return out


def _median(values):
    values = [v for v in values if isinstance(v, (int, float))]
    return round(statistics.median(values), 1) if values else None


def compare(results: Path, tasks_dir: Path, before_id: str, after_id: str,
            allow_differ: tuple = ()) -> tuple[str, int]:
    before_c, before_r = load_run(results, before_id)
    after_c, after_r = load_run(results, after_id)
    differing = [k for k in COMPARABLE_KEYS
                 if before_c.get(k) != after_c.get(k) and k not in allow_differ]
    allowed = [k for k in allow_differ if before_c.get(k) != after_c.get(k)]
    if differing:
        return f"runs are not comparable: {', '.join(differing)} differ\n", 2

    meta = load_task_meta(tasks_dir)
    reps = int(before_c["reps"])
    excluded = {**exclusions(before_c, before_r, meta, reps),
                **exclusions(after_c, after_r, meta, reps)}
    # Excluded in either run -> excluded from both totals.

    out = [f"# Skills benchmark: {before_id} vs {after_id}", "", "## Conditions", "",
           f"| | {before_id} | {after_id} |", "|---|---|---|"]
    for key in ("date", "image", "opencode_version", "model", "effort", "skills_source",
                "runner_commit", "reps", "time_limit_s"):
        out.append(f"| {key} | {before_c.get(key)} | {after_c.get(key)} |")
    for key in allowed:
        out += ["", f"{key} differs by design (--allow-differ {key})"]

    out += ["", "## Scores per task", "",
            "| Task | max/rep | before (per rep) | after (per rep) | before Σ | after Σ | Δ "
            "| median wall before (s) | median wall after (s) | wall flag |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    total_b = total_a = 0
    went_down, slower = [], []
    for name in sorted(meta):
        b = [before_r.get((name, r), {}) for r in range(1, reps + 1)]
        a = [after_r.get((name, r), {}) for r in range(1, reps + 1)]
        sb_, sa = sum(x.get("score", 0) for x in b), sum(x.get("score", 0) for x in a)
        wb, wa = _median(x.get("wall_s") for x in b), _median(x.get("wall_s") for x in a)
        flag = "slower" if wb is not None and wa is not None and wa > wb else ""
        if name in excluded:
            out.append(f"| {name} | {max_score(meta[name])} | — | — | — | — | excluded: "
                       f"{excluded[name]} | {wb} | {wa} | |")
            continue
        total_b, total_a = total_b + sb_, total_a + sa
        if sa < sb_:
            went_down.append(name)
        if flag:
            slower.append(name)
        out.append(f"| {name} | {max_score(meta[name])} | {[x.get('score') for x in b]} | "
                   f"{[x.get('score') for x in a]} | {sb_} | {sa} | {sa - sb_:+d} | {wb} | {wa} | {flag} |")
    out += ["", f"**Total** (excluded tasks left out of both): before {total_b}, after {total_a}, "
                f"Δ {total_a - total_b:+d}", ""]

    out += ["## SC-003: custom perfdata in the after run", "",
            "| Task | expected | after (per rep) | ok |", "|---|---|---|---|"]
    for name in sorted(meta):
        expected = meta[name].get("expected_perfdata")
        if expected is None:
            continue
        seen = [after_r.get((name, r), {}).get("custom_perfdata") for r in range(1, reps + 1)]
        ok = all(s is not None and sorted(set(s)) == sorted(set(expected)) for s in seen)
        out.append(f"| {name} | {sorted(expected)} | {seen} | {'yes' if ok else 'NO'} |")

    out += ["", "## Explanations", ""]
    for name in went_down:
        out.append(f"- **{name}** scored lower after the revision: _explanation required (FR-015)_")
    for name in slower:
        out.append(f"- **{name}** median wall time went up: _explanation required (SC-009)_")
    if not went_down and not slower:
        out.append("- No task scored lower and no task got slower.")
    out.append("")

    code = 0 if total_a >= total_b and not went_down else 1
    return "\n".join(out), code


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("before")
    parser.add_argument("after")
    parser.add_argument("--results-dir", type=Path, default=RESULTS)
    parser.add_argument("--tasks-dir", type=Path, default=HERE / "tasks")
    parser.add_argument("--allow-differ", action="append", choices=ALLOW_DIFFER, default=[],
                        help="a condition that may differ between the runs (only: image)")
    args = parser.parse_args(argv)
    try:
        text, code = compare(args.results_dir, args.tasks_dir, args.before, args.after,
                             tuple(args.allow_differ))
    except (OSError, ValueError, KeyError) as exc:
        print(f"bench_compare: cannot read runs: {exc}", file=sys.stderr)
        return 2
    (sys.stderr if code == 2 else sys.stdout).write(text)
    return code


if __name__ == "__main__":
    sys.exit(main())
