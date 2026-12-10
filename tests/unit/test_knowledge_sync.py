"""knowledge_sync_back: every state of data-model.md "Knowledge sync — states"
(spec 030 FR-016…FR-018)."""
import multiprocessing
import os
import re
import stat

import pytest

from conftest import _cep_mod as cep

SERVICE = "Login"


@pytest.fixture
def sync(tmp_path):
    """sync(original, session, host_now) → (rc, temp dir); host/result dirs on .host/.res."""
    host = tmp_path / "web01"
    host.mkdir()
    res = tmp_path / "res"
    res.mkdir()

    def run(original, session, host_now="same", prepare_session=None):
        if original is not None:
            (host / "KNOWLEDGE.md").write_bytes(original)
        temp = tmp_path / "kn"
        temp.mkdir()
        if prepare_session:
            prepare_session(temp / "KNOWLEDGE.md")
        elif session is not None:
            (temp / "KNOWLEDGE.md").write_bytes(session)
        if host_now != "same":
            if host_now is None:
                (host / "KNOWLEDGE.md").unlink()
            else:
                (host / "KNOWLEDGE.md").write_bytes(host_now)
        rc = cep.knowledge_sync_back(str(temp), original, str(host), SERVICE, str(res))
        return rc, temp

    run.host, run.res = host, res
    return run


def _side_files(host):
    return sorted(p.name for p in host.iterdir() if p.name.endswith(".new"))


def test_k1_unchanged_host_untouched(sync, capsys):
    (sync.host / "KNOWLEDGE.md").write_bytes(b"- a\n")
    os.utime(str(sync.host / "KNOWLEDGE.md"), (1000, 1000))
    temp = sync.host.parent / "kn"
    temp.mkdir()
    (temp / "KNOWLEDGE.md").write_bytes(b"- a\n")
    rc = cep.knowledge_sync_back(str(temp), b"- a\n", str(sync.host), SERVICE, str(sync.res))
    assert rc is None
    assert os.stat(str(sync.host / "KNOWLEDGE.md")).st_mtime == 1000
    assert not temp.exists()
    assert capsys.readouterr().err == ""


def test_k2_no_host_file_empty_session(sync, capsys):
    rc, temp = sync(None, b"")
    assert rc is None
    assert list(sync.host.iterdir()) == []
    assert not temp.exists()
    assert capsys.readouterr().err == ""


def test_k3_replace_keeps_mode(sync, capsys):
    (sync.host / "KNOWLEDGE.md").write_bytes(b"- a\n")
    os.chmod(str(sync.host / "KNOWLEDGE.md"), 0o640)
    gid = os.stat(str(sync.host / "KNOWLEDGE.md")).st_gid
    temp = sync.host.parent / "kn"
    temp.mkdir()
    (temp / "KNOWLEDGE.md").write_bytes(b"- a\n- b\n")
    rc = cep.knowledge_sync_back(str(temp), b"- a\n", str(sync.host), SERVICE, str(sync.res))
    assert rc is None
    host_file = sync.host / "KNOWLEDGE.md"
    assert host_file.read_bytes() == b"- a\n- b\n"
    assert stat.S_IMODE(os.stat(str(host_file)).st_mode) == 0o640
    assert os.stat(str(host_file)).st_gid == gid
    assert sorted(p.name for p in sync.host.iterdir()) == ["KNOWLEDGE.md"]
    assert not temp.exists()
    assert capsys.readouterr().err == ""


def test_k3_group_change_failure_is_silent(sync, capsys, monkeypatch):
    def no_chown(*a):
        raise PermissionError(1, "Operation not permitted")

    monkeypatch.setattr(cep.os, "chown", no_chown)
    rc, _ = sync(b"- a\n", b"- b\n")
    assert rc is None
    assert (sync.host / "KNOWLEDGE.md").read_bytes() == b"- b\n"
    assert capsys.readouterr().err == ""


