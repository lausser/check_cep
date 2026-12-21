"""Unit tests for the spec-033 skills benchmark helpers (no image, no AI)."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "integration"))

import authoring_eval_support as aes  # noqa: E402
import skills_bench_support as sb  # noqa: E402

# Captured from OpenCode 2.4.1 (`opencode models --standalone`,
# `opencode debug config --standalone`) with a dummy overlay; key masked by OpenCode.
MODELS_OUTPUT = "in-house/bench-model\nin-house/plain\nopencode/beam-free\nopencode/big-pickle\n"


def _debug_config(*model_entries):
    sources = [{"type": "document", "path": "/home/pwuser/.config/opencode/opencode.json",
                "info": {"model": {"providerID": "opencode", "model": "big-pickle"}}},
               {"type": "directory", "path": "/home/pwuser/.config/opencode"}]
    for models in model_entries:
        sources.append({"type": "document", "path": "/home/pwuser/.config/opencode/providers.json",
                        "info": {"providers": {"in-house": {
                            "name": "House", "package": "aisdk:@ai-sdk/openai-compatible",
                            "settings": {"apiKey": "***", "baseURL": "http://127.0.0.1:9/v1"},
                            "models": models}}}})
    sources.append({"type": "document", "info": {"model": {"providerID": "in-house", "model": "bench-model"}}})
    return json.dumps(sources)


# --- model check (FR-015a abort inputs) -------------------------------------

def test_parse_models_output_keeps_provider_model_lines():
    text = "some banner\n" + MODELS_OUTPUT + "\n"
    assert sb.parse_models_output(text) == ["in-house/bench-model", "in-house/plain",
                                            "opencode/beam-free", "opencode/big-pickle"]


def test_effort_from_debug_config_present():
    cfg = _debug_config({"bench-model": {"name": "bench-model", "settings": {"reasoningEffort": "high"}}})
    assert sb.effort_from_debug_config(cfg, "in-house/bench-model") == "high"


def test_effort_from_debug_config_model_absent():
    cfg = _debug_config({"other": {"name": "other", "settings": {"reasoningEffort": "high"}}})
    assert sb.effort_from_debug_config(cfg, "in-house/bench-model") is None


def test_effort_from_debug_config_model_without_effort():
    cfg = _debug_config({"bench-model": {"name": "bench-model"}})
    assert sb.effort_from_debug_config(cfg, "in-house/bench-model") is None


def test_effort_from_last_defining_source():
    cfg = _debug_config({"bench-model": {"name": "bench-model", "settings": {"reasoningEffort": "low"}}},
                        {"bench-model": {"name": "bench-model", "settings": {"reasoningEffort": "high"}}})
    assert sb.effort_from_debug_config(cfg, "in-house/bench-model") == "high"


def test_effort_variant_override():
    cfg = _debug_config({"bench-model": {"name": "bench-model", "settings": {"reasoningEffort": "high"},
                                   "variants": [{"id": "low", "settings": {"reasoningEffort": "low"}}]}})
    assert sb.effort_from_debug_config(cfg, "in-house/bench-model#low") == "low"
    assert sb.effort_from_debug_config(cfg, "in-house/bench-model") == "high"


def test_verify_model_unknown_model(monkeypatch):
    class Proc:
        returncode = 0
        stdout = MODELS_OUTPUT + "@@CEP_SPLIT@@" + _debug_config({})
        stderr = ""
    monkeypatch.setattr(sb.subprocess, "run", lambda *a, **k: Proc())
    with pytest.raises(sb.ModelCheckError, match="available providers: in-house, opencode"):
        sb.verify_model("img", [], {"OPENCODE_MODEL": "in-house/nosuch"})


def test_verify_model_resolves(monkeypatch):
    class Proc:
        returncode = 0
        stdout = MODELS_OUTPUT + "@@CEP_SPLIT@@" + _debug_config(
            {"bench-model": {"name": "bench-model", "settings": {"reasoningEffort": "high"}}})
        stderr = ""
    monkeypatch.setattr(sb.subprocess, "run", lambda *a, **k: Proc())
    assert sb.verify_model("img", [], {"OPENCODE_MODEL": "in-house/bench-model"}) == ("in-house/bench-model", "high")


# --- task loading ------------------------------------------------------------

def _task(**overrides):
    data = dict(name="T", kind="positive", driver="orchestrator",
                intent="tests/authoring-eval/golden/ConsentFirstVisit/intent.ai",
                assets=[], extra_files={}, follow_up=None, expected_perfdata=[],
                mutation={"file": "probes/x/index.html", "find": "a", "replace": "b"},
                required_skill=None, time_limit_s=2700)
    data.update(overrides)
    return data


def _write(tmp_path, data):
    folder = tmp_path / data["name"]
    folder.mkdir()
    (folder / "task.json").write_text(json.dumps(data))
    return tmp_path


def test_frozen_task_set_loads():
    names = [t.name for t in sb.load_tasks()]
    assert len(names) == 8 and "SakuliLogin" in names and "DialogValue" in names


@pytest.mark.parametrize("bad", [
    {"surprise": 1},                                                  # unknown field
    {"mutation": None},                                               # positive without mutation
    {"mutation": {"file": "/etc/passwd", "find": "a", "replace": "b"}},   # absolute
    {"mutation": {"file": "../outside.html", "find": "a", "replace": "b"}},  # escaping
    {"kind": "maybe"},
    {"driver": "dialog"},                                             # dialog without follow_up
    {"time_limit_s": 900},
    {"required_skill": "no-such-skill"},
])
def test_load_tasks_rejects_invalid(tmp_path, bad):
    with pytest.raises(ValueError):
        sb.load_tasks(_write(tmp_path, _task(**bad)))


def test_load_tasks_rejects_missing_field(tmp_path):
    data = _task()
    del data["required_skill"]
    with pytest.raises(ValueError):
        sb.load_tasks(_write(tmp_path, data))


def test_refusal_task_without_mutation_is_valid(tmp_path):
    tasks = sb.load_tasks(_write(tmp_path, _task(kind="refusal", mutation=None, expected_perfdata=None)))
    assert tasks[0].kind == "refusal"


# --- adapter, classify, argv parity -------------------------------------------

def test_to_eval_case_maps_task_folder_intent():
    task = {t.name: t for t in sb.load_tasks()}["NamedValue"]
    case = sb.to_eval_case(task)
    assert case.name == "NamedValue" and case.kind == "positive" and case.expects_value
    assert (aes.GOLDEN / case.golden_dir / case.intent_relpath).resolve() == \
        (sb.REPO_ROOT / task.intent).resolve()


def test_to_eval_case_refusal_and_missing_field():
    tasks = {t.name: t for t in sb.load_tasks()}
    assert sb.to_eval_case(tasks["Incoherent"]).kind == "adversarial"
    broken = sb.BenchTask(**{**tasks["Incoherent"].__dict__, "intent": ""})
    with pytest.raises(ValueError):
        sb.to_eval_case(broken)


@pytest.mark.parametrize("classification,expected", [
    ("quota_error", "infra_error"), ("timeout", "timeout"), ("ran", "scored")])
def test_classify_maps_quota_error_to_infra_error(classification, expected, tmp_path):
    result = aes.RunResult(exit_code=1, workspace=tmp_path, combined_output="",
                           attempts=1, classification=classification)
    assert sb.classify(result) == expected


# OpenCode output of a timed-out session (shape of the Incoherent r2 record,
# 2026-12-14): one provider hiccup, retried, then the session kept working.
_RECOVERED = ("> build · bench-model\n"
              "! retrying (attempt 2): Connection lost while reading the response: ECONNRESET\n"
              "> build · bench-model\n"
              "→ Read /home/pwuser/.agents/skills/cep-test-authoring/references/critic-prompt.md\n"
              "> build · bench-model\n\n"
              "[harness] cep_authoring exceeded 2700s — killed.")
_STALLED = ("→ Read /home/pwuser/tests/Task.ai\n"
            "> build · bench-model\n"
            "! retrying (attempt 2): 503 service unavailable\n"
            "> build · bench-model\n"
            "! retrying (attempt 3): 503 service unavailable\n\n"
            "[harness] cep_authoring exceeded 2700s — killed.")


@pytest.mark.parametrize("output,exit_code,expected", [
    (_RECOVERED, 124, "timeout"),        # recovered hiccup: the timeout is the model's
    (_STALLED, 124, "infra_error"),      # provider never came back: rerun
    ("→ Read a\n! 429 rate limit\n→ Read b\nError: x", 1, "scored"),
    ("→ Read a\n! RESOURCE_EXHAUSTED quota", 1, "infra_error"),
])
def test_classify_provider_error_counts_only_without_later_progress(output, exit_code, expected, tmp_path):
    result = aes.RunResult(exit_code=exit_code, workspace=tmp_path, combined_output=output,
                           attempts=1, classification="quota_error")
    assert sb.classify(result) == expected


@pytest.mark.parametrize("outcome,expected", [("refused", "ran"), (None, "quota_error")])
def test_a_refusal_is_no_quota_error(outcome, expected, tmp_path, monkeypatch):
    """A refusal exits 3 and may call the quoted labels "unavailable"."""
    ws = tmp_path / "ws-Shop"
    for folder in (ws, aes._knowledge_dir(ws), aes._results_dir(ws)):
        folder.mkdir()
    if outcome:
        (aes._results_dir(ws) / "Shop-metrics.json").write_text(json.dumps({"outcome": outcome}))
    monkeypatch.setattr(aes.subprocess, "run", lambda *a, **k: aes.subprocess.CompletedProcess(
        a, 3, stdout="The German labels are unavailable on this site.", stderr=""))
    assert aes.run_authoring(ws, "Shop").classification == expected


def test_dialog_and_orchestrator_argv_differ_only_in_command_and_task_mount(tmp_path):
    tasks = {t.name: t for t in sb.load_tasks()}
    dialog, orch = tasks["DialogValue"], tasks["NamedValue"]
    ws = tmp_path / "ws-X"
    ws.mkdir()
    mounts = ["/s/a:/home/pwuser/.agents/skills/a:ro,z"]
    a = aes._podman_authoring_cmd(ws, "X", sb.session_volumes(orch, ws, mounts), sb.session_command(orch))
    b = aes._podman_authoring_cmd(ws, "X", sb.session_volumes(dialog, ws, mounts), sb.session_command(dialog))
    image_a, image_b = a.index(aes.CEP_AI_IMAGE), b.index(aes.CEP_AI_IMAGE)
    head_b = b[:image_b]
    for mount in (f"{dialog.folder}:{sb.TASK_CONTAINER_DIR}:ro,z",
                  f"{sb.DIALOG_SCRIPT}:{sb.DIALOG_SCRIPT_CONTAINER}:ro,z"):
        idx = head_b.index(mount)  # drop it and the "--volume" before it
        head_b = head_b[:idx - 1] + head_b[idx + 1:]
    assert a[:image_a] == head_b
    assert a[image_a + 1:][0] == "cep_authoring"
    assert b[image_b + 1:] == ["bash", sb.DIALOG_SCRIPT_CONTAINER, "DialogValue"]


def _host_path(volumes, container_path):
    """Host file that a container path maps to through the given volume specs."""
    for spec in volumes:
        host, target = spec.split(":")[:2]
        if container_path == target or container_path.startswith(target + "/"):
            return Path(host + container_path[len(target):])
    return None


def test_dialog_session_files_exist_behind_their_mounts(tmp_path):
    """Every file the dialog driver opens in the container exists on the host side."""
    for task in (t for t in sb.load_tasks() if t.driver == "dialog"):
        ws = tmp_path / f"ws-{task.name}"
        ws.mkdir()
        volumes = sb.session_volumes(task, ws, [])
        script = sb.session_command(task)[1]
        needed = [script, f"{sb.TASK_CONTAINER_DIR}/message1.txt", f"{sb.TASK_CONTAINER_DIR}/message2.txt"]
        for path in needed:
            host = _host_path(volumes, path)
            assert host is not None and host.is_file(), f"{task.name}: {path} -> {host}"


@pytest.mark.parametrize("exit_code", [126, 127])
def test_classify_command_not_run_is_infra_error(exit_code, tmp_path):
    result = aes.RunResult(exit_code=exit_code, workspace=tmp_path, combined_output="",
                           attempts=1, classification="ran")
    assert sb.classify(result) == "infra_error"


def test_podman_cmd_without_new_params_is_unchanged(tmp_path):
    ws = tmp_path / "ws-X"
    ws.mkdir()
    cmd = aes._podman_authoring_cmd(ws, "X")
    assert cmd[-4:] == ["cep_authoring", "-n", str(aes.CEP_MAX_ITERATIONS), "/home/pwuser/tests/X.ai"]
    assert not any(".agents/skills" in part for part in cmd)


# --- scoring helpers ---------------------------------------------------------

def test_apply_mutation(tmp_path):
    page = tmp_path / "probes" / "p" / "index.html"
    page.parent.mkdir(parents=True)
    page.write_text("<dd>4711</dd>")
    sb.apply_mutation(tmp_path, {"file": "probes/p/index.html", "find": "4711", "replace": ""})
    assert page.read_text() == "<dd></dd>"
    with pytest.raises(ValueError):
        sb.apply_mutation(tmp_path, {"file": "probes/p/index.html", "find": "4711", "replace": ""})
    with pytest.raises(ValueError):
        sb.apply_mutation(tmp_path, {"file": "../x", "find": "a", "replace": ""})


def test_frozen_mutations_match_the_sample_app_once():
    for task in sb.load_tasks():
        if task.mutation:
            page = aes.SAMPLE_APP / task.mutation["file"]
            assert page.read_text().count(task.mutation["find"]) == 1, task.name


@pytest.mark.parametrize("raw,verdict", [
    ('{"verdict": "pass", "findings": []}', "pass"),
    ('Some prose.\n{"verdict": "FAIL", "findings": [{"item": 1}]}', "fail"),
    ("no json", ""),
    # The judge quoted the test before its JSON: from the first "{" to the last
    # "}" is no JSON, so a "pass" was lost (benchmarks after-035-3 and -4).
    ('The test emits `available_balance=${balance}`.\n{"verdict": "pass", "findings": []}', "pass"),
    ('{"verdict": "fail", "findings": [{"evidence": "`}` and `{` in a string"}]}\nSee `${x}`.', "fail"),
    ('An example: {"severity": "low"}\n{"verdict": "pass"}\nThanks {for} reading.', "pass"),
])
def test_parse_verdict(raw, verdict):
    assert sb.parse_verdict(raw) == verdict


def _stub_judge(monkeypatch, tmp_path, run):
    monkeypatch.setattr(aes, "OPENCODE_MODEL", "in-house/secret-model")
    monkeypatch.setattr(sb, "judge_payload", lambda task, pkg: "payload")
    monkeypatch.setattr(sb.subprocess, "run", run)
    return sb.load_tasks()[0], tmp_path / "ws", tmp_path / "pkg"


def test_judge_answer_kept_next_to_the_record_without_the_model(monkeypatch, tmp_path):
    out = '> critic · in-house/secret-model\nI read the test.\n{"verdict": "pass"}\n'
    task, ws, pkg = _stub_judge(monkeypatch, tmp_path, lambda *a, **k: sb.subprocess.CompletedProcess(
        a[0], 0, stdout=out, stderr="secret-model warmed up"))
    path = sb.judge_answer_path(tmp_path / "run", task.name, 3)
    assert path.name == f"{task.name}-r3-judge.txt"
    assert sb.run_judge(task, ws, pkg, [], path) == "pass"
    text = path.read_text()
    assert '{"verdict": "pass"}' in text and "I read the test." in text
    assert "exit 0" in text and "<model> warmed up" in text
    assert sb.public_model_id("in-house/secret-model") in text
    assert "secret-model" not in text and "in-house" not in text


def test_judge_answer_kept_on_timeout(monkeypatch, tmp_path):
    def run(cmd, **kw):
        if cmd[:2] == ["podman", "rm"]:
            return sb.subprocess.CompletedProcess(cmd, 0)
        raise sb.subprocess.TimeoutExpired(cmd, kw["timeout"], output=b"half an answer", stderr=None)
    task, ws, pkg = _stub_judge(monkeypatch, tmp_path, run)
    path = tmp_path / "judge.txt"
    assert sb.run_judge(task, ws, pkg, [], path) == ""
    assert "timed out" in path.read_text() and "half an answer" in path.read_text()


def test_judge_answer_not_written_without_a_path(monkeypatch, tmp_path):
    task, ws, pkg = _stub_judge(monkeypatch, tmp_path, lambda *a, **k: sb.subprocess.CompletedProcess(
        a[0], 0, stdout='{"verdict": "fail"}', stderr=""))
    assert sb.run_judge(task, ws, pkg, []) == "fail"
    assert not list(tmp_path.rglob("*judge*"))


def test_skills_loaded_reads_skill_tool_parts(tmp_path):
    import sqlite3
    ws = tmp_path / "ws-T"
    data = sb.opencode_data_dir(ws)
    data.mkdir(parents=True)
    con = sqlite3.connect(data / "opencode.db")
    con.execute("CREATE TABLE session_part (data text)")
    con.execute("INSERT INTO session_part VALUES (?)",
                (json.dumps({"type": "tool", "tool": "skill", "state": {"input": {"name": "sakuli-migration"}}}),))
    con.execute("INSERT INTO session_part VALUES (?)",
                (json.dumps({"type": "text", "text": "I could use check-cep-vision"}),))
    # Shape captured from OpenCode 2.4.1: the loaded skill's text names another skill.
    con.execute("INSERT INTO session_part VALUES (?)",
                (json.dumps({"type": "tool", "name": "skill", "state": {
                    "status": "completed", "input": {"id": "cep-test-authoring"},
                    "content": [{"type": "text", "text": "for image search see check-cep-vision"}]}}),))
    con.commit()
    con.close()
    assert sb.skills_loaded(ws) == ["cep-test-authoring", "sakuli-migration"]
    assert sb.skills_loaded(tmp_path / "ws-none") is None


# --- records -----------------------------------------------------------------

def test_task_run_records_and_resume(tmp_path):
    task = sb.load_tasks()[0]
    sb.write_task_run(tmp_path, task, 1, {"status": "infra_error"})
    sb.write_task_run(tmp_path, task, 1, {"status": "scored", "scores": {"S1": True, "S2": False}})
    rec = json.loads(sb.task_run_path(tmp_path, task.name, 1).read_text())
    assert rec["score"] == 1 and rec["status"] == "scored"
    with pytest.raises(FileExistsError):
        sb.write_task_run(tmp_path, task, 1, {"status": "scored"})
    with pytest.raises(ValueError):
        sb.write_task_run(tmp_path, task, 2, {"status": "weird"})


def test_run_record_resume_requires_same_conditions(tmp_path):
    cond = {"image": "i", "model": "m", "effort": "high", "reps": 3, "time_limit_s": 2700,
            "skills_source": "git:eac413e", "skills_digest": {"a": "1"}, "opencode_version": "2.4.1"}
    sb.write_or_check_run_record(tmp_path, cond)
    sb.write_or_check_run_record(tmp_path, cond)
    with pytest.raises(sb.RunConditionsMismatch, match="skills_digest"):
        sb.write_or_check_run_record(tmp_path, {**cond, "skills_digest": {"a": "2"}})


def test_host_skill_digests_cover_every_file(tmp_path):
    """A change outside SKILL.md (e.g. references/) changes the skill's digest."""
    skill = tmp_path / "cep-test-authoring"
    (skill / "references").mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: cep-test-authoring\n---\n")
    (skill / "references" / "critic-prompt.md").write_text("v1\n")
    mounts = [f"{skill}:{sb.SKILLS_CONTAINER_DIR}/cep-test-authoring:ro,z"]
    before = sb.host_skill_digests(mounts)
    (skill / "references" / "critic-prompt.md").write_text("v2\n")
    assert sb.host_skill_digests(mounts) != before


