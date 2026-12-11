"""Perfdata thresholds --warningx / --criticalx (spec 029).

Building blocks first (range grammar, rule parsing, perfdata fields, the
FR-015 number helper, the options), then evaluation and status merge, then
main()-level acceptance tests with a fake container run.
"""
from decimal import Decimal

import pytest

from conftest import _cep_mod as cep, make_config


# ---------------------------------------------------------------------------
# Range grammar (FR-002, SC-002, research R2)
# ---------------------------------------------------------------------------

BIG = 1e12

# (range text, value, alerts?)
RANGE_CASES = [
    # 10 → alert outside 0..10
    ("10", -1, True), ("10", 0, False), ("10", 5, False), ("10", 10, False),
    ("10", 11, True), ("10", BIG, True), ("10", -BIG, True),
    # 10: → alert below 10, unbounded above
    ("10:", 9, True), ("10:", 10, False), ("10:", 11, False), ("10:", BIG, False),
    # ~:10 → alert above 10, unbounded below
    ("~:10", 9, False), ("~:10", 10, False), ("~:10", 11, True), ("~:10", -BIG, False),
    # 10:20 → alert outside 10..20
    ("10:20", 9, True), ("10:20", 10, False), ("10:20", 15, False),
    ("10:20", 20, False), ("10:20", 21, True),
    # @10:20 → alert inside 10..20 (inclusive)
    ("@10:20", 9, False), ("@10:20", 10, True), ("@10:20", 15, True),
    ("@10:20", 20, True), ("@10:20", 21, False),
    # @ on the other forms
    ("@10", -1, False), ("@10", 0, True), ("@10", 10, True), ("@10", 11, False),
    ("@10:", 9, False), ("@10:", 10, True), ("@10:", BIG, True),
    ("@~:10", -BIG, True), ("@~:10", 10, True), ("@~:10", 11, False),
    # negative and decimal bounds
    ("-5:5", -6, True), ("-5:5", -5, False), ("-5:5", 5, False), ("-5:5", 6, True),
    ("~:-2.5", -BIG, False), ("~:-2.5", -2.5, False), ("~:-2.5", -2, True),
    ("0.5:1.5", 0.4, True), ("0.5:1.5", 0.5, False), ("0.5:1.5", 1.5, False),
    ("0.5:1.5", 1.6, True),
    ("+5", 5, False), ("+5", 6, True),
    ("10:10", 10, False), ("10:10", 9, True), ("10:10", 11, True),
]


@pytest.mark.parametrize("text,value,alerts", RANGE_CASES)
def test_range_alerts(text, value, alerts):
    assert cep.parse_nagios_range(text).alerts(value) is alerts


@pytest.mark.parametrize("text,start,end,inside", [
    ("10", 0.0, 10.0, False),
    ("10:", 10.0, None, False),
    ("~:10", None, 10.0, False),
    ("10:20", 10.0, 20.0, False),
    ("@10:20", 10.0, 20.0, True),
    ("@~:-2.5", None, -2.5, True),
])
def test_range_fields(text, start, end, inside):
    r = cep.parse_nagios_range(text)
    assert (r.text, r.start, r.end, r.inside) == (text, start, end, inside)


MALFORMED_RANGES = [
    ":10", ":", "~:", "~", "@", "", "1e3", ".5", "5.", "10k", " 10", "10 ",
    "10\n", "20:10", "-5", "@-5", "inf", "nan", "~:inf", "1_0", "@@10",
    "10:20:30", "~10", "9" * 400, "9" * 400 + ":", "٣",
]


@pytest.mark.parametrize("text", MALFORMED_RANGES)
def test_range_malformed(text):
    with pytest.raises(ValueError):
        cep.parse_nagios_range(text)


def test_range_large_integers_are_exact():
    """Floats merge 2**53 and 2**53+1; bounds and values must not (FR-002)."""
    with pytest.raises(ValueError, match=r"start > end"):
        cep.parse_nagios_range("9007199254740993:9007199254740992")
    rng = cep.parse_nagios_range("~:9007199254740992")
    assert rng.alerts(cep.perfdata_number("9007199254740993")) is True
    assert rng.alerts(cep.perfdata_number("9007199254740992")) is False
    assert cep.parse_nagios_range("0.1:0.3").alerts(cep.perfdata_number("0.3")) is False


