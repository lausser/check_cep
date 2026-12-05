"""CgroupPoller behaviour with and without the io controller."""
import pytest

from conftest import _cep_mod as cep


def _poller(tmp_path, controllers):
    (tmp_path / "cgroup.controllers").write_text(controllers + "\n")
    (tmp_path / "memory.current").write_text("100\n")
    (tmp_path / "memory.peak").write_text("200\n")
    (tmp_path / "cpu.stat").write_text("usage_usec 1000000\n")
    (tmp_path / "memory.events").write_text("oom_kill 0\n")
    poller = cep.CgroupPoller("x", 1)
    poller._scope_path = str(tmp_path)
    return poller


def test_undelegated_io_controller_is_not_a_failure(tmp_path):
    poller = _poller(tmp_path, "cpu memory pids")
    poller._poll_once()
    metrics = poller.get_metrics()
    assert metrics["collection_failed"] is False
    assert metrics["collection_errors"] == []
    assert metrics["io_bytes_read"] is None
    assert metrics["io_bytes_write"] is None
    assert metrics["memory_peak"] == 200


def test_missing_io_stat_despite_io_controller_is_a_failure(tmp_path):
    poller = _poller(tmp_path, "cpu io memory pids")
    poller._poll_once()
    assert poller.get_metrics()["collection_failed"] is True


def test_io_stat_is_summed_over_devices(tmp_path):
    poller = _poller(tmp_path, "cpu io memory pids")
    (tmp_path / "io.stat").write_text("8:0 rbytes=1 wbytes=2\n8:16 rbytes=3 wbytes=4\n")
    poller._poll_once()
    metrics = poller.get_metrics()
    assert (metrics["io_bytes_read"], metrics["io_bytes_write"]) == (4, 6)
    assert metrics["collection_failed"] is False