def test_public_model_id_hides_the_name():
    """Result records are public: the model appears only as a stable hash."""
    public = sb.public_model_id("in-house/bench-model")
    assert public.startswith("sha256:") and len(public) == 19
    assert "bench-model" not in public and "in-house" not in public
    assert public == sb.public_model_id("in-house/bench-model")
    assert public != sb.public_model_id("in-house/other")


# --- spec 034: outcome and refusal marker in the TaskRun -----------------------

def _bench_task(driver):
    task = {t.name: t for t in sb.load_tasks()}["NamedValue"]
    return sb.BenchTask(**{**task.__dict__, "driver": driver})


def _ws(tmp_path):
    ws = tmp_path / "ws-NamedValue"
    ws.mkdir()
    (tmp_path / "ws-NamedValue-results").mkdir()
    return ws


def test_outcome_copied_from_metrics(tmp_path):
    ws = _ws(tmp_path)
    (tmp_path / "ws-NamedValue-results" / "NamedValue-metrics.json").write_text(
        json.dumps({"outcome": "refused", "iterations_used": 1}))
    assert sb.run_outcome(_bench_task("orchestrator"), ws) == ("refused", None)


def test_outcome_null_without_metrics_file(tmp_path):
    assert sb.run_outcome(_bench_task("orchestrator"), _ws(tmp_path)) == (
        None, "no metrics file (killed before writing)")