def test_range_start_after_end_reason():
    with pytest.raises(ValueError, match=r"start > end"):
        cep.parse_nagios_range("20:10")


# ---------------------------------------------------------------------------
# Rule parsing LABEL=RANGE (FR-001, FR-008, research R3)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("raw,pattern,range_text", [
    ("test_duration=40000", "test_duration", "40000"),
    ("a=b=10", "a=b", "10"),
    ("'step*'=3000", "step*", "3000"),
    ('"Login*"=5000', "Login*", "5000"),
    ("'a\"=1", "'a\"", "1"),
    ("' x '=1", " x ", "1"),
    (" x =1", " x ", "1"),
    ("'=1", "'", "1"),
    ("''x''=1", "'x'", "1"),
    ("x=@10:20", "x", "@10:20"),
])
def test_rule_parsing(raw, pattern, range_text):
    rule = cep.parse_threshold_arg("--warningx", raw)
    assert rule.pattern == pattern
    assert rule.range.text == range_text


@pytest.mark.parametrize("option,raw,reason", [
    ("--criticalx", "''=10", "empty label"),
    ("--warningx", '""=10', "empty label"),
    ("--criticalx", "=10", "empty label"),
    ("--warningx", "foo", "expects LABEL=RANGE"),
    ("--criticalx", "test_duration=40k", "invalid threshold range '40k'"),
    ("--warningx", "x=", "invalid threshold range ''"),
    ("--warningx", "x=20:10", "invalid threshold range '20:10' (start > end)"),
    ("--criticalx", "step_(*=10", "invalid regular expression 'step_(*'"),
    ("--warningx", "'*'=10", "invalid regular expression '*'"),
])
def test_rule_errors(option, raw, reason):
    with pytest.raises(ValueError) as exc:
        cep.parse_threshold_arg(option, raw)
    msg = str(exc.value)
    assert msg.startswith(f"{option} {raw}: ")
    assert reason in msg


# ---------------------------------------------------------------------------
# Perfdata ;warn;crit fields (FR-006, research R9)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("extra,expected", [
    ({"warn": "20000", "crit": "40000"}, "'x'=1ms;20000;40000"),
    ({"crit": "5000"}, "'x'=1ms;;5000"),
    ({"warn": "3000"}, "'x'=1ms;3000;"),
    ({}, "'x'=1ms"),
])
def test_format_perfdata_fields(extra, expected):
    assert cep.format_perfdata([{"label": "x", "value": "1", "unit": "ms", **extra}]) == expected


# ---------------------------------------------------------------------------
# perfdata_number (FR-015, research R5)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("value", ["1..2", "abc", None, "nan", "inf", "-inf", "9" * 400, ""])
def test_perfdata_number_invalid(value):
    assert cep.perfdata_number(value) is None


@pytest.mark.parametrize("value,expected", [
    ("12345", Decimal("12345")), ("0.25", Decimal("0.25")), ("1.", Decimal("1")),
    ("1e-05", Decimal("0.00001")), (7, Decimal(7)), (2.5, Decimal("2.5")),
])
def test_perfdata_number_valid(value, expected):
    assert cep.perfdata_number(value) == expected


# ---------------------------------------------------------------------------
# Options and RunConfig fields
# ---------------------------------------------------------------------------

REQUIRED = ["--host-name", "h", "--service-description", "s",
            "--image", "i", "--probe-location", "l"]


def test_argparse_keeps_order_across_options():
    args = cep.build_argument_parser().parse_args(
        REQUIRED + ["--criticalx", "a=1", "--warningx", "b=2", "--criticalx", "c=3"])
    assert args.threshold_args == [("--criticalx", "a=1"), ("--warningx", "b=2"),
                                   ("--criticalx", "c=3")]


def test_argparse_default_none():
    assert cep.build_argument_parser().parse_args(REQUIRED).threshold_args is None


def test_runconfig_defaults_empty():
    config = make_config()
    assert config.warningx == ()
    assert config.criticalx == ()


# ---------------------------------------------------------------------------
# apply_thresholds (FR-003, FR-004, FR-011, FR-015, research R4, R7, R8)
# ---------------------------------------------------------------------------

