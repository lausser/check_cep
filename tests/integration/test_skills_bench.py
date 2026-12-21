"""Spec-033 skills benchmark: the frozen task set, run task x rep (1..3).

Gated twice (FR-016): CEP_AI_EVAL=1 and CEP_BENCH_RUN=<run-id>; otherwise
every case skips. Low scores are data, not test failures: a case fails only
on infra_error (rerun it) or a harness error. See contracts/benchmark.md.

    CEP_AI_EVAL=1 CEP_AI_IMAGE=localhost/check_cep:ai-0.32.0 \
    CEP_OPENCODE_CONFIG=~/.config/opencode/cep-providers.json \
    OPENCODE_MODEL=in-house/bench-model CEP_BENCH_EXPECT_EFFORT=high OPENAI_API_KEY=... \
    CEP_BENCH_RUN=before CEP_BENCH_SKILLS=git:eac413e \
    pytest -m skills_bench tests/integration/test_skills_bench.py -v
"""

from __future__ import annotations

import datetime
import os
import subprocess
import time

import pytest

import authoring_eval_support as aes
import skills_bench_support as sb
from conftest import requires_ai_image, requires_skills_bench

REPS = (1, 2, 3)
RUN_ID = os.environ.get("CEP_BENCH_RUN", "")
SKILLS_SOURCE = os.environ.get("CEP_BENCH_SKILLS", "worktree")
EXPECT_EFFORT = os.environ.get("CEP_BENCH_EXPECT_EFFORT", "high")

try:
    TASKS = sb.load_tasks()
except ValueError:  # surfaced by test_skills_bench_support; keep collection alive
    TASKS = []


def _image_id(image: str) -> str:
    proc = subprocess.run(["podman", "image", "inspect", "--format", "{{.Id}}", image],
                          capture_output=True, text=True, timeout=30)
    return proc.stdout.strip()[:12]


def _opencode_version(image: str) -> str:
    proc = subprocess.run(["podman", "run", "--rm", "--network=none", "--entrypoint",
                           "opencode", image, "--version"],
                          capture_output=True, text=True, timeout=120)
    return proc.stdout.strip()


def _git_head() -> str:
    proc = subprocess.run(["git", "-C", str(sb.REPO_ROOT), "rev-parse", "--short", "HEAD"],
                          capture_output=True, text=True, timeout=30)
    return proc.stdout.strip()


@pytest.fixture(scope="session")
def bench(tmp_path_factory):
    """Verify model, effort and skills before the first task; write/check run.json.

    Aborts the whole session (exit 3, no result files) when the model does
    not resolve, the effort differs, or the mounted skills are not the
    selected source (FR-015a, contracts/benchmark.md).
    """
    image = aes.CEP_AI_IMAGE
    tmp = tmp_path_factory.mktemp("skills")
    try:
        mounts = sb.skills_mounts(SKILLS_SOURCE, tmp)
        model, effort = sb.verify_model(image, mounts, {"OPENCODE_MODEL": aes.OPENCODE_MODEL})
        if effort != EXPECT_EFFORT:
            raise sb.ModelCheckError(f"effort {effort!r} != expected {EXPECT_EFFORT!r}")
        digests = sb.skill_digests(image, mounts)
        expected = sb.host_skill_digests(mounts)
        if digests != expected:
            raise sb.ModelCheckError(f"mounted skills differ from {SKILLS_SOURCE}: {digests} != {expected}")
    except (sb.ModelCheckError, ValueError, subprocess.SubprocessError) as exc:
        pytest.exit(f"skills benchmark aborted before the first task: {exc}", returncode=3)
    print(f"\nmodel={model} effort={effort}")

    source = SKILLS_SOURCE if SKILLS_SOURCE != "worktree" else f"worktree:{_git_head()}"
    conditions = {
        "run_id": RUN_ID,
        "date": datetime.date.today().isoformat(),
        "image": f"{image}@{_image_id(image)}",
        "opencode_version": _opencode_version(image),
        "model": sb.public_model_id(model),
        "effort": effort,
        "skills_source": source,
        "skills_digest": digests,
        "runner_commit": _git_head(),
        "reps": len(REPS),
        "time_limit_s": sb.TIME_LIMIT_S,
    }
    run_dir = sb.RESULTS_DIR / RUN_ID
    try:
        sb.write_or_check_run_record(run_dir, conditions)
    except sb.RunConditionsMismatch as exc:
        pytest.exit(f"cannot resume run {RUN_ID!r}: {exc}", returncode=3)
    return {"mounts": mounts, "model": sb.public_model_id(model), "effort": effort, "digests": digests,
            "run_dir": run_dir}


@pytest.mark.skills_bench
@requires_skills_bench
@requires_ai_image
@pytest.mark.parametrize("rep", REPS, ids=lambda r: f"r{r}")
@pytest.mark.parametrize("task", TASKS, ids=lambda t: t.name)
def test_skills_bench(task, rep, bench, tmp_path):
    run_dir = bench["run_dir"]
    if sb.existing_status(run_dir, task.name, rep) in ("scored", "timeout"):
        pytest.skip(f"{task.name} r{rep}: final record exists (resume)")

    ws = sb.prepare_task_workspace(task, tmp_path)
    started = time.monotonic()
    result = sb.drive_session(task, ws, bench["mounts"])
    wall_s = round(time.monotonic() - started, 1)
    status = sb.classify(result)

    outcome, outcome_note = sb.run_outcome(task, ws)
    record = {"model": bench["model"], "effort": bench["effort"], "status": status,
              "wall_s": wall_s, "outcome": outcome, "outcome_note": outcome_note,
              "skills_digest": bench["digests"],
              "skills_loaded": sb.skills_loaded(ws) if task.required_skill else None}
    if status == "infra_error":
        record["notes"] = ["infra_error: provider quota/availability; rerun this record"]
        sb.write_task_run(run_dir, task, rep, record)
        pytest.fail(f"{task.name} r{rep}: infra_error — rerun:\n{result.combined_output[-1500:]}")

    scored = sb.score_task_run(task, ws, result, bench["mounts"],
                               sb.judge_answer_path(run_dir, task.name, rep))
    record.update(scores={k: scored[k] for k in ("S1", "S2", "S3", "S4", "S5")},
                  custom_perfdata=scored["custom_perfdata"], notes=scored["notes"])
    # Read inside the test: tmp_path (the workspace) is gone afterwards.
    record["refusal_marker"], record["refusal_marker_note"] = sb.refusal_marker(
        task, ws, record["scores"])
    path = sb.write_task_run(run_dir, task, rep, record)
    print(f"\n{task.name} r{rep}: {status} {record['scores']} -> {path.name}")


# ---------------------------------------------------------------------------
# Freeze-time probe validation (T021): no AI, only the image. Each positive
# task's ideal test passes on the original page with exactly the expected
# custom perfdata, and fails on the mutated page.
# ---------------------------------------------------------------------------

@requires_ai_image
@pytest.mark.parametrize("task", [t for t in TASKS if t.kind == "positive"], ids=lambda t: t.name)
def test_mutation_probe(task, tmp_path):
    result = sb.validate_probe(task, tmp_path)
    assert result["original_exit"] == 0, f"ideal test fails on the original page:\n{result['original_tail']}"
    assert result["labels"] == sorted(task.expected_perfdata), result["labels"]
    assert result["mutated_exit"] != 0, f"ideal test still passes on the mutated page:\n{result['mutated_tail']}"
