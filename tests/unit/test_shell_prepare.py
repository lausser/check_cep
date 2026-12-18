"""--shell builds the check root before the prompt (spec 023 US6, FR-032)."""
import importlib.util
from pathlib import Path

from conftest import _cep_mod as cep, make_config, make_ctx

_RUN_PY = Path(__file__).parent.parent.parent / "src" / "container" / "image" / "run.py"


def _argv(ctx):
    return cep.build_podman_command(ctx, "podman", cep.build_env_vars(ctx))


def test_shell_prepares_tree_then_execs_bash():
    layer = cep.Layer(1, "/abs/a", "directory", "/home/pwuser/layers/01")
    ctx = make_ctx(config=make_config(shell=True), layers=(layer,))
    argv = _argv(ctx)
    assert argv[-5:] == ["--entrypoint", "bash", ctx.config.image, "-c",
                         "python3 /home/pwuser/run.py --prepare-only && exec bash -i"]
    assert "--tty" in argv and "--interactive" in argv
    assert "/abs/a:/home/pwuser/layers/01:ro,z" in argv


def test_authoring_shell_preselects_model_then_execs_bash(tmp_path):
    """No check-root build; cep_model env makes OPENCODE_MODEL the default, never fails the shell."""
    ctx = make_ctx(omd_root=str(tmp_path), config=make_config(shell=True, authoring=True))
    argv = _argv(ctx)
    assert argv[-5:-1] == ["--entrypoint", "bash", ctx.config.image, "-c"]
    assert argv[-1] == cep.AUTHORING_SHELL_START
    assert "--prepare-only" not in " ".join(argv)
    assert any(tok.endswith(":/home/pwuser/tests:rw,z") for tok in argv)


def test_scheduled_run_has_no_entrypoint():
    argv = _argv(make_ctx())
    assert argv[-1] == make_ctx().config.image
    assert "--entrypoint" not in argv


def test_run_py_parses_prepare_only():
    spec = importlib.util.spec_from_file_location("run_mod_shell", str(_RUN_PY))
    run = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(run)
    assert run.parse_run_args(["--prepare-only"]).prepare_only is True


def _start(env, path_dirs):
    import subprocess
    script = cep.AUTHORING_SHELL_START.replace("exec bash -i", 'echo "CONTENT=${OPENCODE_CONFIG_CONTENT-unset}"')
    return subprocess.run(["bash", "-c", script], capture_output=True, text=True, timeout=30,
                          env=dict(env, PATH=":".join(path_dirs + ["/usr/bin", "/bin"])))


def test_authoring_start_without_cep_model_in_image(tmp_path):
    """Older image: no 'command not found', a note when a model was chosen, shell still starts."""
    proc = _start({"OPENCODE_MODEL": "in-house/x"}, [])
    assert proc.returncode == 0 and proc.stdout == "CONTENT=unset\n"
    assert proc.stderr == "check_cep: warning: this image has no cep_model; OPENCODE_MODEL is not preselected\n"
    proc = _start({}, [])
    assert (proc.returncode, proc.stdout, proc.stderr) == (0, "CONTENT=unset\n", "")


def test_authoring_start_with_cep_model_exports_default(tmp_path):
    (tmp_path / "cep_model").write_text("#!/bin/sh\necho \"export OPENCODE_CONFIG_CONTENT='{\\\"model\\\":\\\"$OPENCODE_MODEL\\\"}'\"\n")
    (tmp_path / "cep_model").chmod(0o755)
    proc = _start({"OPENCODE_MODEL": "in-house/x"}, [str(tmp_path)])
    assert proc.stdout == 'CONTENT={"model":"in-house/x"}\n', proc.stderr


# --vnc with a shell entry point (authoring or debug shell): run.py's main()
# never runs there, so the shell start must serve the VNC display itself.

def test_authoring_vnc_shell_starts_display_first(tmp_path):
    ctx = make_ctx(omd_root=str(tmp_path), config=make_config(shell=True, authoring=True, vnc=True))
    script = _argv(ctx)[-1]
    assert script == cep.VNC_DISPLAY_START + cep.AUTHORING_SHELL_START


def test_debug_vnc_shell_starts_display_first():
    ctx = make_ctx(config=make_config(shell=True, vnc=True))
    script = _argv(ctx)[-1]
    assert script == cep.VNC_DISPLAY_START + "python3 /home/pwuser/run.py --prepare-only && exec bash -i"


def test_headed_shells_without_vnc_start_no_display(tmp_path):
    for cfg in (dict(shell=True, authoring=True, headed=True), dict(shell=True, headed=True)):
        ctx = make_ctx(omd_root=str(tmp_path), config=make_config(**cfg))
        assert "start_virtual_display" not in _argv(ctx)[-1]


def test_vnc_display_start_runs_run_py_and_exports_display(tmp_path):
    """The prefix calls run.start_virtual_display() from /home/pwuser, keeps the cwd, exports DISPLAY=:1."""
    import subprocess
    (tmp_path / "python3").write_text('#!/bin/sh\necho "PY cwd=$(pwd) args=$*"\n')
    (tmp_path / "python3").chmod(0o755)
    home = tmp_path / "home"
    home.mkdir()
    work = tmp_path / "work"
    work.mkdir()
    script = cep.VNC_DISPLAY_START.replace("/home/pwuser", str(home)) + 'echo "DISPLAY=$DISPLAY cwd=$(pwd)"'
    proc = subprocess.run(["bash", "-c", script], capture_output=True, text=True, timeout=30, cwd=work,
                          env={"PATH": f"{tmp_path}:/usr/bin:/bin"})
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines() == [
        f"PY cwd={home} args=-c import run; run.start_virtual_display()",
        f"DISPLAY=:1 cwd={work}",
    ]
