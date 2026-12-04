"""Perfdata thresholds evaluated after the container run (spec 029).

Covers the Nagios range syntax, --warningx/--criticalx parsing, evaluation
against final perfdata labels, the merge with the classified run status
(constitution principle III) and the `;warn;crit` perfdata fields.
"""
import pytest

from conftest import _cep_mod as cep, make_config

R = cep.parse_nagios_range


def rule(spec, option="--criticalx"):
    return cep.parse_threshold_arg(spec, option)


def pd(label, value, unit=""):
    return {"label": label, "value": value, "unit": unit}


# ---------------------------------------------------------------------------
# Nagios range syntax
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("text,value,alerts", [
    ("10", 5, False), ("10", 10, False), ("10", 11, True), ("10", -1, True),
    ("10:", 10, False), ("10:", 9.9, True), ("10:", 1e9, False),
    ("~:10", -1e9, False), ("~:10", 10.1, True),
    ("10:20", 15, False), ("10:20", 9, True), ("10:20", 21, True),
    ("@10:20", 15, True), ("@10:20", 10, True), ("@10:20", 21, False),
    ("0.5", 0.6, True), ("-5:5", -6, True), ("~:", 123, False),
])
def test_range_alerts(text, value, alerts):
    assert R(text).alerts(value) is alerts


@pytest.mark.parametrize("text", ["", "abc", "20:10", "1:2:3", "@", "10s", "~"])
def test_range_invalid(text):
    with pytest.raises(ValueError):
        R(text)


# ---------------------------------------------------------------------------
# --warningx / --criticalx LABEL=RANGE
# ---------------------------------------------------------------------------

def test_rule_parsed():
    r = rule("TestDuration=20000", "--warningx")
    assert r.pattern == "TestDuration"
    assert r.range.text == "20000"


def test_rule_quoted_label_and_glob():
    r = rule("'omd-labs-*'=200:")
    assert r.pattern == "omd-labs-*"
    assert r.range.alerts(199)


@pytest.mark.parametrize("raw", ["TestDuration", "=10", "x=abc", "x="])
def test_rule_invalid(raw):
    with pytest.raises(ValueError, match="--criticalx"):
        rule(raw)


def test_runconfig_defaults_without_thresholds():
    config = make_config()
    assert config.warningx == () and config.criticalx == ()


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------

PERF = [pd("TestDuration", 1500, "ms"), pd("OpenPage", 800, "ms"),
        pd("omd-labs-systemd-vm-rocky", 226, "c"), pd("duration", "2.31", "s")]


def test_no_breach_is_ok_and_adds_ranges():
    res = cep.apply_thresholds(PERF, (rule("TestDuration=2000"),), (rule("TestDuration=5000"),))
    assert res.status == "OK" and res.breaches == [] and res.unmatched == []
    td = res.perfdata[0]
    assert td["warn"] == "2000" and td["crit"] == "5000"
    assert "warn" not in res.perfdata[1]


def test_warning_breach():
    res = cep.apply_thresholds(PERF, (rule("OpenPage=500"),), ())
    assert res.status == "WARNING"
    assert res.breaches == ["WARNING - OpenPage=800ms (warning range 500)"]


def test_critical_beats_warning_on_same_label():
    res = cep.apply_thresholds(PERF, (rule("OpenPage=500"),), (rule("OpenPage=700"),))
    assert res.status == "CRITICAL"
    assert len(res.breaches) == 1 and res.breaches[0].startswith("CRITICAL - OpenPage")


def test_string_value_compared_numerically():
    res = cep.apply_thresholds(PERF, (), (rule("duration=2"),))
    assert res.status == "CRITICAL"


def test_glob_and_last_rule_wins():
    crit = (rule("omd-labs-*=300:"), rule("omd-labs-systemd-vm-rocky=200:"))
    res = cep.apply_thresholds(PERF, (), crit)
    assert res.status == "OK"
    assert res.perfdata[2]["crit"] == "200:"


def test_unmatched_rule_is_unknown():
    res = cep.apply_thresholds(PERF, (rule("Typo=1"),), ())
    assert res.status == "UNKNOWN" and res.unmatched == ["--warningx Typo"]


def test_critical_outranks_unknown():
    res = cep.apply_thresholds(PERF, (rule("Typo=1"),), (rule("OpenPage=1"),))
    assert res.status == "CRITICAL"


def test_input_not_mutated():
    perf = [pd("OpenPage", 800, "ms")]
    cep.apply_thresholds(perf, (rule("OpenPage=1"),), ())
    assert "warn" not in perf[0]


# ---------------------------------------------------------------------------
# Merge with the classified run (principle III)
# ---------------------------------------------------------------------------

def _res(status, breaches=(), unmatched=()):
    return cep.ThresholdResult(status, [], list(breaches), list(unmatched))


@pytest.mark.parametrize("base,thr,expected", [
    ("OK", "OK", "OK"),
    ("OK", "WARNING", "WARNING"),
    ("OK", "CRITICAL", "CRITICAL"),
    ("WARNING", "OK", "WARNING"),
    ("WARNING", "CRITICAL", "CRITICAL"),
    ("OK", "UNKNOWN", "UNKNOWN"),
    # a failed or broken run keeps its own status
    ("CRITICAL", "WARNING", "CRITICAL"),
    ("CRITICAL", "UNKNOWN", "CRITICAL"),
    ("UNKNOWN", "CRITICAL", "UNKNOWN"),
])
def test_combine_status(base, thr, expected):
    breaches = ["X - OpenPage=800ms (critical range 700)"] if thr in ("WARNING", "CRITICAL") else []
    unmatched = ["--warningx Typo"] if thr == "UNKNOWN" else []
    status, _ = cep.combine_threshold_status(base, "test s succeeded", _res(thr, breaches, unmatched))
    assert status == expected


