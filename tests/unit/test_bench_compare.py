"""Unit tests for tests/authoring-eval/bench_compare.py (spec 033, no image)."""

import importlib.util
import json
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parents[1] / "authoring-eval" / "bench_compare.py"
_spec = importlib.util.spec_from_file_location("bench_compare", _SCRIPT)
bc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bc)

COND = {"image": "localhost/check_cep:ai-0.32.0@abc", "model": "in-house/bench-model", "effort": "high",
        "reps": 3, "time_limit_s": 2700, "excluded": []}
TASKS = {
    "Pos": {"name": "Pos", "kind": "positive", "expected_perfdata": [], "required_skill": None},
    "Val": {"name": "Val", "kind": "positive", "expected_perfdata": ["account_balance"],
            "required_skill": None},
    "Sak": {"name": "Sak", "kind": "positive", "expected_perfdata": [],
            "required_skill": "sakuli-migration"},
    "Ref": {"name": "Ref", "kind": "refusal", "expected_perfdata": None, "required_skill": None},
}


def _setup(tmp_path, before_scores, after_scores, after_cond=None, loaded=("sakuli-migration",),
           after_perf=None):
    tasks_dir = tmp_path / "tasks"
    for name, meta in TASKS.items():
        (tasks_dir / name).mkdir(parents=True)
        (tasks_dir / name / "task.json").write_text(json.dumps(meta))
    results = tmp_path / "results"
    for run_id, scores, cond in (("before", before_scores, COND), ("after", after_scores, after_cond or COND)):
        run_dir = results / run_id
        run_dir.mkdir(parents=True)
        (run_dir / "run.json").write_text(json.dumps(cond))
        for name in TASKS:
            for rep in (1, 2, 3):
                perf = (after_perf or {}).get(name) if run_id == "after" else None
                rec = {"task": name, "rep": rep, "status": "scored",
                       "score": scores.get(name, 3), "wall_s": 100.0,
                       "custom_perfdata": perf if perf is not None else TASKS[name]["expected_perfdata"] or [],
                       "skills_loaded": list(loaded)}
                (run_dir / f"{name}-r{rep}.json").write_text(json.dumps(rec))
    return results, tasks_dir


def test_refuses_differing_conditions(tmp_path):
    results, tasks = _setup(tmp_path, {}, {}, after_cond={**COND, "effort": "low", "reps": 2})
    text, code = bc.compare(results, tasks, "before", "after")
    assert code == 2 and "effort" in text and "reps" in text


def test_equal_scores_exit_0_and_sc003_section(tmp_path):
    results, tasks = _setup(tmp_path, {}, {})
    text, code = bc.compare(results, tasks, "before", "after")
    assert code == 0
    assert "## SC-003" in text and "| Sak |" in text and "| Val | ['account_balance']" in text
    assert "| Ref |" not in text.split("## SC-003")[1]


def test_per_task_regression_exits_1_even_if_total_higher(tmp_path):
    results, tasks = _setup(tmp_path, {"Pos": 4, "Val": 2}, {"Pos": 3, "Val": 5})
    text, code = bc.compare(results, tasks, "before", "after")
    assert code == 1 and "**Pos** scored lower" in text


def test_skill_not_loaded_excludes_task_from_both_totals(tmp_path):
    results, tasks = _setup(tmp_path, {"Sak": 5}, {"Sak": 0}, loaded=())
    text, code = bc.compare(results, tasks, "before", "after")
    assert "excluded: skill not loaded (sakuli-migration)" in text
    assert code == 0


def test_run_json_exclusion_applies_to_both_runs(tmp_path):
    results, tasks = _setup(tmp_path, {"Ref": 1}, {"Ref": 0},
                            after_cond={**COND, "excluded": [{"task": "Ref", "reason": "endpoint down"}]})
    text, code = bc.compare(results, tasks, "before", "after")
    assert "excluded: endpoint down" in text and code == 0


def test_sc003_flags_unrequested_perfdata(tmp_path):
    results, tasks = _setup(tmp_path, {}, {}, after_perf={"Pos": ["balance"]})
    text, _ = bc.compare(results, tasks, "before", "after")
    sc003 = text.split("## SC-003")[1]
    assert "| Pos | [] |" in sc003 and "| NO |" in sc003


def test_main_exit_codes(tmp_path, capsys):
    results, tasks = _setup(tmp_path, {}, {})
    assert bc.main(["before", "after", "--results-dir", str(results), "--tasks-dir", str(tasks)]) == 0
    assert bc.main(["before", "missing", "--results-dir", str(results), "--tasks-dir", str(tasks)]) == 2


def test_differing_image_needs_allow_differ(tmp_path, capsys):
    """Spec 034 FR-020: the after-034 run uses a new image by design."""
    results, tasks = _setup(tmp_path, {}, {}, after_cond={**COND, "image": "localhost/check_cep:ai-0.34.0@def"})
    base = ["before", "after", "--results-dir", str(results), "--tasks-dir", str(tasks)]
    assert bc.main(base) == 2
    capsys.readouterr()
    assert bc.main(base + ["--allow-differ", "image"]) == 0
    assert "image differs by design (--allow-differ image)" in capsys.readouterr().out


def test_allow_differ_only_accepts_image(tmp_path):
    results, tasks = _setup(tmp_path, {}, {})
    with pytest.raises(SystemExit) as exc:
        bc.main(["before", "after", "--results-dir", str(results), "--tasks-dir", str(tasks),
                 "--allow-differ", "model"])
    assert exc.value.code == 2


def test_allow_differ_image_still_scores(tmp_path):
    results, tasks = _setup(tmp_path, {"Pos": 5}, {"Pos": 3},
                            after_cond={**COND, "image": "localhost/check_cep:ai-0.34.0@def"})
    text, code = bc.compare(results, tasks, "before", "after", allow_differ=("image",))
    assert code == 1 and "**Pos** scored lower" in text
