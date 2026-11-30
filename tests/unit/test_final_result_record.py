"""Unit tests for the final-result record cep-result.json (spec 026 FR-022).

contracts/final-result-record.md: written by the host plugin after the
container has ended, atomically, site-owned mode 0644, never world-writable;
summary = printed first line without perfdata and without Report/History
anchors, masked; exitcode = status code = process exit code. A duplicate
invocation creates no run folder.
"""
import glob
import json
import logging
import os
import stat
import sys

import pytest

from conftest import _cep_mod as cep, make_config, make_ctx


class _FakeEnv:
    def __init__(self):
        self.ok = True
        self.container_bin = "podman"
        self.has_cgroups2 = False
        self.failure = None


@pytest.fixture
def run_check(tmp_path, monkeypatch):
    """Run main() with a mocked container; returns (rc, stdout, run_dir)."""
    test_dir = tmp_path / "tests"
    test_dir.mkdir()
    (test_dir / "a.test.ts").write_text("// t")
    monkeypatch.setenv("OMD_ROOT", str(tmp_path))
    monkeypatch.setattr(cep, "ContainerEnv", _FakeEnv)
    monkeypatch.setattr(cep, "container_cleanup", lambda *a: None)

    def run(execute_result, extra=(), result_dir=None, during=None, capsys=None):
        def fake_execute(*a, **k):
            if during:
                during()
            return execute_result

        monkeypatch.setattr(cep, "execute_container", fake_execute)
        monkeypatch.setattr(sys, "argv", [
            "check_cep", "--host-name", "h", "--service-description", "svc",
            "--image", "localhost/x:1", "--probe-location", "l",
            "--test-dir", str(test_dir),
            "--result-dir", result_dir or str(tmp_path / "res" / "%h" / "%s" / "%t"),
            *extra])
        rc = cep.main()
        out = capsys.readouterr().out if capsys else ""
        runs = sorted(glob.glob(str(tmp_path / "res" / "h" / "svc" / "*")))
        return rc, out, (runs[-1] if runs else None)

    run.tmp_path = tmp_path
    return run


def read_record(run_dir):
    with open(os.path.join(run_dir, "cep-result.json"), encoding="utf-8") as f:
        return json.load(f)


def first_line_without_perfdata_and_anchors(out):
    line = out.splitlines()[0]
    line = line.split(" | ")[0]
    for anchor in ("Report", "History"):
        idx = line.find(' <a href="')
        while idx != -1 and f">{anchor}</a>" in line[idx:]:
            end = line.index("</a>", idx) + len("</a>")
            line = line[:idx] + line[end:]
            idx = line.find(' <a href="')
    return line


@pytest.mark.parametrize("execute_result,status,code", [
    ((b"", b"", 0), "OK", 0),
    ((b"", b"", 1), "WARNING", 1),
    ((b"", b"", 2), "CRITICAL", 2),
    ((b"CEPUNKNOWN [[[boom]]]\n", b"", 3), "UNKNOWN", 3),
    ((b"", b"Error: docker.io/x/y: image not known\n", 125), "UNKNOWN", 3),
])
def test_record_written_per_status(run_check, capsys, execute_result, status, code):
    rc, out, run_dir = run_check(execute_result,
                                 extra=("--report-url", "/r/%h/%s/%t/index.html"),
                                 capsys=capsys)
    assert rc == code
    rec = read_record(run_dir)
    assert rec["schema"] == 1
    assert rec["status"] == status
    assert rec["exitcode"] == code == rc
    assert rec["plugin_version"] == cep.CEP_VERSION
    assert rec["written"].isdigit()
    assert rec["summary"] == first_line_without_perfdata_and_anchors(out)
    assert "<a href" not in rec["summary"]
    assert " | " not in rec["summary"]


def test_summary_masked(run_check, capsys, monkeypatch):
    monkeypatch.setenv("CEP_TEST_SECRET", "s3cr3t-value")
    rc, out, run_dir = run_check((b"CEPUNKNOWN [[[login with s3cr3t-value failed]]]\n", b"", 3),
                                 extra=("--environ", "CEP_TEST_SECRET"), capsys=capsys)
    rec = read_record(run_dir)
    assert "s3cr3t-value" not in rec["summary"]
    assert "***" in rec["summary"]
    assert rec["summary"] == first_line_without_perfdata_and_anchors(out)


def test_record_mode_and_owner(run_check, capsys):
    _, _, run_dir = run_check((b"", b"", 0), capsys=capsys)
    st = os.stat(os.path.join(run_dir, "cep-result.json"))
    assert stat.S_ISREG(st.st_mode)
    assert stat.S_IMODE(st.st_mode) == 0o644
    assert st.st_uid == os.getuid()
    # the run folder itself is still world-writable (intentional, constitution V)
    assert stat.S_IMODE(os.stat(run_dir).st_mode) == 0o777