def test_k3n_creates_host_file_0644(sync, capsys):
    old = os.umask(0o077)
    try:
        rc, temp = sync(None, b"- first\n")
    finally:
        os.umask(old)
    assert rc is None
    host_file = sync.host / "KNOWLEDGE.md"
    assert host_file.read_bytes() == b"- first\n"
    assert stat.S_IMODE(os.stat(str(host_file)).st_mode) == 0o644
    assert not list(sync.res.iterdir())
    assert not temp.exists()


def test_k4_conflict_side_file(sync, capsys):
    old = os.umask(0o077)
    try:
        rc, temp = sync(b"- a\n", b"- mine\n", host_now=b"- theirs\n")
    finally:
        os.umask(old)
    assert rc is None
    assert (sync.host / "KNOWLEDGE.md").read_bytes() == b"- theirs\n"
    sides = _side_files(sync.host)
    assert len(sides) == 1
    assert re.fullmatch(r"KNOWLEDGE\.md\.Login\.\d{8}-\d{6}\.new", sides[0])
    side = sync.host / sides[0]
    assert side.read_bytes() == b"- mine\n"
    assert stat.S_IMODE(os.stat(str(side)).st_mode) == 0o644
    err = capsys.readouterr().err
    assert err.strip() == (f"WARNING: {sync.host}/KNOWLEDGE.md changed during this session; "
                           f"your version is in {side} — merge by hand")
    assert not temp.exists()


def test_k4_host_file_deleted_meanwhile(sync):
    rc, _ = sync(b"- a\n", b"- mine\n", host_now=None)
    assert rc is None
    assert not (sync.host / "KNOWLEDGE.md").exists()
    assert len(_side_files(sync.host)) == 1


def test_k4_name_clash_gets_suffix(sync, monkeypatch):
    monkeypatch.setattr(cep.time, "strftime", lambda fmt: "20261210-120000")
    (sync.host / "KNOWLEDGE.md.Login.20261210-120000.new").write_bytes(b"older")
    rc, _ = sync(b"- a\n", b"- mine\n", host_now=b"- theirs\n")
    assert rc is None
    assert (sync.host / "KNOWLEDGE.md.Login.20261210-120000.new").read_bytes() == b"older"
    assert (sync.host / "KNOWLEDGE.md.Login.20261210-120000-1.new").read_bytes() == b"- mine\n"


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores directory permissions")
def test_k5_host_not_writable(sync, capsys):
    (sync.host / "KNOWLEDGE.md").write_bytes(b"- a\n")
    os.chmod(str(sync.host), 0o555)
    try:
        temp = sync.host.parent / "kn"
        temp.mkdir()
        (temp / "KNOWLEDGE.md").write_bytes(b"- b\n")
        rc = cep.knowledge_sync_back(str(temp), b"- a\n", str(sync.host), SERVICE, str(sync.res))
    finally:
        os.chmod(str(sync.host), 0o755)
    assert rc is None
    fallback = sync.res / "KNOWLEDGE.md"
    assert fallback.read_bytes() == b"- b\n"
    assert stat.S_IMODE(os.stat(str(fallback)).st_mode) == 0o600
    assert os.stat(str(fallback)).st_uid == os.getuid()
    assert (sync.host / "KNOWLEDGE.md").read_bytes() == b"- a\n"
    err = capsys.readouterr().err.strip()
    assert err.startswith(f"WARNING: could not write {sync.host}/KNOWLEDGE.md (")
    assert err.endswith(f"); your version is in {fallback}")
    assert not temp.exists()


def _fail_host_write(monkeypatch):
    def fail(*a):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(cep, "_write_host_knowledge", fail)


