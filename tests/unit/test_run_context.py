"""Unit tests for RunConfig, RunContext, build_env_vars, and build_podman_command."""
import os

import pytest

from conftest import (
    RunConfig,
    RunContext,
    derive_testname,
    derive_testident,
    sanitize_container_name,
    resolve_path_template,
    build_env_vars,
    build_podman_command,
    resolve_report_url,
    make_config,
    make_ctx,
)
from conftest import _cep_mod

resolve_layers = _cep_mod.resolve_layers


# ---------------------------------------------------------------------------
# RunContext construction tests (T016)
# ---------------------------------------------------------------------------

def test_started_str_is_int_of_start_time():
    ctx = make_ctx(start_time=1700000042.9, started_str="1700000042")
    assert ctx.started_str == "1700000042"


def test_timeout_deadline_equals_start_plus_timeout():
    ctx = make_ctx(start_time=1700000000.0, timeout_deadline=1700000090.0,
                   config=make_config(timeout=90))
    assert ctx.timeout_deadline == ctx.start_time + ctx.config.timeout


def test_pid_file_contains_testident():
    ctx = make_ctx(testident="myhost__MyService",
                   pid_file="/tmp/var/tmp/check_cep.myhost__MyService.pid")
    assert ctx.testident in ctx.pid_file


def test_result_dir_template_expansion():
    expanded = resolve_path_template("/omd/var/tmp/check_cep/%h/%s/%t", "h1", "s1", "123")
    assert expanded == "/omd/var/tmp/check_cep/h1/s1/123"


def test_runcontext_is_immutable():
    ctx = make_ctx()
    with pytest.raises(Exception):
        ctx.hostname = "other"  # type: ignore[misc]


def test_runconfig_is_immutable():
    cfg = make_config()
    with pytest.raises(Exception):
        cfg.host_name = "other"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# build_env_vars tests (T017)
# ---------------------------------------------------------------------------

def test_build_env_vars_cep_started_matches_started_str():
    ctx = make_ctx(started_str="1700000042")
    env = build_env_vars(ctx)
    assert env["CEP_STARTED"] == "1700000042"


def test_build_env_vars_hostname_from_ctx():
    ctx = make_ctx(hostname="myhost")
    env = build_env_vars(ctx)
    assert env["NAGIOS_HOSTNAME"] == "myhost"


def test_build_env_vars_debug_flag():
    ctx = make_ctx(config=make_config(debug=True))
    env = build_env_vars(ctx)
    assert env.get("DEBUG") == "1"


def test_build_env_vars_no_debug_by_default():
    ctx = make_ctx()
    env = build_env_vars(ctx)
    assert "DEBUG" not in env


# ---------------------------------------------------------------------------
# resolve_report_url tests (T019)
# ---------------------------------------------------------------------------

def test_resolve_report_url_template_vars():
    ctx = make_ctx(
        hostname="web01",
        servicedescription="Login",
        testident="web01__Login",
        config=make_config(
            report_url="https://reports/%h/%s/%i/%t",
            probe_location="eu-west",
            s3_report_bucket="my-bucket",
        ),
    )
    url = resolve_report_url(ctx, "1700000042")
    assert url == "https://reports/web01/Login/web01__Login/1700000042"


def test_resolve_report_url_probe_and_bucket():
    ctx = make_ctx(
        config=make_config(
            report_url="https://r/%l/%b",
            probe_location="us-east",
            s3_report_bucket="bucket-1",
        ),
    )
    url = resolve_report_url(ctx, "0")
    assert url == "https://r/us-east/bucket-1"


def test_resolve_report_url_empty_bucket():
    ctx = make_ctx(
        config=make_config(
            report_url="https://r/%b/end",
            s3_report_bucket=None,
        ),
    )
    url = resolve_report_url(ctx, "0")
    assert url == "https://r//end"


def test_resolve_report_url_returns_encoded_url():
    """Spec 026: resolve_report_url returns the final, already-encoded URL."""
    ctx = make_ctx(
        hostname="shop & co",
        servicedescription="m5 price",
        config=make_config(report_url="/r/%h/%s/%t/index.html"),
    )
    assert resolve_report_url(ctx, "1700000042") == "/r/shop%20&%20co/m5%20price/1700000042/index.html"


def test_resolve_report_url_query_template():
    ctx = make_ctx(
        hostname="shop & co",
        servicedescription="m5=price",
        config=make_config(report_url="/v/check_cep.cgi?host=%h&service=%s&ts=%t"),
    )
    assert (resolve_report_url(ctx, "1700000042")
            == "/v/check_cep.cgi?host=shop%20%26%20co&service=m5%3Dprice&ts=1700000042")