def _rules(*raws, option="--warningx"):
    return tuple(cep.parse_threshold_arg(option, raw) for raw in raws)


def _pd(label, value, unit="ms"):
    return {"label": label, "value": value, "unit": unit}


def test_apply_critical_warning_ok_per_item():
    perfdata = [_pd("a", "50"), _pd("b", "15"), _pd("c", "5")]
    out = cep.apply_thresholds(perfdata, _rules(".*=10"),
                               _rules(".*=20", option="--criticalx"))
    assert out.status == "CRITICAL"
    assert out.breaches == ["CRITICAL - a=50ms (critical range 20)",
                            "WARNING - b=15ms (warning range 10)"]
    assert [(p.get("warn"), p.get("crit")) for p in out.perfdata] == [("10", "20")] * 3


def test_apply_worst_is_warning():
    out = cep.apply_thresholds([_pd("a", "15")], _rules("a=10"), ())
    assert out.status == "WARNING"
    assert out.breaches == ["WARNING - a=15ms (warning range 10)"]


def test_apply_no_breach_is_ok():
    out = cep.apply_thresholds([_pd("a", "5")], _rules("a=10"),
                               _rules("a=20", option="--criticalx"))
    assert out.status == "OK"
    assert out.breaches == []


def test_apply_both_breached_only_critical_line():
    out = cep.apply_thresholds([_pd("a", "50")], _rules("a=10"),
                               _rules("a=20", option="--criticalx"))
    assert out.breaches == ["CRITICAL - a=50ms (critical range 20)"]


def test_apply_label_crlf_printed_as_space():
    out = cep.apply_thresholds([_pd("a\r\nb", "50")], (),
                               _rules("a*=20", option="--criticalx"))
    assert out.breaches == ["CRITICAL - a b=50ms (critical range 20)"]
    out = cep.apply_thresholds([_pd("a\rb\nc", "50")], (),
                               _rules("a*=20", option="--criticalx"))
    assert out.breaches == ["CRITICAL - a b c=50ms (critical range 20)"]


def test_apply_non_finite_matched_becomes_zero():
    perfdata = [_pd("Foo", "1..2", "s"), _pd("Bar", "1..2", "s")]
    out = cep.apply_thresholds(perfdata, (), _rules("Foo=1:", option="--criticalx"))
    assert out.perfdata[0]["value"] == "0"
    assert out.breaches == ["CRITICAL - Foo=0s (critical range 1:)"]
    assert out.perfdata[1] == _pd("Bar", "1..2", "s")
    assert "crit" not in out.perfdata[1]


def test_apply_does_not_mutate_input():
    perfdata = [_pd("a", "1..2")]
    cep.apply_thresholds(perfdata, _rules("a=10"), ())
    assert perfdata == [_pd("a", "1..2")]


def test_apply_case_sensitive():
    out = cep.apply_thresholds([_pd("LoginPage", "1")], _rules("login.*=10"), ())
    assert "warn" not in out.perfdata[0]


@pytest.mark.parametrize("raws", [
    ("step_.*=3000", "step_report=10000"),
    ("step_report=10000", "step_.*=3000"),
])
def test_apply_exact_beats_regex_in_any_order(raws):
    out = cep.apply_thresholds([_pd("step_a", "1"), _pd("step_report", "1")], _rules(*raws), ())
    assert {p["label"]: p["warn"] for p in out.perfdata} == {"step_a": "3000", "step_report": "10000"}


@pytest.mark.parametrize("raws,expected", [
    # longest regex wins, whatever the order (GLPlugin)
    (("step.*=1", "step_rep.*=2"), {"step_a": "1", "step_report": "2"}),
    (("step_rep.*=2", "step.*=1"), {"step_a": "1", "step_report": "2"}),
    # equal length: the later rule wins
    (("step_.*=1", "s.*_a.*=2"), {"step_a": "2", "step_report": "1"}),
    (("s.*_a.*=2", "step_.*=1"), {"step_a": "1", "step_report": "1"}),
    # the same exact label twice: the later one
    (("step_a=1", "step_a=2"), {"step_a": "2"}),
])
def test_apply_regex_precedence(raws, expected):
    out = cep.apply_thresholds([_pd("step_a", "1"), _pd("step_report", "1")], _rules(*raws), ())
    assert {p["label"]: p["warn"] for p in out.perfdata if "warn" in p} == expected