def test_planted_record_replaced(run_check, capsys):
    tmp_path = run_check.tmp_path

    def plant():
        run_dir = glob.glob(str(tmp_path / "res" / "h" / "svc" / "*"))[0]
        path = os.path.join(run_dir, "cep-result.json")
        with open(path, "w") as f:
            json.dump({"schema": 1, "status": "OK", "exitcode": 0, "summary": "forged"}, f)
        os.chmod(path, 0o777)

    rc, _, run_dir = run_check((b"", b"", 2), during=plant, capsys=capsys)
    assert rc == 2
    rec = read_record(run_dir)
    assert rec["status"] == "CRITICAL"
    assert rec["summary"] != "forged"
    assert stat.S_IMODE(os.stat(os.path.join(run_dir, "cep-result.json")).st_mode) == 0o644


def test_record_written_only_after_container_ended(run_check, capsys):
    tmp_path = run_check.tmp_path
    seen = []

    def look():
        run_dir = glob.glob(str(tmp_path / "res" / "h" / "svc" / "*"))[0]
        seen.append(os.path.exists(os.path.join(run_dir, "cep-result.json")))

    _, _, run_dir = run_check((b"", b"", 0), during=look, capsys=capsys)
    assert seen == [False]
    assert os.path.exists(os.path.join(run_dir, "cep-result.json"))


def test_atomic_write_via_replace_in_same_folder(run_check, capsys, monkeypatch):
    calls = []
    real_replace = os.replace

    def spy_replace(src, dst):
        calls.append((src, dst))
        with open(src, encoding="utf-8") as f:
            json.load(f)  # the temporary file is already complete
        return real_replace(src, dst)

    monkeypatch.setattr(cep.os, "replace", spy_replace)
    _, _, run_dir = run_check((b"", b"", 0), capsys=capsys)
    record_calls = [c for c in calls if c[1].endswith("cep-result.json")]
    assert len(record_calls) == 1
    src, dst = record_calls[0]
    assert os.path.dirname(src) == os.path.dirname(dst) == run_dir
    assert src != dst
    leftovers = [n for n in os.listdir(run_dir) if n != "cep-result.json" and "cep-result" in n]
    assert leftovers == []


def test_duplicate_invocation_creates_no_run_folder(run_check, capsys, tmp_path):
    pid_file = tmp_path / "var" / "tmp" / f"check_cep.{cep.derive_testident('h', 'svc')}.pid"
    pid_file.parent.mkdir(parents=True)
    pid_file.write_text(str(os.getppid()))  # a live process
    rc, out, run_dir = run_check((b"", b"", 0), capsys=capsys)
    assert rc == 3
    assert "duplicate" in out
    assert run_dir is None
    assert not (tmp_path / "res").exists()


def test_no_record_without_percent_t(run_check, capsys, tmp_path):
    flat = tmp_path / "flat"
    rc, _, _ = run_check((b"", b"", 0), result_dir=str(flat), capsys=capsys)
    assert rc == 0
    assert not (flat / "cep-result.json").exists()


def test_no_record_for_remote_result_dest(tmp_path):
    ctx = make_ctx(result_dir=str(tmp_path),
                   config=make_config(result_dest="s3", result_dir="/x/%h/%s/%t"))
    cep.write_final_result(ctx, "OK", 0, "OK - fine")
    assert not (tmp_path / "cep-result.json").exists()


def test_write_failure_logged_and_ignored(tmp_path, caplog):
    run_dir = tmp_path / "ro"
    run_dir.mkdir()
    run_dir.chmod(0o555)
    try:
        ctx = make_ctx(result_dir=str(run_dir), config=make_config(result_dir="/x/%h/%s/%t"))
        cep.logger.setLevel(logging.DEBUG)
        with caplog.at_level(logging.DEBUG, logger="check_cep"):
            cep.write_final_result(ctx, "OK", 0, "OK - fine")  # must not raise
        assert not (run_dir / "cep-result.json").exists()
        assert any("cep-result.json" in r.getMessage() for r in caplog.records)
    finally:
        run_dir.chmod(0o755)


def test_write_failure_changes_neither_output_nor_exit_code(run_check, capsys):
    tmp_path = run_check.tmp_path

    def make_readonly():
        run_dir = glob.glob(str(tmp_path / "res" / "h" / "svc" / "*"))[0]
        os.chmod(run_dir, 0o555)

    rc_ro, out_ro, run_dir = run_check((b"", b"", 2), during=make_readonly, capsys=capsys)
    os.chmod(run_dir, 0o777)
    assert not os.path.exists(os.path.join(run_dir, "cep-result.json"))
    rc, out, _ = run_check((b"", b"", 2), capsys=capsys)
    assert (rc_ro, out_ro) == (rc, out)


def test_output_identical_with_and_without_record(run_check, capsys, monkeypatch):
    # no %t in the link: both runs may straddle a second boundary
    extra = ("--report-url", "/r/%h/%s/index.html")
    rc_with, out_with, _ = run_check((b"", b"", 1), extra=extra, capsys=capsys)
    monkeypatch.setattr(cep, "write_final_result", lambda *a, **k: None)
    rc_without, out_without, _ = run_check((b"", b"", 1), extra=extra, capsys=capsys)
    assert (rc_with, out_with) == (rc_without, out_without)