# ---------------------------------------------------------------------------
# build_env_vars: TEST_ARTIFACT / S3_BUCKET (017-s3-tgz-source, T009)
# ---------------------------------------------------------------------------

def test_build_env_vars_test_artifact_present():
    ctx = make_ctx(config=make_config(test_source="s3",
                                      test_artifacts=("/mybucket/checks/login.tgz",)))
    env = build_env_vars(ctx)
    assert env["TEST_ARTIFACT"] == "/mybucket/checks/login.tgz"


def test_build_env_vars_test_artifact_absent_when_not_set():
    ctx = make_ctx(config=make_config(test_artifacts=()))
    env = build_env_vars(ctx)
    assert "TEST_ARTIFACT" not in env


def test_build_env_vars_s3_bucket_never_present():
    ctx = make_ctx(config=make_config(test_artifacts=("/b/k.tgz",), s3_endpoint="https://s3"))
    env = build_env_vars(ctx)
    assert "S3_BUCKET" not in env


# ---------------------------------------------------------------------------
# build_podman_command: volume mounts (017-s3-tgz-source, T009 / T014)
# ---------------------------------------------------------------------------

def _cmd_volumes(ctx):
    """Return only the --volume values from build_podman_command output."""
    cmd = build_podman_command(ctx, "podman", {})
    volumes = []
    for i, token in enumerate(cmd):
        if token == "--volume" and i + 1 < len(cmd):
            volumes.append(cmd[i + 1])
    return volumes


def test_podman_s3_mounts_testscripts_cache():
    ctx = make_ctx(config=make_config(
        test_source="s3",
        test_artifacts=("/mybucket/checks/login.tgz",),
        testscripts_cache="/omd/var/tmp/tscache",
    ))
    volumes = _cmd_volumes(ctx)
    assert any(":/home/pwuser/testscripts-cache:rw,z" in v for v in volumes)


def test_podman_s3_no_tests_mount():
    ctx = make_ctx(config=make_config(
        test_source="s3",
        test_artifacts=("/mybucket/checks/login.tgz",),
        testscripts_cache="/omd/var/tmp/tscache",
    ))
    volumes = _cmd_volumes(ctx)
    # :/home/pwuser/tests: with colon suffix ensures we don't match testscripts-cache
    assert not any(":/home/pwuser/tests:" in v for v in volumes)


def _local_ctx(tmp_path, **config):
    """A local-source context whose layers are resolved like main() does."""
    cfg = make_config(test_source="local", **config)
    layers = tuple(resolve_layers(cfg, str(tmp_path), "testhost", "TestService", "1"))
    return make_ctx(config=cfg, layers=layers)


def test_podman_local_tgz_mounts_layer(tmp_path):
    (tmp_path / "mytests.tgz").write_bytes(b"")
    volumes = _cmd_volumes(_local_ctx(tmp_path, test_artifacts=(str(tmp_path / "mytests.tgz"),)))
    assert any(v.endswith(":/home/pwuser/layers/01.tgz:ro,z") for v in volumes)
    assert not any("input-artifact" in v for v in volumes)
    assert not any(":/home/pwuser/tests:" in v for v in volumes)


def test_podman_local_dir_mounts_layer(tmp_path):
    (tmp_path / "mytests").mkdir()
    volumes = _cmd_volumes(_local_ctx(tmp_path, test_artifacts=(str(tmp_path / "mytests"),)))
    assert any(v.endswith(":/home/pwuser/layers/01:ro,z") for v in volumes)
    assert not any(":/home/pwuser/tests:" in v for v in volumes)


def test_podman_local_deprecated_test_dir_mounts_layer(tmp_path):
    (tmp_path / "legacy").mkdir()
    volumes = _cmd_volumes(_local_ctx(tmp_path, test_dir=str(tmp_path / "legacy")))
    assert f"{tmp_path / 'legacy'}:/home/pwuser/layers/01:ro,z" in volumes
    assert not any(":/home/pwuser/tests:" in v for v in volumes)


# ---------------------------------------------------------------------------
# site_root (spec 030 FR-001/FR-002, R1)
# ---------------------------------------------------------------------------

def test_site_root_uses_omd_root(monkeypatch):
    monkeypatch.setenv("OMD_ROOT", "/omd/sites/x")
    assert _cep_mod.site_root() == "/omd/sites/x"


