"""PID file modes and lifetime (spec 030 FR-013a, FR-013c; data-model.md "PID file modes")."""
import os
import subprocess
import sys

import pytest

from conftest import _cep_mod as cep


class _FakeEnv:
    ok = True
    failure = None
    container_bin = "podman"
    has_cgroups2 = False


@pytest.fixture
def cep_run(tmp_path, monkeypatch, capsys):
    """run(extra, authoring, execute) → (rc, stdout); .calls counts container starts."""
    monkeypatch.setenv("OMD_ROOT", str(tmp_path))
    monkeypatch.setenv("TMPDIR", str(tmp_path / "tmp"))
    (tmp_path / "tmp").mkdir()
    (tmp_path / "etc" / "check_cep" / "tests" / "h" / "svc").mkdir(parents=True)
    (tmp_path / "etc" / "check_cep" / "tests" / "h" / "svc" / "a.test.ts").write_text("// t")
    monkeypatch.setattr(cep, "ContainerEnv", _FakeEnv)
    monkeypatch.setattr(cep, "container_cleanup", lambda *a: None)

    def run(extra=(), authoring=False, execute=None):
        def fake_execute(*a, **k):
            run.calls += 1
            if execute:
                return execute(*a, **k)
            return b"", b"", 0

        monkeypatch.setattr(cep, "execute_container", fake_execute)
        argv = ["check_cep", "--host-name", "h", "--service-description", "svc",
                "--image", "localhost/x:1", "--probe-location", "l",
                "--result-dir", str(tmp_path / "res"), *extra]
        if authoring:
            argv.append("--authoring")
        monkeypatch.setattr(sys, "argv", argv)
        code = cep.main()
        return code, capsys.readouterr().out

    run.calls = 0
    run.pid_file = tmp_path / "var" / "tmp" / "check_cep.h__svc.pid"
    run.tmp_path = tmp_path
    return run


def _dead_pid():
    proc = subprocess.Popen(["true"])
    proc.wait()
    return proc.pid


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def test_write_pid_file_authoring_mode(tmp_path):
    path = str(tmp_path / "p.pid")
    cep.write_pid_file(path, "authoring")
    assert open(path).read() == f"{os.getpid()}\nauthoring"


def test_write_pid_file_check_mode_single_line(tmp_path):
    path = str(tmp_path / "p.pid")
    cep.write_pid_file(path)
    assert open(path).read() == str(os.getpid())


def test_check_pid_file_live_authoring(tmp_path):
    path = tmp_path / "p.pid"
    path.write_text(f"{os.getpid()}\nauthoring")
    assert cep.check_pid_file(str(path)) == (os.getpid(), "authoring")


def test_check_pid_file_old_one_line_file(tmp_path):
    path = tmp_path / "p.pid"
    path.write_text(f"{os.getpid()}\n")
    assert cep.check_pid_file(str(path)) == (os.getpid(), None)


def test_check_pid_file_stale(tmp_path):
    path = tmp_path / "p.pid"
    path.write_text(f"{_dead_pid()}\nauthoring")
    assert cep.check_pid_file(str(path)) is None


def test_check_pid_file_garbage(tmp_path):
    path = tmp_path / "p.pid"
    path.write_text("not a pid\n")
    assert cep.check_pid_file(str(path)) is None


def test_check_pid_file_missing(tmp_path):
    assert cep.check_pid_file(str(tmp_path / "none.pid")) is None


# ---------------------------------------------------------------------------
# main(): messages (FR-013a)
# ---------------------------------------------------------------------------

def test_check_during_authoring_is_unknown(cep_run):
    cep_run.pid_file.parent.mkdir(parents=True)
    cep_run.pid_file.write_text(f"{os.getpid()}\nauthoring")
    rc, out = cep_run()
    assert rc == 3
    assert out.strip() == f"UNKNOWN - authoring in progress for svc (PID {os.getpid()})"
    assert cep_run.calls == 0


def test_check_during_check_keeps_duplicate_message(cep_run):
    cep_run.pid_file.parent.mkdir(parents=True)
    cep_run.pid_file.write_text(str(os.getpid()))
    rc, out = cep_run()
    assert rc == 3
    assert out.strip() == (f"UNKNOWN - test svc duplicate, process with PID "
                           f"{os.getpid()} is already running")
    assert cep_run.calls == 0


def test_authoring_during_check_keeps_duplicate_message(cep_run):
    cep_run.pid_file.parent.mkdir(parents=True)
    cep_run.pid_file.write_text(str(os.getpid()))
    rc, out = cep_run(authoring=True)
    assert rc == 3
    assert "duplicate, process with PID" in out
    assert cep_run.calls == 0


def test_authoring_session_writes_mode_line(cep_run):
    seen = {}

    def execute(*a, **k):
        seen["content"] = cep_run.pid_file.read_text()
        return b"", b"", 0

    rc, _ = cep_run(authoring=True, execute=execute)
    assert rc == 0
    assert seen["content"] == f"{os.getpid()}\nauthoring"
    assert not cep_run.pid_file.exists()


def test_stale_authoring_pid_is_overwritten(cep_run):
    cep_run.pid_file.parent.mkdir(parents=True)
    cep_run.pid_file.write_text(f"{_dead_pid()}\nauthoring")
    rc, _ = cep_run(extra=("--shell",))
    assert rc == 0
    assert cep_run.calls == 1


# ---------------------------------------------------------------------------
# main(): lifetime (FR-013c)
# ---------------------------------------------------------------------------

def test_pid_file_present_during_auth_retry(cep_run, monkeypatch):
    seen = {}

    def fake_retry(*a, **k):
        seen["exists"] = cep_run.pid_file.exists()
        return b"", b"", 0

    monkeypatch.setattr(cep, "retry_with_auth", fake_retry)
    cep_run(extra=("--registry-username", "u", "--registry-password", "p"),
            execute=lambda *a, **k: (b"", b"Error: Authentication is required", 125))
    assert seen == {"exists": True}
    assert not cep_run.pid_file.exists()


def test_pid_file_removed_when_container_raises(cep_run):
    def boom(*a, **k):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        cep_run(extra=("--shell",), execute=boom)
    assert not cep_run.pid_file.exists()
