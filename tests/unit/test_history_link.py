"""Unit tests for --history-url (spec 026 FR-011a, contracts/plugin-cli.md)."""
import glob
import json
import os
import sys

import pytest

from conftest import _cep_mod as cep


class _FakeEnv:
    def __init__(self):
        self.ok = True
        self.container_bin = "podman"
        self.has_cgroups2 = False
        self.failure = None


@pytest.fixture
def run_check(tmp_path, monkeypatch, capsys):
    test_dir = tmp_path / "tests"
    test_dir.mkdir()
    (test_dir / "a.test.ts").write_text("// t")
    monkeypatch.setenv("OMD_ROOT", str(tmp_path))
    monkeypatch.setattr(cep, "ContainerEnv", _FakeEnv)
    monkeypatch.setattr(cep, "container_cleanup", lambda *a: None)
    monkeypatch.setattr(cep, "execute_container", lambda *a, **k: (b"", b"", 0))

    def run(*extra, host="h", service="svc"):
        monkeypatch.setattr(sys, "argv", [
            "check_cep", "--host-name", host, "--service-description", service,
            "--image", "localhost/x:1", "--probe-location", "l",
            "--test-dir", str(test_dir),
            "--result-dir", str(tmp_path / "res" / "%h" / "%s" / "%t"), *extra])
        rc = cep.main()
        out = capsys.readouterr().out
        runs = sorted(glob.glob(str(tmp_path / "res" / "*" / "*" / "*")))
        return rc, out, runs[-1]

    return run


REPORT = "/cep/thruk/cgi-bin/check_cep.cgi?host=%h&service=%s&ts=%t"
HISTORY = "/cep/thruk/cgi-bin/check_cep.cgi?host=%h&service=%s&show_history=1"


def test_history_anchor_after_report_anchor(run_check):
    _, out, _ = run_check("--report-url", REPORT, "--history-url", HISTORY)
    first = out.splitlines()[0].split(" | ")[0]
    head, report_part = first.split(' <a href="/cep/thruk/cgi-bin/check_cep.cgi?host=h&service=svc&ts=', 1)
    assert head == "OK - test svc succeeded"
    assert report_part.endswith(
        '" target="_blank">Report</a>'
        ' <a href="/cep/thruk/cgi-bin/check_cep.cgi?host=h&service=svc&show_history=1"'
        ' target="_blank">History</a>')


def test_history_anchor_without_report_url(run_check):
    _, out, _ = run_check("--history-url", HISTORY)
    first = out.splitlines()[0].split(" | ")[0]
    assert first == ('OK - test svc succeeded'
                     ' <a href="/cep/thruk/cgi-bin/check_cep.cgi?host=h&service=svc&show_history=1"'
                     ' target="_blank">History</a>')


def test_history_anchor_uses_href_target(run_check):
    _, out, _ = run_check("--history-url", HISTORY, "--href-target", "_self")
    assert 'target="_self">History</a>' in out.splitlines()[0]


def test_history_url_encoding_like_report_url(run_check):
    _, out, _ = run_check("--history-url", HISTORY, host="shop & co", service="m5 price")
    assert ('<a href="/cep/thruk/cgi-bin/check_cep.cgi?host=shop%20%26%20co'
            '&service=m5%20price&show_history=1"') in out.splitlines()[0]


def test_without_history_url_no_history_anchor(run_check):
    _, out, _ = run_check("--report-url", "/site/check_cep/%h/%s/%t/playwright-report/index.html")
    first = out.splitlines()[0]
    assert ">History</a>" not in first
    assert first.startswith('OK - test svc succeeded <a href="/site/check_cep/h/svc/')
    assert first.split(" | ")[0].endswith('/playwright-report/index.html" target="_blank">Report</a>')


def test_record_summary_excludes_history_anchor(run_check):
    _, out, run_dir = run_check("--report-url", REPORT, "--history-url", HISTORY)
    with open(os.path.join(run_dir, "cep-result.json"), encoding="utf-8") as f:
        rec = json.load(f)
    assert rec["summary"] == "OK - test svc succeeded"
