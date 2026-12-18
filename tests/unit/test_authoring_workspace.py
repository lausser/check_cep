"""Service authoring workspace (spec 030): resolution, intent warnings,
knowledge mount, leftover report and the authoring session wrapper."""
import os
import shutil
import sys
import tempfile

import pytest

from conftest import _cep_mod as cep, make_config, make_ctx


def _ctx(tmp_path, host="web01", service="Login", **config):
    cfg = make_config(host_name=host, service_description=service,
                      authoring=True, shell=True, **config)
    return make_ctx(hostname=host, servicedescription=service,
                    omd_root=str(tmp_path), config=cfg)


# ---------------------------------------------------------------------------
# authoring_workspace_dir (FR-004, FR-008, FR-010)
# ---------------------------------------------------------------------------

def test_derived_workspace_is_service_folder(tmp_path):
    path = cep.authoring_workspace_dir(_ctx(tmp_path))
    assert path == str(tmp_path / "etc" / "check_cep" / "tests" / "web01" / "Login")


def test_derived_workspace_with_spaces(tmp_path):
    path = cep.authoring_workspace_dir(_ctx(tmp_path, host="web 01", service="My Login"))
    assert path == str(tmp_path / "etc" / "check_cep" / "tests" / "web 01" / "My Login")


def test_derived_workspace_relative_site_root(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    ctx = _ctx(tmp_path)._replace(omd_root=".")
    assert cep.authoring_workspace_dir(ctx) == str(
        tmp_path / "etc" / "check_cep" / "tests" / "web01" / "Login")


def test_derived_workspace_equals_check_layer(tmp_path):
    """US1 acceptance 3: a check of the same host/service runs this folder."""
    ws = tmp_path / "etc" / "check_cep" / "tests" / "web01" / "Login"
    ws.mkdir(parents=True)
    layers = cep.resolve_layers(make_config(), str(tmp_path), "web01", "Login", "1")
    assert layers[0].host_path == cep.authoring_workspace_dir(_ctx(tmp_path))


def test_precedence_artifact_over_test_dir_over_derived(tmp_path):
    assert cep.authoring_workspace_dir(
        _ctx(tmp_path, test_artifacts=("/a",), test_dir="/b")) == "/a"
    assert cep.authoring_workspace_dir(_ctx(tmp_path, test_dir="/b/%h/%s")) == "/b/web01/Login"


def test_relative_artifact_resolves_against_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert cep.authoring_workspace_dir(
        _ctx("/omd", test_artifacts=("rel/ws",))) == str(tmp_path / "rel" / "ws")


@pytest.mark.parametrize("artifact,host_level", [
    ("/x/tests/web01/Login", "/x/tests/web01"),
    ("/x/tests/web01", "/x/tests"),          # a host folder: one level above
])
def test_knowledge_host_level_is_parent(tmp_path, artifact, host_level):
    ws = cep.authoring_workspace_dir(_ctx(tmp_path, test_artifacts=(artifact,)))
    assert os.path.dirname(ws) == host_level


# ---------------------------------------------------------------------------
# intent_file_warnings (FR-011)
# ---------------------------------------------------------------------------

def test_no_intent_warning(tmp_path):
    assert cep.intent_file_warnings(str(tmp_path), "Login") == [
        f"WARNING: no intent file in {tmp_path} (expected Login.ai)"]


def test_several_intents_warning(tmp_path):
    (tmp_path / "b.ai").write_text("")
    (tmp_path / "a.ai").write_text("")
    assert cep.intent_file_warnings(str(tmp_path), "Login") == [
        f"WARNING: several intent files in {tmp_path}: a.ai, b.ai — one per service is expected"]


def test_one_intent_no_warning(tmp_path):
    (tmp_path / "Login.ai").write_text("")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "old.ai").write_text("")   # only top level counts
    assert cep.intent_file_warnings(str(tmp_path), "Login") == []


# ---------------------------------------------------------------------------
# knowledge_prepare and the mount (FR-015)
# ---------------------------------------------------------------------------