def test_apply_precedence_is_per_kind():
    out = cep.apply_thresholds([_pd("a", "1")], _rules("a=10"),
                               _rules("a=20", option="--criticalx"))
    assert (out.perfdata[0]["warn"], out.perfdata[0]["crit"]) == ("10", "20")


@pytest.mark.parametrize("pattern,matched", [
    # with '*': a regular expression, matched unanchored (Perl =~)
    ("step_.*", ["step_a", "step_b", "step_a_2"]),
    ("^step_[a].*", ["step_a", "step_a_2"]),
    ("step_[^a].*", ["step_b"]),
    ("step_a.*$", ["step_a", "step_a_2"]),
    ("^step_a$|x*", ["step_a", "step_b", "step_a_2"]),   # x* matches the empty string
    ("_2*$", ["step_a_2"]),                               # "_" then 2s at the end
    ("a_2*", ["step_a_2"]),
    ("c*", ["step_a", "step_b", "step_a_2"]),            # zero or more c: every label
    # without '*': exact label only, no regex
    ("step_a", ["step_a"]),
    ("^step_a$", []),
    ("step_.", []),
])
def test_apply_patterns(pattern, matched):
    perfdata = [_pd("step_a", "1"), _pd("step_b", "1"), _pd("step_a_2", "1")]
    out = cep.apply_thresholds(perfdata, _rules(f"{pattern}=10"), ())
    assert [p["label"] for p in out.perfdata if "warn" in p] == matched


def test_apply_unmatched_rule_leaves_no_trace():
    perfdata = [_pd("a", "50")]
    out = cep.apply_thresholds(perfdata, (), _rules("nomatch=1", option="--criticalx"))
    assert out.perfdata == perfdata
    assert out.status == "OK"
    assert out.breaches == []


# ---------------------------------------------------------------------------
# Status merge (SC-004, data-model.md "Status merge")
# ---------------------------------------------------------------------------

_BREACHES = ["WARNING - a=1ms (warning range 0)", "CRITICAL - b=2ms (critical range 1)"]


@pytest.mark.parametrize("classified,outcome,final,hints", [
    ("OK", "OK", "OK", False),
    ("OK", "WARNING", "WARNING", True),
    ("OK", "CRITICAL", "CRITICAL", True),
    ("WARNING", "OK", "WARNING", False),
    ("WARNING", "WARNING", "WARNING", False),
    ("WARNING", "CRITICAL", "CRITICAL", True),
    ("CRITICAL", "OK", "CRITICAL", False),
    ("CRITICAL", "WARNING", "CRITICAL", False),
    ("CRITICAL", "CRITICAL", "CRITICAL", False),
    ("UNKNOWN", "OK", "UNKNOWN", False),
    ("UNKNOWN", "WARNING", "UNKNOWN", False),
    ("UNKNOWN", "CRITICAL", "UNKNOWN", False),
])
def test_merge_table(classified, outcome, final, hints):
    breaches = [] if outcome == "OK" else list(_BREACHES)
    result = cep.merge_threshold_status(
        classified, cep.ThresholdOutcome([], outcome, breaches))
    assert result == (final, breaches if hints else [])


# ---------------------------------------------------------------------------
# main()-level acceptance (fake container run writing a steps.json)
# ---------------------------------------------------------------------------

import glob
import json
import os
import sys


class _FakeEnv:
    def __init__(self):
        self.ok = True
        self.container_bin = "podman"
        self.has_cgroups2 = False
        self.failure = None


def _report(duration=45000, steps=(), stdout=(), annotations=()):
    """One suite/spec/test; steps are (title, ms); stdout lines verbatim."""
    result = {"duration": duration,
              "steps": [{"title": t, "duration": d, "steps": []} for t, d in steps],
              "stdout": [{"text": line + "\n"} for line in stdout],
              "stderr": [], "errors": []}
    test = {"projectName": "chromium", "results": [result], "annotations": list(annotations)}
    return {"suites": [{"title": "a.test.ts", "suites": [],
                        "specs": [{"title": "t", "tests": [test]}]}]}