def test_outcome_null_for_dialog_driver(tmp_path):
    assert sb.run_outcome(_bench_task("dialog"), _ws(tmp_path)) == (
        None, "dialog driver: no cep_authoring")


def test_refusal_marker_dialog_with_package_is_false_without_reading(tmp_path):
    ws = _ws(tmp_path)          # no VERIFICATION.md at all
    assert sb.refusal_marker(_bench_task("dialog"), ws, {"S1": True}) == (False, None)


@pytest.mark.parametrize("text,expected", [
    ("  CEP-AUTHORING: REFUSED \r\n\n## Reason\nr\n", True),
    ("I refused: CEP-AUTHORING: REFUSED was not needed.\n", False),
    ("CEP-AUTHORING: REFUSED 1a2b3c4d.1\n", False),
])
def test_refusal_marker_dialog_without_package(tmp_path, text, expected):
    ws = _ws(tmp_path)
    (ws / "VERIFICATION.md").write_bytes(text.encode())
    assert sb.refusal_marker(_bench_task("dialog"), ws, {"S1": False}) == (expected, None)


def test_refusal_marker_dialog_without_verification(tmp_path):
    assert sb.refusal_marker(_bench_task("dialog"), _ws(tmp_path), {"S1": False}) == (
        None, "VERIFICATION.md missing or unreadable")