def test_knowledge_prepare_copies_host_file(tmp_path, monkeypatch):
    monkeypatch.setenv("TMPDIR", str(tmp_path / "t"))
    monkeypatch.setattr(tempfile, "tempdir", None)   # honour TMPDIR again
    (tmp_path / "t").mkdir()
    (tmp_path / "KNOWLEDGE.md").write_bytes(b"- known\n")
    temp, original = cep.knowledge_prepare(str(tmp_path))
    try:
        assert original == b"- known\n"
        assert open(os.path.join(temp, "KNOWLEDGE.md"), "rb").read() == b"- known\n"
        assert os.stat(temp).st_mode & 0o777 == 0o700
        assert os.path.dirname(temp) == str(tmp_path / "t")
    finally:
        shutil.rmtree(temp)


def test_knowledge_prepare_without_host_file(tmp_path):
    temp, original = cep.knowledge_prepare(str(tmp_path))
    try:
        assert original is None
        assert open(os.path.join(temp, "KNOWLEDGE.md"), "rb").read() == b""
    finally:
        shutil.rmtree(temp)


def test_knowledge_prepare_error_removes_temp(tmp_path, monkeypatch):
    tdir = tmp_path / "t"
    tdir.mkdir()
    monkeypatch.setenv("TMPDIR", str(tdir))
    monkeypatch.setattr(tempfile, "tempdir", None)

    def fail(*a, **k):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(cep.os, "chmod", fail)
    with pytest.raises(OSError):
        cep.knowledge_prepare(str(tmp_path))
    assert list(tdir.iterdir()) == []


def _volumes(cmd):
    return [cmd[i + 1] for i, tok in enumerate(cmd) if tok == "--volume"]


def test_authoring_argv_knowledge_mount_and_env(tmp_path):
    ctx = _ctx(tmp_path)
    env = cep.build_env_vars(ctx, "/tmp/kn")
    cmd = cep.build_podman_command(ctx, "podman", env, "/tmp/kn")
    assert "/tmp/kn:/home/pwuser/knowledge:rw,z" in _volumes(cmd)
    assert env["CEP_KNOWLEDGE_FILE"] == "/home/pwuser/knowledge/KNOWLEDGE.md"
    assert "CEP_KNOWLEDGE_FILE" in [cmd[i + 1] for i, t in enumerate(cmd) if t == "--env"]
    i = cmd.index("--workdir")
    assert cmd[i + 1] == "/home/pwuser/tests"


def test_no_knowledge_without_dir(tmp_path):
    for ctx in (_ctx(tmp_path), make_ctx()):
        env = cep.build_env_vars(ctx)
        cmd = cep.build_podman_command(ctx, "podman", env)
        assert "CEP_KNOWLEDGE_FILE" not in env
        assert not any(":/home/pwuser/knowledge:" in v for v in _volumes(cmd))


def test_check_run_has_no_workdir():
    ctx = make_ctx()
    assert "--workdir" not in cep.build_podman_command(ctx, "podman", cep.build_env_vars(ctx))


def test_environ_knowledge_file_is_reserved():
    with pytest.raises(ValueError, match="reserved"):
        cep.parse_environ_arg("CEP_KNOWLEDGE_FILE=x")


# ---------------------------------------------------------------------------
# workspace_snapshot / leftover_entries (FR-022, FR-024)
# ---------------------------------------------------------------------------

def test_allowed_files_and_folders_not_reported():
    after = {"Login.ai", "Login.test.ts", "a.spec.js", "b.test.js", "c.spec.ts",
             "playwright.config.ts", "playwright.config.js", "VERIFICATION.md",
             "README.md", ".env", "assets", "assets/x.png", "functions",
             "functions/f.ts", "variables", "variables/v.ts", "pages", "pages/p.ts"}
    assert cep.leftover_entries(set(), after) == []


def test_new_subtree_reported_once_and_sorted():
    after = {"test-results", "test-results/a", "test-results/a/trace.zip", "probe.js",
             "notes.txt"}
    assert cep.leftover_entries(set(), after) == ["notes.txt", "probe.js", "test-results"]


def test_preexisting_entries_never_reported():
    before = {"probe.js", "old", "old/x"}
    assert cep.leftover_entries(before, before | {"old/y"}) == ["old/y"]