@pytest.fixture
def run_check(tmp_path, monkeypatch, capsys):
    """run(report, rc, extra) → (rc, stdout); also .calls = container starts."""
    test_dir = tmp_path / "tests"
    test_dir.mkdir()
    (test_dir / "a.test.ts").write_text("// t")
    monkeypatch.setenv("OMD_ROOT", str(tmp_path))
    monkeypatch.setattr(cep, "ContainerEnv", _FakeEnv)
    monkeypatch.setattr(cep, "container_cleanup", lambda *a: None)

    def run(report=None, rc=0, extra=(), stdout=b"", result_dir=None):
        result_dir = result_dir or str(tmp_path / "res")

        def fake_execute(*a, **k):
            run.calls += 1
            if report is not None:
                target = result_dir
                if "%t" in result_dir:
                    target = sorted(glob.glob(str(tmp_path / "res" / "h" / "svc" / "*")))[-1]
                with open(os.path.join(target, "steps.json"), "w") as f:
                    json.dump(report, f)
            return stdout, b"", rc

        monkeypatch.setattr(cep, "execute_container", fake_execute)
        monkeypatch.setattr(sys, "argv", [
            "check_cep", "--host-name", "h", "--service-description", "svc",
            "--image", "localhost/x:1", "--probe-location", "l",
            "--test-dir", str(test_dir), "--result-dir", result_dir, *extra])
        code = cep.main()
        return code, capsys.readouterr().out

    run.calls = 0
    run.tmp_path = tmp_path
    return run


def _split(out):
    """(status word, summary, perfdata, long output lines)."""
    lines = out.splitlines()
    head, _, perfdata = lines[0].partition(" | ")
    status, _, summary = head.partition(" - ")
    return status, summary, perfdata, lines[1:]


def _thr(*pairs):
    """('w'|'c', raw) pairs → argv."""
    opt = {"w": "--warningx", "c": "--criticalx"}
    return tuple(x for kind, raw in pairs for x in (opt[kind], raw))


US1_OPTS = _thr(("w", "test_duration=20000"), ("c", "test_duration=40000"))


@pytest.mark.parametrize("duration,code,status,hints", [
    (25000, 1, "WARNING", ["WARNING - test_duration=25000ms (warning range 20000)"]),
    (45000, 2, "CRITICAL", ["CRITICAL - test_duration=45000ms (critical range 40000)"]),
    (1500, 0, "OK", []),
])
def test_us1_scenarios_1_to_3(run_check, duration, code, status, hints):
    report = _report(duration=duration)
    _, base = run_check(report)
    rc, out = run_check(report, extra=US1_OPTS)
    assert rc == code
    b_status, b_summary, b_perf, b_long = _split(base)
    t_status, t_summary, t_perf, t_long = _split(out)
    assert b_status == "OK" and t_status == status
    assert t_summary == b_summary
    assert f"'test_duration'={duration}ms;20000;40000" in t_perf.split()
    assert t_perf == b_perf.replace(f"'test_duration'={duration}ms",
                                    f"'test_duration'={duration}ms;20000;40000")
    assert t_long == hints + b_long


def test_us1_scenario_4_two_hint_lines_in_perfdata_order(run_check):
    report = _report(duration=45000, stdout=["NagiosPerfData: 'step_a'=3500ms"])
    _, base = run_check(report)
    rc, out = run_check(report, extra=_thr(("w", "step*=3000"), ("c", "test_duration=40000")))
    assert rc == 2
    t_status, _, t_perf, t_long = _split(out)
    assert t_status == "CRITICAL"
    # perfdata order: test_duration (from the report) before step_a (stdout)
    assert t_long == ["CRITICAL - test_duration=45000ms (critical range 40000)",
                      "WARNING - step_a=3500ms (warning range 3000)"] + _split(base)[3]
    assert "'step_a'=3500ms;3000;" in t_perf.split()


def test_us1_scenario_7_nagiosperfdata_below_start(run_check):
    report = _report(duration=100, stdout=["NagiosPerfData: 'cart_items'=0"])
    rc, out = run_check(report, extra=_thr(("c", "cart_items=1:")))
    assert rc == 2
    _, _, perf, long_lines = _split(out)
    assert "'cart_items'=0;;1:" in perf.split()
    assert long_lines[0] == "CRITICAL - cart_items=0 (critical range 1:)"


