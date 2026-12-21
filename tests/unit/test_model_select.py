"""cep_model (image helper) against an `opencode` stub on PATH.

Covers every row of the `cep_model check` table in the cep-model contract and
the `cep_model env` output. No image needed: the script runs on the host with
a stub that prints captured OpenCode 2.4.1 output.
"""

import json
import os
import subprocess
from pathlib import Path

import pytest

CEP_MODEL = Path(__file__).resolve().parents[2] / "src" / "container" / "image" / "cep_model"

# Red until T051 adds the script; skipped meanwhile so the unit suite stays green.
pytestmark = pytest.mark.skipif(not CEP_MODEL.exists(), reason="cep_model not yet implemented (T051)")

# Captured from OpenCode 2.4.1 (`opencode models --standalone`).
MODELS_OUTPUT = "in-house/bench-model\nin-house/plain\nopencode/beam-free\nopencode/big-pickle\n"

STUB = """#!/bin/sh
case "$1" in
  models) if [ -n "$STUB_FAIL" ]; then echo "Error: $STUB_FAIL" >&2; echo "more detail" >&2; exit 1; fi
          cat "$STUB_DIR/models.txt" ;;
  debug)  cat "$STUB_DIR/debug.json" ;;
  *)      exit 99 ;;
esac
"""


def _debug_config(*model_entries):
    """`opencode debug config --standalone` shape: list of sources, 2.x config under info."""
    sources = [{"type": "document", "path": "/home/pwuser/.config/opencode/opencode.json",
                "info": {"model": {"providerID": "opencode", "model": "big-pickle"}}},
               {"type": "directory", "path": "/home/pwuser/.config/opencode"}]
    for models in model_entries:
        sources.append({"type": "document", "path": "/home/pwuser/.config/opencode/providers.json",
                        "info": {"providers": {"in-house": {
                            "name": "House", "package": "aisdk:@ai-sdk/openai-compatible",
                            "settings": {"apiKey": "sk-SECRETSECRET", "baseURL": "http://127.0.0.1:9/v1"},
                            "models": models}}}})
    return json.dumps(sources)


MODEL_HIGH = {"bench-model": {"name": "bench-model", "settings": {"reasoningEffort": "high"}}}


@pytest.fixture
def run(tmp_path):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    stub = bindir / "opencode"
    stub.write_text(STUB)
    stub.chmod(0o755)
    (tmp_path / "models.txt").write_text(MODELS_OUTPUT)
    (tmp_path / "debug.json").write_text(_debug_config(MODEL_HIGH))

    def _run(cmd, model=None, debug=None, fail=None, extra_env=None):
        if debug is not None:
            (tmp_path / "debug.json").write_text(debug)
        env = {"PATH": f"{bindir}:/usr/bin:/bin", "STUB_DIR": str(tmp_path)}
        if model is not None:
            env["OPENCODE_MODEL"] = model
        if fail:
            env["STUB_FAIL"] = fail
        env.update(extra_env or {})
        return subprocess.run(["bash", str(CEP_MODEL), cmd], capture_output=True, text=True,
                              env=env, timeout=30)
    return _run


def test_check_unset_is_silent(run):
    proc = run("check")
    assert (proc.returncode, proc.stdout, proc.stderr) == (0, "", "")


def test_check_resolves(run):
    proc = run("check", model="in-house/bench-model")
    assert proc.returncode == 0
    assert proc.stdout == "model=in-house/bench-model effort=high\n"
    assert proc.stderr == ""


def test_check_unknown_model(run):
    proc = run("check", model="in-house/nosuch")
    assert proc.returncode == 2
    assert proc.stdout == ""
    assert proc.stderr == ("cep_model: model 'in-house/nosuch' does not resolve; "
                           "available providers: in-house, opencode\n")


def test_check_partial_name_does_not_resolve(run):
    proc = run("check", model="in-house/lass")
    assert proc.returncode == 2


def test_check_undefined_variant(run):
    proc = run("check", model="in-house/bench-model#nope")
    assert proc.returncode == 2
    assert proc.stderr == "cep_model: model 'in-house/bench-model#nope' has no variant 'nope'\n"


def test_check_opencode_fails(run):
    proc = run("check", model="in-house/bench-model", fail="boom")
    assert proc.returncode == 2
    assert proc.stdout == ""
    assert proc.stderr == "cep_model: cannot list models: Error: boom\n"


def test_effort_from_last_defining_source(run):
    cfg = _debug_config({"bench-model": {"name": "bench-model", "settings": {"reasoningEffort": "low"}}}, MODEL_HIGH)
    assert run("check", model="in-house/bench-model", debug=cfg).stdout == "model=in-house/bench-model effort=high\n"


def test_variant_overrides_effort(run):
    cfg = _debug_config({"bench-model": {"name": "bench-model", "settings": {"reasoningEffort": "high"},
                                   "variants": [{"id": "fast", "settings": {"reasoningEffort": "low"}}]}})
    assert run("check", model="in-house/bench-model#fast", debug=cfg).stdout == "model=in-house/bench-model#fast effort=low\n"
    assert run("check", model="in-house/bench-model", debug=cfg).stdout == "model=in-house/bench-model effort=high\n"


