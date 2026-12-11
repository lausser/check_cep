"""Spec 031 US2: one filter hides internal lines; timed-out runs show the runner's output.

contracts/plugin-output.md.
"""
import json
import time

import pytest

from conftest import _cep_mod as cep
from test_exit_status import main_env  # noqa: F401  (fixture)

INTERNAL = [
    "[CEPDBG] best=0.91",
    "PWTIMEOUT_EXCEEDED",
    "PLAYWRIGHTCHECKDURATIONFORPLUGIN=12",
    "NagiosPerfData: 'x'=1s",
    "CEPUNKNOWN [[[boom]]]",
    "LOKIERROR [[[loki down]]]",
    "S3UPLOADHASFAILED [[[x]]]",
    "CEPPHASE [[[test]]]",
]


@pytest.mark.parametrize("line", INTERNAL)
def test_internal_line_is_hidden(line):
    assert cep.filter_internal_output(f"before\n{line}\nafter\n") == "before\nafter\n"


@pytest.mark.parametrize("line", INTERNAL)
def test_internal_line_with_leading_whitespace_is_hidden(line):
    assert cep.filter_internal_output(f"a\n   \t{line}\nb") == "a\nb"


@pytest.mark.parametrize("line", INTERNAL)
def test_marker_text_in_the_middle_of_a_line_stays(line):
    text = f"the test printed {line} on purpose\n"
    assert cep.filter_internal_output(text) == text


@pytest.mark.parametrize("line", INTERNAL)
def test_debug_keeps_everything(line):
    text = f"x\n{line}\n"
    assert cep.filter_internal_output(text, debug=True) == text


def test_stderr_of_a_report_is_filtered_too():
    report = {"suites": [{"title": "a", "specs": [{"title": "t", "tests": [{
        "projectName": "p", "results": [{
            "stdout": [{"text": "[CEPDBG] hidden\nvisible\n"}],
            "stderr": [{"text": "[CEPDBG] hidden too\n"}, {"text": "real warning\n"}],
            "errors": []}]}]}]}]}
    out, has_stderr = cep.extract_output_from_steps(report)
    assert "hidden" not in out
    assert "visible" in out and "real warning" in out
    assert has_stderr
    out, _ = cep.extract_output_from_steps(report, debug=True)
    assert "[CEPDBG] hidden" in out


def test_stderr_with_only_internal_lines_prints_no_section():
    report = {"suites": [{"title": "a", "specs": [{"title": "t", "tests": [{
        "projectName": "p", "results": [{
            "stdout": [], "stderr": [{"text": "[CEPDBG] only debug\n"}], "errors": []}]}]}]}]}
    out, _ = cep.extract_output_from_steps(report)
    assert "__Stderr" not in out


# ---------------------------------------------------------------------------
# Which output a run shows (contracts/plugin-output.md "Long output")
# ---------------------------------------------------------------------------

STEPS = {"suites": [{"title": "a.test.ts", "specs": [{"title": "t", "tests": [{
    "projectName": "p", "results": [{
        "stdout": [{"text": "from the report\n"}], "stderr": [],
        "errors": [{"message": "report error"}]}]}]}]}]}

RUNNER_OUTPUT = (b"CEPPHASE [[[test]]]\n[CEPDBG] vision\n"
                 b"  1) a.test.ts:3:5 > click a missing element\n"
                 b"     Error: Test was interrupted.\n"
                 b"PWTIMEOUT_EXCEEDED\nCEPPHASE [[[result 2]]]\n")


def _steps(tmp_path):
    res = tmp_path / "res"
    res.mkdir()
    path = res / "steps.json"
    path.write_text(json.dumps(STEPS))
    future = time.time() + 5
    import os
    os.utime(path, (future, future))


def test_timed_out_run_shows_runner_output_even_with_steps(main_env, tmp_path, capsys):  # noqa: F811
    _steps(tmp_path)
    rc = main_env((RUNNER_OUTPUT, b"", 2))
    out = capsys.readouterr().out
    assert rc == 2 and out.startswith("CRITICAL - test svc timed out")
    assert "click a missing element" in out and "Test was interrupted" in out
    assert "from the report" not in out
    for marker in ("[CEPDBG]", "PWTIMEOUT_EXCEEDED", "CEPPHASE"):
        assert marker not in out


def test_timed_out_run_keeps_markers_with_debug(main_env, tmp_path, capsys):  # noqa: F811
    _steps(tmp_path)
    main_env((RUNNER_OUTPUT, b"", 2), extra=("--debug",))
    out = capsys.readouterr().out
    assert "[CEPDBG] vision" in out and "CEPPHASE [[[test]]]" in out


def test_forced_stop_shows_runner_output(main_env, tmp_path, capsys):  # noqa: F811
    _steps(tmp_path)
    rc = main_env((b"CEPPHASE [[[test]]]\n  1) a.test.ts:3:5 > stuck\n", b"", 255))
    out = capsys.readouterr().out
    assert rc == 2 and out.startswith("CRITICAL - test svc timed out")
    assert "a.test.ts:3:5" in out and "stuck" in out and "from the report" not in out


def test_forced_stop_before_the_test_is_unknown(main_env, capsys):  # noqa: F811
    rc = main_env((b"", b"", 255))
    out = capsys.readouterr().out
    assert rc == 3 and out.startswith("UNKNOWN - test svc: timed out before the test started")


def test_forced_stop_after_result_keeps_status_and_says_what_did_not_finish(main_env, capsys):  # noqa: F811
    rc = main_env((b"CEPPHASE [[[test]]]\nCEPPHASE [[[result 0]]]\n", b"", 255))
    out = capsys.readouterr().out
    assert rc == 0 and out.startswith("OK - ")
    assert "RESULT UPLOAD OR LOG SHIPPING DID NOT FINISH WITHIN --timeout" in out


def test_other_run_with_steps_renders_the_report(main_env, tmp_path, capsys):  # noqa: F811
    _steps(tmp_path)
    main_env((b"[CEPDBG] x\n", b"", 2))
    out = capsys.readouterr().out
    assert "from the report" in out and "[CEPDBG]" not in out


def test_run_without_steps_shows_filtered_console_output(main_env, capsys):  # noqa: F811
    main_env((b"[CEPDBG] x\nCEPUNKNOWN [[[boom]]]\nplain line\n", b"", 3))
    out = capsys.readouterr().out
    assert "plain line" in out and "[CEPDBG]" not in out and "CEPUNKNOWN [[[" not in out
    assert out.startswith("UNKNOWN - test svc: boom")


@pytest.mark.parametrize("stdout,stderr,rc", [
    (b"[CEPDBG] vision\nCEPPHASE [[[test]]]\nsomething\n", b"[CEPDBG] more\n", 137),
    (b"[CEPDBG] vision\nsomething\n", b"", 2),
])
def test_oom_and_signal_kills_show_no_internal_lines(main_env, capsys, stdout, stderr, rc):  # noqa: F811
    main_env((stdout, stderr, rc))
    out = capsys.readouterr().out
    assert "[CEPDBG]" not in out and "CEPPHASE" not in out