@pytest.mark.parametrize("planted", ["symlink", "file"])
def test_k5_planted_fallback_is_not_written(sync, capsys, monkeypatch, tmp_path, planted):
    _fail_host_write(monkeypatch)
    target = tmp_path / "elsewhere"
    target.write_bytes(b"untouched")
    fallback = sync.res / "KNOWLEDGE.md"
    if planted == "symlink":
        fallback.symlink_to(target)
    else:
        fallback.write_bytes(b"planted")
    rc, temp = sync(b"- a\n", b"- b\n")
    assert rc == 3
    assert target.read_bytes() == b"untouched"
    if planted == "file":
        assert fallback.read_bytes() == b"planted"
    else:
        assert os.path.islink(str(fallback))
    assert temp.exists()
    assert (temp / "KNOWLEDGE.md").read_bytes() == b"- b\n"


def test_k5b_both_writes_fail(sync, capsys, monkeypatch):
    _fail_host_write(monkeypatch)
    os.rmdir(str(sync.res))
    rc, temp = sync(b"- a\n", b"- b\n")
    assert rc == 3
    assert temp.exists()
    err = capsys.readouterr().err.strip()
    assert err.startswith(f"WARNING: could not save your KNOWLEDGE.md to {sync.host}/KNOWLEDGE.md (")
    assert err.endswith(f"; it is kept in {temp}")
    assert f"or {sync.res}/KNOWLEDGE.md (" in err


def test_k6_session_deleted_file(sync, capsys):
    rc, temp = sync(b"- a\n", None)
    assert rc is None
    assert (sync.host / "KNOWLEDGE.md").read_bytes() == b"- a\n"
    assert capsys.readouterr().err.strip() == (
        f"WARNING: KNOWLEDGE.md was deleted in this session; {sync.host}/KNOWLEDGE.md left unchanged")
    assert not temp.exists()


@pytest.mark.parametrize("kind,reason", [("symlink", "symbolic link"), ("fifo", "FIFO"),
                                         ("dir", "directory")])
def test_k6b_not_a_regular_file(sync, capsys, tmp_path, kind, reason):
    outside = tmp_path / "outside.md"
    outside.write_bytes(b"- leaked\n")

    def prepare(path):
        if kind == "symlink":
            path.symlink_to(outside)
        elif kind == "fifo":
            os.mkfifo(str(path))
        else:
            path.mkdir()

    rc, temp = sync(b"- a\n", None, prepare_session=prepare)
    assert rc is None
    assert (sync.host / "KNOWLEDGE.md").read_bytes() == b"- a\n"
    assert capsys.readouterr().err.strip() == (
        f"WARNING: {temp}/KNOWLEDGE.md is not a regular file ({reason}); "
        f"{sync.host}/KNOWLEDGE.md left unchanged")
    assert not temp.exists()
    assert outside.read_bytes() == b"- leaked\n"


# ---------------------------------------------------------------------------
# Two sessions ending at once (FR-016 serialization)
# ---------------------------------------------------------------------------

def _worker(host, base, service, text, barrier):
    temp = os.path.join(base, f"kn-{service}")
    os.mkdir(temp)
    with open(os.path.join(temp, "KNOWLEDGE.md"), "wb") as f:
        f.write(text)
    res = os.path.join(base, f"res-{service}")
    os.mkdir(res)
    barrier.wait()
    cep.knowledge_sync_back(temp, b"- a\n", host, service, res)


def test_two_processes_lose_nothing(tmp_path):
    host = tmp_path / "web01"
    host.mkdir()
    (host / "KNOWLEDGE.md").write_bytes(b"- a\n")
    ctx = multiprocessing.get_context("fork")
    barrier = ctx.Barrier(2)
    procs = [ctx.Process(target=_worker, args=(str(host), str(tmp_path), svc, text, barrier))
             for svc, text in (("Login", b"- a\n- login\n"), ("Order", b"- a\n- order\n"))]
    for p in procs:
        p.start()
    for p in procs:
        p.join(30)
        assert p.exitcode == 0
    contents = [(host / "KNOWLEDGE.md").read_bytes()]
    contents += [(host / name).read_bytes() for name in _side_files(host)]
    assert sorted(contents) == [b"- a\n- login\n", b"- a\n- order\n"]
    assert sorted(p.name for p in host.iterdir() if not p.name.endswith(".new")) == ["KNOWLEDGE.md"]