def test_site_root_unset_is_cwd(monkeypatch):
    monkeypatch.delenv("OMD_ROOT", raising=False)
    assert _cep_mod.site_root() == "."


def test_site_root_empty_is_cwd(monkeypatch):
    monkeypatch.setenv("OMD_ROOT", "")
    assert _cep_mod.site_root() == "."


# ---------------------------------------------------------------------------
# Defaults with and without OMD_ROOT (spec 030 FR-001/FR-002, contracts/cli-authoring.md)
# ---------------------------------------------------------------------------

_REQUIRED = ["--host-name", "h", "--service-description", "s",
             "--image", "i", "--probe-location", "l"]


@pytest.mark.parametrize("value", [None, ""])
def test_parser_defaults_without_omd_root(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("OMD_ROOT", raising=False)
    else:
        monkeypatch.setenv("OMD_ROOT", value)
    args = _cep_mod.build_argument_parser().parse_args(_REQUIRED)
    assert args.result_dir == "./var/tmp/check_cep/%h/%s"
    assert args.testscripts_cache == "./var/tmp/testscripts_cache"


def test_parser_defaults_inside_omd(monkeypatch):
    monkeypatch.setenv("OMD_ROOT", "/omd/sites/x")
    args = _cep_mod.build_argument_parser().parse_args(_REQUIRED)
    assert args.result_dir == "/omd/sites/x/var/tmp/check_cep/%h/%s"
    assert args.testscripts_cache == "/omd/sites/x/var/tmp/testscripts_cache"


class _FakeContainerEnv:
    ok = True
    failure = None
    container_bin = "podman"
    has_cgroups2 = False


def _main_paths(monkeypatch, cwd, omd_root):
    """Run a check through main() with a fake container; return what it used."""
    import sys
    if omd_root is None:
        monkeypatch.delenv("OMD_ROOT", raising=False)
    else:
        monkeypatch.setenv("OMD_ROOT", omd_root)
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(_cep_mod, "ContainerEnv", _FakeContainerEnv)
    monkeypatch.setattr(_cep_mod, "container_cleanup", lambda *a: None)
    seen = {}

    def fake_build(ctx, *a, **k):
        seen["ctx"] = ctx
        seen["pid_exists"] = os.path.exists(ctx.pid_file)
        return ["podman"]

    monkeypatch.setattr(_cep_mod, "build_podman_command", fake_build)
    monkeypatch.setattr(_cep_mod, "execute_container", lambda *a, **k: (b"", b"", 0))
    monkeypatch.setattr(sys, "argv", ["check_cep", "--host-name", "web01",
                                      "--service-description", "Login",
                                      "--image", "i", "--probe-location", "l"])
    seen["rc"] = _cep_mod.main()
    return seen


def test_check_without_omd_root_uses_cwd(tmp_path, monkeypatch, capsys):
    ws = tmp_path / "etc" / "check_cep" / "tests" / "web01" / "Login"
    ws.mkdir(parents=True)
    seen = _main_paths(monkeypatch, tmp_path, None)
    ctx = seen["ctx"]
    assert ctx.layers[0].host_path == str(ws)
    assert os.path.abspath(ctx.result_dir) == str(tmp_path / "var" / "tmp" / "check_cep" / "web01" / "Login")
    assert ctx.pid_file == "./var/tmp/check_cep.web01__Login.pid"
    assert seen["pid_exists"]
    assert (tmp_path / "var" / "tmp" / "check_cep" / "web01" / "Login").is_dir()
    assert not (tmp_path / "var" / "log").exists()     # log silently skipped


def test_check_without_omd_root_missing_tests(tmp_path, monkeypatch, capsys):
    seen = _main_paths(monkeypatch, tmp_path, None)
    assert seen["rc"] == 3
    out = capsys.readouterr().out
    assert f"test directory ({tmp_path}/etc/check_cep/tests/web01/Login) does not exist" in out


def test_check_inside_omd_paths_unchanged(tmp_path, monkeypatch, capsys):
    site = tmp_path / "site"
    (site / "etc" / "check_cep" / "tests" / "web01" / "Login").mkdir(parents=True)
    seen = _main_paths(monkeypatch, tmp_path, str(site))
    ctx = seen["ctx"]
    assert ctx.omd_root == str(site)
    assert ctx.result_dir == f"{site}/var/tmp/check_cep/web01/Login"
    assert ctx.pid_file == f"{site}/var/tmp/check_cep.web01__Login.pid"