def test_fr012_record_has_final_status(run_check):
    rc, out = run_check(_report(duration=45000), extra=US1_OPTS,
                        result_dir=str(run_check.tmp_path / "res" / "%h" / "%s" / "%t"))
    assert rc == 2
    run_dir = sorted(glob.glob(str(run_check.tmp_path / "res" / "h" / "svc" / "*")))[-1]
    with open(os.path.join(run_dir, "cep-result.json"), encoding="utf-8") as f:
        rec = json.load(f)
    assert rec["status"] == "CRITICAL"
    assert rec["exitcode"] == 2
    assert rec["summary"] == out.splitlines()[0].split(" | ")[0]


@pytest.mark.parametrize("raw", ["test_duration=40k", "foo", "''=10", "x=20:10", "x(*=1"])
@pytest.mark.parametrize("option", ["--warningx", "--criticalx"])
def test_malformed_rule_unknown_before_container(run_check, option, raw):
    rc, out = run_check(_report(), extra=(option, raw))
    assert rc == 3
    assert out.splitlines()[0].startswith(f"UNKNOWN - {option} {raw}")
    assert run_check.calls == 0
    assert not glob.glob(str(run_check.tmp_path / "var" / "tmp" / "check_cep.*.pid"))
    assert not (run_check.tmp_path / "res").exists()


@pytest.mark.parametrize("extra,named", [
    (_thr(("w", "a=1k"), ("c", "b=2k")), "--warningx a=1k"),
    (_thr(("c", "b=2k"), ("w", "a=1k")), "--criticalx b=2k"),
])
def test_first_malformed_rule_on_command_line_is_reported(run_check, extra, named):
    rc, out = run_check(_report(), extra=extra)
    assert rc == 3
    assert out.startswith(f"UNKNOWN - {named}: ")


def test_no_threshold_options_config_empty(run_check, monkeypatch):
    seen = {}
    real_build = cep.build_podman_command

    def spy(ctx, *a, **k):
        seen["config"] = ctx.config
        return real_build(ctx, *a, **k)

    monkeypatch.setattr(cep, "build_podman_command", spy)
    rc, _ = run_check(_report(duration=100))
    assert rc == 0
    assert seen["config"].warningx == () and seen["config"].criticalx == ()


@pytest.mark.parametrize("raw", ["x=40k", "foo", "''=10", "x=20:10", "x(*=1"])
@pytest.mark.parametrize("option", ["--warningx", "--criticalx"])
@pytest.mark.parametrize("mode", ["--shell", "--authoring"])
def test_shell_malformed_rule_unknown_before_container(run_check, mode, option, raw):
    rc, out = run_check(_report(), extra=(mode, option, raw))
    assert rc == 3
    assert out.startswith(f"UNKNOWN - {option} {raw}")
    assert run_check.calls == 0


def test_shell_valid_rule_has_no_effect(run_check):
    rc, out = run_check(_report(duration=45000), rc=0,
                        extra=("--shell", "--criticalx", "test_duration=1"))
    assert rc == 0
    assert run_check.calls == 1
    assert out == ""


# ---------------------------------------------------------------------------
# User Story 2 — thresholds in the perfdata
# ---------------------------------------------------------------------------

def test_us2_pattern_rule_on_step_label(run_check):
    report = _report(duration=1500, steps=[("login page", 6200), ("logout", 100)])
    _, base = run_check(report)
    rc, out = run_check(report, extra=_thr(("c", "'login*'=5000")))
    assert rc == 2
    b_perf, t_perf = _split(base)[2], _split(out)[2]
    assert t_perf == b_perf.replace("'login_page'=6200ms", "'login_page'=6200ms;;5000")
    assert "'logout'=100ms" in t_perf.split()


def test_us2_annotation_non_finite_value(run_check):
    report = _report(duration=100, annotations=[{"type": "perfdata_foo", "description": "1..2s"}])
    _, base = run_check(report)
    assert "'foo'=1..2s" in _split(base)[2].split()       # unchanged without options
    rc, out = run_check(report, extra=_thr(("c", "foo=10")))
    assert rc == 0
    t_perf = _split(out)[2]
    assert t_perf == _split(base)[2].replace("'foo'=1..2s", "'foo'=0s;;10")
    assert _split(out)[3] == _split(base)[3]