def test_model_without_effort_is_unset(run):
    cfg = _debug_config({"bench-model": {"name": "bench-model"}})
    assert run("check", model="in-house/bench-model", debug=cfg).stdout == "model=in-house/bench-model effort=unset\n"


def test_builtin_model_without_overlay_entry(run):
    assert run("check", model="opencode/big-pickle").stdout == "model=opencode/big-pickle effort=unset\n"


def test_no_other_settings_in_output(run):
    for model in ("in-house/bench-model", "in-house/nosuch", "in-house/bench-model#nope"):
        for cmd in ("check", "env"):
            proc = run(cmd, model=model)
            out = proc.stdout + proc.stderr
            assert "SECRET" not in out and "127.0.0.1" not in out


def test_env_prints_export_line(run):
    proc = run("env", model="in-house/bench-model")
    assert proc.returncode == 0
    assert proc.stdout == "export OPENCODE_CONFIG_CONTENT='{\"model\":\"in-house/bench-model\"}'\n"


def test_env_export_is_evaluable(run):
    proc = run("env", model="in-house/bench-model#fast",
               debug=_debug_config({"bench-model": {"name": "bench-model", "variants": [{"id": "fast", "settings": {}}]}}))
    shell = subprocess.run(["bash", "-c", proc.stdout + 'printf %s "$OPENCODE_CONFIG_CONTENT"'],
                           capture_output=True, text=True, timeout=30)
    assert json.loads(shell.stdout) == {"model": "in-house/bench-model#fast"}


def test_env_unset_prints_nothing(run):
    proc = run("env")
    assert (proc.returncode, proc.stdout, proc.stderr) == (0, "", "")


def test_env_unknown_model_warns_and_exports_nothing(run):
    """Interactive shell: warn, keep OpenCode's own default, never fail the shell."""
    proc = run("env", model="in-house/nosuch")
    assert proc.returncode == 0
    assert proc.stdout == ""
    assert proc.stderr == ("cep_model: warning: model 'in-house/nosuch' does not resolve; "
                           "available providers: in-house, opencode\n")


def test_env_undefined_variant_warns(run):
    proc = run("env", model="in-house/bench-model#nope")
    assert (proc.returncode, proc.stdout) == (0, "")
    assert proc.stderr == "cep_model: warning: model 'in-house/bench-model#nope' has no variant 'nope'\n"


def test_env_opencode_failure_warns(run):
    proc = run("env", model="in-house/bench-model", fail="boom")
    assert (proc.returncode, proc.stdout) == (0, "")
    assert proc.stderr == "cep_model: warning: cannot list models: Error: boom\n"


def test_start_command_survives_unknown_model(run, tmp_path):
    """The shell's start command keeps going after the warning."""
    proc = run("env", model="in-house/nosuch")
    shell = subprocess.run(["bash", "-c", f'eval "{proc.stdout}"; echo "CONTENT=${{OPENCODE_CONFIG_CONTENT-unset}}"'],
                           capture_output=True, text=True, timeout=30)
    assert shell.returncode == 0
    assert shell.stdout == "CONTENT=unset\n"


def test_unknown_subcommand(run):
    assert run("bogus").returncode == 2


def test_script_is_executable():
    assert os.access(CEP_MODEL, os.X_OK)


@pytest.mark.parametrize("model", ["in-house/x';touch /tmp/pwned;'", "in-house/a b", 'in-house/a"b', "nosuchformat"])
def test_malformed_model_id_is_refused(run, model):
    """The env output is eval'd: an id with quotes or spaces never reaches it."""
    proc = run("env", model=model)
    assert (proc.returncode, proc.stdout) == (0, "")
    assert "is not of the form provider/model[#variant]" in proc.stderr
    assert run("check", model=model).returncode == 2


# A cold `opencode models` (2.5.1) once listed providers before the overlay had
# loaded: exit 0, empty stderr, the model missing (2026-12-21, reproduced with
# parallel starts and with --cpus 0.5). cep_model lists again, three lists at most.
COLD_STUB = """#!/bin/sh
case "$1" in
  models) n=$(cat "$STUB_DIR/calls" 2>/dev/null || echo 0); n=$((n + 1)); echo "$n" > "$STUB_DIR/calls"
          if [ "$n" -le "$STUB_COLD" ]; then echo "opencode/big-pickle"; else cat "$STUB_DIR/models.txt"; fi ;;
  debug)  cat "$STUB_DIR/debug.json" ;;
  *)      exit 99 ;;
esac
"""


@pytest.mark.parametrize("cold,code,calls", [(0, 0, 1), (1, 0, 2), (2, 0, 3), (3, 2, 3)])
def test_check_lists_again_while_the_model_is_missing(run, tmp_path, cold, code, calls):
    (tmp_path / "bin" / "opencode").write_text(COLD_STUB)
    proc = run("check", model="in-house/bench-model", extra_env={"STUB_COLD": str(cold)})
    assert proc.returncode == code, proc.stderr
    assert int((tmp_path / "calls").read_text()) == calls
    if code:
        assert proc.stderr == ("cep_model: model 'in-house/bench-model' does not resolve; "
                               "available providers: opencode\n")
    else:
        assert proc.stdout == "model=in-house/bench-model effort=high\n"