def test_combine_summary():
    res = _res("CRITICAL", ["CRITICAL - OpenPage=800ms (critical range 700)"], ["--warningx Typo"])
    status, summary = cep.combine_threshold_status("OK", "test s succeeded", res)
    assert status == "CRITICAL"
    assert summary == ("test s succeeded, thresholds: OpenPage=800ms (critical range 700); "
                       "no perfdata label for --warningx Typo")


def test_combine_keeps_summary_when_ok():
    assert cep.combine_threshold_status("OK", "test s succeeded", _res("OK")) == ("OK", "test s succeeded")


# ---------------------------------------------------------------------------
# Perfdata format
# ---------------------------------------------------------------------------

def test_format_unchanged_without_thresholds():
    assert cep.format_perfdata([pd("a", 1, "ms"), pd("b", 2)]) == "'a'=1ms 'b'=2"


def test_format_with_warn_crit():
    res = cep.apply_thresholds([pd("a", 1, "ms"), pd("b", 2)], (rule("a=10"),), (rule("b=20:"),))
    assert cep.format_perfdata(res.perfdata) == "'a'=1ms;10; 'b'=2;;20:"


def test_cli_options_parsed():
    parser = cep.build_argument_parser()
    args = parser.parse_args(["--host-name", "h", "--service-description", "s",
                              "--image", "i", "--probe-location", "l",
                              "--warningx", "a=1", "--warningx", "b=2", "--criticalx", "c=3"])
    assert args.warningx == ["a=1", "b=2"] and args.criticalx == ["c=3"]


# ---------------------------------------------------------------------------
# End to end through main() with a mocked container
# ---------------------------------------------------------------------------

import glob
import json
import sys


class _FakeEnv:
    def __init__(self):
        self.ok = True
        self.container_bin = "podman"
        self.has_cgroups2 = False
        self.failure = None


# A passed run whose test printed NagiosPerfData lines (like a download counter check)
STEPS = {"suites": [{"title": "downloads.test.ts", "specs": [{"title": "downloads", "tests": [
    {"projectName": "chromium", "annotations": [], "results": [{
        "duration": 1200, "status": "passed", "steps": [],
        "stdout": [{"text": "NagiosPerfData: 'omd-labs-systemd-vm-rocky'=226c\n"},
                   {"text": "NagiosPerfData: 'omd-labs-systemd-vm-debian'=199c\n"}]}]}]}]}]}


@pytest.fixture
def run_main(tmp_path, monkeypatch, capsys):
    test_dir = tmp_path / "tests"
    test_dir.mkdir()
    (test_dir / "a.test.ts").write_text("// t")
    monkeypatch.setenv("OMD_ROOT", str(tmp_path))
    monkeypatch.setattr(cep, "ContainerEnv", _FakeEnv)
    monkeypatch.setattr(cep, "container_cleanup", lambda *a: None)

    def run(rc, *extra):
        def fake_execute(*a, **k):
            run_dir = sorted(glob.glob(str(tmp_path / "res" / "h" / "svc" / "*")))[-1]
            with open(f"{run_dir}/steps.json", "w") as f:
                json.dump(STEPS, f)
            return (b"", b"", rc)

        monkeypatch.setattr(cep, "execute_container", fake_execute)
        monkeypatch.setattr(sys, "argv", [
            "check_cep", "--host-name", "h", "--service-description", "svc",
            "--image", "localhost/x:1", "--probe-location", "l",
            "--test-dir", str(test_dir),
            "--result-dir", str(tmp_path / "res" / "%h" / "%s" / "%t"), *extra])
        code = cep.main()
        return code, capsys.readouterr().out
    return run


def test_main_without_thresholds_unchanged(run_main):
    code, out = run_main(0)
    assert code == 0
    assert out.startswith("OK - test svc succeeded | ")
    assert "'omd-labs-systemd-vm-rocky'=226c " in out


def test_main_warning_breach_with_globs(run_main):
    code, out = run_main(0, "--warningx", "omd-labs-*=200:", "--criticalx", "omd-labs-*=100:")
    first = out.splitlines()[0]
    assert code == 1
    assert first.startswith("WARNING - test svc succeeded, thresholds: "
                            "omd-labs-systemd-vm-debian=199c (warning range 200:) | ")
    assert "'omd-labs-systemd-vm-rocky'=226c;200:;100:" in first
    assert "WARNING - omd-labs-systemd-vm-debian=199c (warning range 200:)" in out.splitlines()[1:]


def test_main_failed_run_keeps_critical(run_main):
    code, out = run_main(2, "--criticalx", "Typo=1")
    assert code == 2 and out.startswith("CRITICAL - test svc failed")


def test_main_unmatched_rule_unknown(run_main):
    code, out = run_main(0, "--criticalx", "Typo=1")
    assert code == 3
    assert "no perfdata label for --criticalx Typo" in out.splitlines()[0]


def test_main_malformed_rule_unknown_before_start(run_main, monkeypatch):
    monkeypatch.setattr(cep, "execute_container", lambda *a, **k: pytest.fail("started"))
    monkeypatch.setattr(sys, "argv", ["check_cep", "--host-name", "h", "--service-description", "svc",
                                      "--image", "i", "--probe-location", "l", "--warningx", "x=abc"])
    assert cep.main() == 3