# ---------------------------------------------------------------------------
# User Story 5 — the test result always wins
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("rc_in,stdout,opts,status,hints", [
    # failed run + warning breach → CRITICAL, unchanged
    (2, b"", _thr(("w", "test_duration=20000")), "CRITICAL", []),
    # broken run + critical breach → UNKNOWN, unchanged
    (3, b"CEPUNKNOWN [[[boom]]]\n", _thr(("c", "test_duration=40000")), "UNKNOWN", []),
    # author WARNING + warning breach → WARNING, no hint
    (1, b"", _thr(("w", "test_duration=20000")), "WARNING", []),
    # author WARNING + critical breach → CRITICAL, one hint
    (1, b"", _thr(("w", "test_duration=20000"), ("c", "test_duration=40000")), "CRITICAL",
     ["CRITICAL - test_duration=45000ms (critical range 40000)"]),
])
def test_us5_test_result_wins(run_check, rc_in, stdout, opts, status, hints):
    report = _report(duration=45000)
    _, base = run_check(report, rc=rc_in, stdout=stdout)
    _, out = run_check(report, rc=rc_in, stdout=stdout, extra=opts)
    b_status, b_summary, b_perf, b_long = _split(base)
    t_status, t_summary, t_perf, t_long = _split(out)
    assert t_status == status
    assert t_summary == b_summary
    assert t_long == hints + b_long
    assert any(p.startswith("'test_duration'=45000ms;") for p in t_perf.split())
    assert t_perf != b_perf


# ---------------------------------------------------------------------------
# User Story 3 — one rule for many steps, overridden for one
# ---------------------------------------------------------------------------

_STEPS_STDOUT = ["NagiosPerfData: 'step_a'=100ms", "NagiosPerfData: 'step_b'=100ms",
                 "NagiosPerfData: 'step_report'=100ms"]


@pytest.mark.parametrize("opts,expected", [
    (_thr(("w", "step_.*=3000"), ("w", "step_report=10000")),
     ["'step_a'=100ms;3000;", "'step_b'=100ms;3000;", "'step_report'=100ms;10000;"]),
    (_thr(("w", "step_report=10000"), ("w", "step_.*=3000")),
     ["'step_a'=100ms;3000;", "'step_b'=100ms;3000;", "'step_report'=100ms;10000;"]),
])
def test_us3_exact_beats_pattern_in_any_order(run_check, opts, expected):
    rc, out = run_check(_report(duration=100, stdout=_STEPS_STDOUT), extra=opts)
    assert rc == 0
    perf = _split(out)[2].split()
    assert all(item in perf for item in expected)


def test_us3_rules_match_final_deduplicated_labels(run_check):
    report = _report(duration=100, stdout=["NagiosPerfData: 'step_a'=1ms",
                                           "NagiosPerfData: 'step_a'=2ms"])
    _, out = run_check(report, extra=_thr(("w", "step_a=10")))
    perf = _split(out)[2].split()
    assert "'step_a'=1ms;10;" in perf
    assert "'step_a_2'=2ms" in perf


# ---------------------------------------------------------------------------
# User Story 4 — unmatched rules are silent
# ---------------------------------------------------------------------------

def test_us4_unmatched_rule_byte_identical(run_check):
    report = _report(duration=45000)
    base_rc, base = run_check(report)
    rc, out = run_check(report, extra=_thr(("c", "test_duraton=40000")))
    assert (rc, out) == (base_rc, base)


def test_us4_unmatched_rule_and_breach(run_check):
    report = _report(duration=45000)
    _, base = run_check(report)
    rc, out = run_check(report, extra=_thr(("c", "test_duraton=1"), ("c", "test_duration=40000")))
    assert rc == 2
    assert _split(out)[3] == ["CRITICAL - test_duration=45000ms (critical range 40000)"] + _split(base)[3]
    assert "test_duraton" not in out


def test_us4_unrecognized_perfdata_line_is_unmatched(run_check):
    report = _report(duration=100, stdout=["NagiosPerfData: 'x'=NaN"])
    base_rc, base = run_check(report)
    rc, out = run_check(report, extra=_thr(("c", "x=1")))
    assert (rc, out) == (base_rc, base)


