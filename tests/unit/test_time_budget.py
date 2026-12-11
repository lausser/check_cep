"""Spec 031 US1: --timeout is the budget of the whole run.

data-model.md TimeBudget, contracts/container-io.md.
"""
import pytest

from conftest import _cep_mod as cep, make_config, make_ctx


@pytest.mark.parametrize("n,pwtimeout,podman", [
    (60, 50, 58),
    (30, 20, 28),
    (15, 10, 13),
    (10, 6, 8),
    (5, 3, 3),
])
def test_time_budget(n, pwtimeout, podman):
    assert cep.time_budget(n) == (pwtimeout, podman)


def test_reserve_is_capped_at_ten_seconds():
    assert cep.time_budget(600)[0] == 590


def test_env_gets_test_budget():
    ctx = make_ctx(config=make_config(timeout=60))
    assert cep.build_env_vars(ctx)["PWTIMEOUT"] == "50"


@pytest.mark.parametrize("mode", ["shell", "authoring"])
def test_interactive_modes_keep_full_timeout_and_no_podman_timeout(mode):
    ctx = make_ctx(config=make_config(timeout=1, **{mode: True}))
    assert cep.build_env_vars(ctx)["PWTIMEOUT"] == "1"
    cmd = cep.build_podman_command(ctx, "podman", cep.build_env_vars(ctx))
    assert "--timeout" not in cmd


def test_check_run_adds_podman_timeout():
    ctx = make_ctx(config=make_config(timeout=60))
    cmd = cep.build_podman_command(ctx, "podman", cep.build_env_vars(ctx))
    assert cmd[cmd.index("--timeout") + 1] == "58"


def _main(monkeypatch, argv):
    monkeypatch.setattr(cep.sys, "argv", ["check_cep"] + argv)
    calls = []
    monkeypatch.setattr(cep, "ContainerEnv",
                        lambda: calls.append("container") or type("E", (), {"ok": False, "failure": "stop"})())
    return calls


BASE = ["--host-name", "h", "--service-description", "s", "--image", "x",
        "--probe-location", "p"]


def test_timeout_below_minimum_is_unknown_before_any_container(monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("OMD_ROOT", str(tmp_path))
    calls = _main(monkeypatch, BASE + ["--timeout", "4"])
    assert cep.main() == 3
    assert "UNKNOWN - --timeout must be at least 5" in capsys.readouterr().out
    assert calls == []


@pytest.mark.parametrize("flag", ["--shell", "--authoring"])
def test_timeout_minimum_not_enforced_for_interactive_modes(monkeypatch, capsys, tmp_path, flag):
    monkeypatch.setenv("OMD_ROOT", str(tmp_path))
    calls = _main(monkeypatch, BASE + ["--timeout", "1", flag])
    cep.main()
    assert calls == ["container"]
    assert "must be at least" not in capsys.readouterr().out