def test_snapshot_does_not_follow_links(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret").write_text("x")
    ws = tmp_path / "ws"
    (ws / "assets").mkdir(parents=True)
    (ws / "assets" / "a.png").write_text("x")
    (ws / "link").symlink_to(outside)
    assert cep.workspace_snapshot(str(ws)) == {"assets", os.path.join("assets", "a.png"), "link"}


# ---------------------------------------------------------------------------
# run_authoring_session: post-processing always runs
# ---------------------------------------------------------------------------

@pytest.fixture
def session(tmp_path, monkeypatch):
    host = tmp_path / "tests" / "web01"
    ws = host / "Login"
    ws.mkdir(parents=True)
    (ws / "Login.ai").write_text("intent")
    (host / "KNOWLEDGE.md").write_text("- old\n")
    results = tmp_path / "res"
    results.mkdir()
    monkeypatch.setattr(cep, "container_cleanup", lambda *a: None)
    ctx = _ctx(tmp_path, test_artifacts=(str(ws),))._replace(result_dir=str(results))

    class Env:
        container_bin = "podman"

    def run(execute):
        monkeypatch.setattr(cep, "execute_container", execute)
        return cep.run_authoring_session(ctx, Env(), str(ws))

    run.ws, run.host, run.results = ws, host, results
    return run


def _session_writes(ws, knowledge=None, leftover="probe.js"):
    def execute(cmd, shell_mode=False, env=None):
        assert shell_mode
        kdir = [v for v in _volumes(cmd) if ":/home/pwuser/knowledge:" in v][0].split(":")[0]
        if knowledge is not None:
            with open(os.path.join(kdir, "KNOWLEDGE.md"), "a") as f:
                f.write(knowledge)
        (ws / leftover).write_text("x")
        (ws / "assets").mkdir(exist_ok=True)
        (ws / "assets" / "shot.png").write_text("x")
        return b"", b"", 7
    return execute


def test_session_syncs_knowledge_and_reports(session, capsys):
    rc = session(_session_writes(session.ws, knowledge="- new\n"))
    assert rc == 3  # the container's 7 is above 3 (spec 034 FR-014)
    assert (session.host / "KNOWLEDGE.md").read_text() == "- old\n- new\n"
    assert not (session.ws / "KNOWLEDGE.md").exists()
    err = capsys.readouterr().err
    assert "WARNING: authoring left unexpected file in workspace: probe.js" in err
    assert "shot.png" not in err


def test_session_reports_after_k5b(session, capsys, monkeypatch):
    monkeypatch.setattr(cep, "knowledge_sync_back", lambda *a: 3)
    assert session(_session_writes(session.ws)) == 3
    assert "unexpected file in workspace: probe.js" in capsys.readouterr().err


def test_session_reports_when_sync_raises(session, capsys, monkeypatch):
    def boom(*a):
        raise RuntimeError("sync broke")

    monkeypatch.setattr(cep, "knowledge_sync_back", boom)
    with pytest.raises(RuntimeError):
        session(_session_writes(session.ws))
    assert "unexpected file in workspace: probe.js" in capsys.readouterr().err


@pytest.mark.parametrize("exc", [KeyboardInterrupt, OSError])
def test_session_syncs_when_container_raises(session, capsys, exc):
    inner = _session_writes(session.ws, knowledge="- before crash\n")

    def execute(*a, **k):
        inner(*a, **k)
        raise exc()

    with pytest.raises(exc):
        session(execute)
    assert "- before crash" in (session.host / "KNOWLEDGE.md").read_text()
    assert "unexpected file in workspace: probe.js" in capsys.readouterr().err


def _session_exits(code):
    def execute(cmd, shell_mode=False, env=None):
        return b"", b"", code
    return execute


@pytest.mark.parametrize("code", [0, 1, 2, 3])
def test_session_passes_0_to_3_unchanged(session, capsys, code):
    """Exit 3 is also cep_authoring's `refused` (spec 034 FR-014)."""
    assert session(_session_exits(code)) == code
    captured = capsys.readouterr()
    assert "authoring session" not in captured.out + captured.err


def test_session_exit_3_with_failed_sync_names_the_sync(session, capsys, monkeypatch):
    def failed_sync(*a):
        print("UNKNOWN - knowledge could be saved nowhere", file=sys.stderr)
        return 3

    monkeypatch.setattr(cep, "knowledge_sync_back", failed_sync)
    assert session(_session_exits(3)) == 3
    assert "knowledge could be saved nowhere" in capsys.readouterr().err


def test_session_interrupted_130_becomes_3(session, capsys):
    assert session(_session_exits(130)) == 3
    captured = capsys.readouterr()
    assert "authoring session interrupted (exit 130)" in captured.out + captured.err


@pytest.mark.parametrize("code", [4, 125, 127])
def test_session_code_above_3_becomes_3(session, capsys, code):
    assert session(_session_exits(code)) == 3
    captured = capsys.readouterr()
    assert f"authoring session ended with exit code {code}" in captured.out + captured.err


def test_session_prepare_failure_is_unknown(session, capsys, monkeypatch):
    def fail(host_level):
        raise OSError(13, "Permission denied")

    monkeypatch.setattr(cep, "knowledge_prepare", fail)
    called = []
    rc = session(lambda *a, **k: called.append(1))
    assert rc == 3 and not called
    assert capsys.readouterr().out.startswith(
        "UNKNOWN - cannot prepare the knowledge copy: [Errno 13] Permission denied")


# ---------------------------------------------------------------------------
# main(): workspace validation and the duplicate run leaves no temp folder
# ---------------------------------------------------------------------------

class _FakeEnv:
    ok = True
    failure = None
    container_bin = "podman"
    has_cgroups2 = False


@pytest.fixture
def main_run(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OMD_ROOT", str(tmp_path))
    tdir = tmp_path / "tmpdir"
    tdir.mkdir()
    monkeypatch.setenv("TMPDIR", str(tdir))
    monkeypatch.setattr(tempfile, "tempdir", None)
    monkeypatch.setattr(cep, "ContainerEnv", _FakeEnv)
    monkeypatch.setattr(cep, "container_cleanup", lambda *a: None)
    calls = []
    monkeypatch.setattr(cep, "execute_container",
                        lambda *a, **k: calls.append(a) or (b"", b"", 0))

    def run(*extra):
        monkeypatch.setattr(sys, "argv", [
            "check_cep", "--host-name", "web01", "--service-description", "Login",
            "--image", "localhost/x:1", "--probe-location", "l", "--authoring",
            "--result-dir", str(tmp_path / "res"), *extra])
        code = cep.main()
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    run.calls, run.tmpdir, run.tmp_path = calls, tdir, tmp_path
    return run


def test_main_missing_workspace(main_run):
    rc, out, _ = main_run()
    ws = main_run.tmp_path / "etc" / "check_cep" / "tests" / "web01" / "Login"
    assert rc == 3
    assert out.strip() == (f"UNKNOWN - --authoring workspace does not exist: {ws} "
                           f"(create the service folder, e.g. mkdir -p {ws}/assets, "
                           f"and put the intent file Login.ai there)")
    assert not main_run.calls


def test_main_intent_warning_and_session(main_run):
    ws = main_run.tmp_path / "etc" / "check_cep" / "tests" / "web01" / "Login"
    ws.mkdir(parents=True)
    rc, _, err = main_run()
    assert rc == 0
    assert f"WARNING: no intent file in {ws} (expected Login.ai)" in err
    assert len(main_run.calls) == 1
    assert list(main_run.tmpdir.iterdir()) == []


def test_main_artifact_and_test_dir(main_run):
    rc, out, _ = main_run("--test-artifact", "/a", "--test-dir", "/b")
    assert rc == 3
    assert out.strip() == "UNKNOWN - --authoring: use either --test-artifact or --test-dir, not both"


def test_main_duplicate_leaves_tmpdir_empty(main_run):
    ws = main_run.tmp_path / "etc" / "check_cep" / "tests" / "web01" / "Login"
    ws.mkdir(parents=True)
    pid = main_run.tmp_path / "var" / "tmp" / "check_cep.web01__Login.pid"
    pid.parent.mkdir(parents=True)
    pid.write_text(str(os.getpid()))
    rc, out, _ = main_run()
    assert rc == 3 and "duplicate" in out
    assert list(main_run.tmpdir.iterdir()) == []