# ---------------------------------------------------------------------------
# FR-016 — % items always carry min/max 0;100
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("item,expected", [
    ({"label": "x", "value": "37.5", "unit": "%"}, "'x'=37.5%;;;0;100"),
    ({"label": "x", "value": "85", "unit": "%", "warn": "80", "crit": "95"}, "'x'=85%;80;95;0;100"),
    ({"label": "x", "value": "85", "unit": "%", "crit": "95"}, "'x'=85%;;95;0;100"),
    ({"label": "x", "value": "85", "unit": "%", "warn": "80"}, "'x'=85%;80;;0;100"),
    ({"label": "x", "value": "85", "unit": "ms"}, "'x'=85ms"),
    ({"label": "x", "value": "85"}, "'x'=85"),
])
def test_percent_min_max(item, expected):
    assert cep.format_perfdata([item]) == expected


def test_percent_min_max_without_options(run_check):
    report = _report(duration=100, stdout=["NagiosPerfData: 'cpu'=85%"],
                     annotations=[{"type": "perfdata_load", "description": "40%"}])
    rc, out = run_check(report)
    assert rc == 0
    perf = _split(out)[2].split()
    assert "'cpu'=85%;;;0;100" in perf
    assert "'load'=40%;;;0;100" in perf
    assert "'test_duration'=100ms" in perf


def test_percent_min_max_with_threshold(run_check):
    report = _report(duration=100, stdout=["NagiosPerfData: 'cpu'=85%"])
    rc, out = run_check(report, extra=_thr(("w", "cpu=80"), ("c", "cpu=95")))
    assert rc == 1
    assert "'cpu'=85%;80;95;0;100" in _split(out)[2].split()
    assert _split(out)[3][0] == "WARNING - cpu=85% (warning range 80)"


# ---------------------------------------------------------------------------
# Council run-5 additions: output-level cases for SC-006
# ---------------------------------------------------------------------------

def test_author_warning_mixed_breaches_raised_to_critical(run_check):
    """WARNING → CRITICAL lists every breach, the WARNING one too (FR-010a)."""
    report = _report(duration=45000, stdout=["NagiosPerfData: 'step_a'=3500ms"])
    _, base = run_check(report, rc=1)
    rc, out = run_check(report, rc=1, extra=_thr(("w", "step*=3000"), ("c", "test_duration=40000")))
    assert rc == 2
    assert _split(out)[3] == ["CRITICAL - test_duration=45000ms (critical range 40000)",
                              "WARNING - step_a=3500ms (warning range 3000)"] + _split(base)[3]


def test_item_breaching_both_ranges_one_line(run_check):
    report = _report(duration=45000)
    rc, out = run_check(report, extra=US1_OPTS)
    assert rc == 2
    assert [l for l in _split(out)[3] if "test_duration" in l] == \
        ["CRITICAL - test_duration=45000ms (critical range 40000)"]


def test_step_hint_precedes_testduration(run_check):
    report = _report(duration=45000, steps=[("login page", 6200)])
    rc, out = run_check(report, extra=_thr(("c", "login_page=5000"), ("c", "test_duration=40000")))
    assert rc == 2
    assert _split(out)[3][:2] == ["CRITICAL - login_page=6200ms (critical range 5000)",
                                  "CRITICAL - test_duration=45000ms (critical range 40000)"]


def test_first_line_with_report_url_differs_only_in_status(run_check):
    report = _report(duration=45000)
    url = ("--report-url", "/r/%h/%s/index.html")
    _, base = run_check(report, extra=url)
    _, out = run_check(report, extra=url + _thr(("c", "test_duration=40000")))
    b_head, t_head = base.splitlines()[0], out.splitlines()[0]
    assert t_head.split(" | ")[0] == "CRITICAL" + b_head.split(" | ")[0][len("OK"):]
    assert "Report</a>" in t_head


def test_hint_line_is_masked(run_check, monkeypatch):
    monkeypatch.setenv("CEP_TEST_SECRET", "s3cr3t-value")
    report = _report(duration=100, stdout=["NagiosPerfData: 'tok_s3cr3t-value'=5ms"])
    rc, out = run_check(report, extra=("--environ", "CEP_TEST_SECRET") + _thr(("c", "tok_*=1")))
    assert rc == 2
    hint = _split(out)[3][0]
    assert hint == "CRITICAL - tok_***=5ms (critical range 1)"