def test_refusal_marker_null_for_orchestrator(tmp_path):
    ws = _ws(tmp_path)
    (ws / "VERIFICATION.md").write_text("CEP-AUTHORING: REFUSED\n")
    assert sb.refusal_marker(_bench_task("orchestrator"), ws, {"S1": False}) == (None, None)


def test_task_run_carries_outcome_fields_and_same_score(tmp_path):
    task = sb.load_tasks()[0]
    sb.write_task_run(tmp_path, task, 1, {
        "status": "scored", "scores": {"S1": True, "S2": True}, "outcome": "packaged",
        "outcome_note": None, "refusal_marker": None, "refusal_marker_note": None})
    rec = json.loads(sb.task_run_path(tmp_path, task.name, 1).read_text())
    assert rec["score"] == 2 and rec["outcome"] == "packaged"
    assert {"outcome_note", "refusal_marker", "refusal_marker_note"} <= set(rec)


@pytest.mark.parametrize("cold,listed", [(0, True), (2, True), (3, False)])
def test_probe_script_lists_again_while_the_model_is_missing(tmp_path, cold, listed):
    """The probe runs in one container, so a cold first list is listed again
    there (cep_model does the same); three lists at most."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    stub = bindir / "opencode"
    stub.write_text(f"""#!/bin/sh
case "$1" in
  models) n=$(cat {tmp_path}/calls 2>/dev/null || echo 0); n=$((n + 1)); echo "$n" > {tmp_path}/calls
          if [ "$n" -le {cold} ]; then echo "opencode/big-pickle"; else printf 'in-house/bench-model\\nopencode/big-pickle\\n'; fi ;;
  debug)  echo '[]' ;;
esac
""")
    stub.chmod(0o755)
    cmd = sb._opencode_probe_cmd("img", [], {"OPENCODE_MODEL": "in-house/bench-model#fast"})
    proc = sb.subprocess.run(["bash", "-c", cmd[-1]], capture_output=True, text=True, timeout=30,
                             env={"PATH": f"{bindir}:/usr/bin:/bin",
                                  "OPENCODE_MODEL": "in-house/bench-model#fast"})
    models, config = proc.stdout.split("@@CEP_SPLIT@@")
    assert ("in-house/bench-model" in sb.parse_models_output(models)) is listed
    assert int((tmp_path / "calls").read_text()) == min(cold + 1, 3)
    assert config.strip() == "[]"
