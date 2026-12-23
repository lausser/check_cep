"""Shared fixtures for check_cep integration tests.

Each test gets isolated test and result directories (via tmp_path).
The container image is taken from the session-scoped cep_image fixture
(defined in tests/conftest.py) or falls back to CEP_IMAGE env var.
"""

import importlib.machinery
import importlib.util
import os
import shutil
import subprocess
import tarfile
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

import pytest

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

CEP_IMAGE = os.environ.get("CEP_IMAGE", "check_cep:test")
CEP_PLUGIN = Path(__file__).parent.parent.parent / "src" / "check_cep"
_FIXTURES_DIR = Path(__file__).parent.parent / "fixtures"

# ---------------------------------------------------------------------------
# AI test-authoring evaluation gate (spec 021, re-keyed by spec 022)
# ---------------------------------------------------------------------------
# The default free model (opencode/big-pickle) is keyless, so the eval can no
# longer be gated on credential presence. It is gated SOLELY on the explicit
# CEP_AI_EVAL=1 opt-in (user decision 2026-07-20). The `authoring_eval` marker
# is for selection convenience only, NOT the gate. A second skipif guards on
# the AI image being present.

CEP_AI_IMAGE = os.environ.get("CEP_AI_IMAGE", "localhost/check_cep:ai-latest")

requires_ai_eval = pytest.mark.skipif(
    os.environ.get("CEP_AI_EVAL") != "1",
    reason="CEP_AI_EVAL=1 not set — live authoring eval is explicit opt-in",
)


def _ai_image_present(image=CEP_AI_IMAGE):
    """True if the AI container image exists locally (podman image inspect)."""
    try:
        proc = subprocess.run(
            ["podman", "image", "exists", image],
            capture_output=True,
            timeout=30,
        )
        return proc.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


requires_ai_image = pytest.mark.skipif(
    not _ai_image_present(),
    reason=f"AI image {CEP_AI_IMAGE!r} not present — build it with `make image-ai`",
)

# Skills benchmark (spec 033): a second, narrower opt-in on top of CEP_AI_EVAL.
# A run id names the result folder (maintainer/benchmarks/authoring/<run-id>/), so
# an accidental `CEP_AI_EVAL=1 pytest` never starts an 18-hour benchmark.
requires_skills_bench = pytest.mark.skipif(
    os.environ.get("CEP_AI_EVAL") != "1" or not os.environ.get("CEP_BENCH_RUN"),
    reason="skills benchmark needs CEP_AI_EVAL=1 and CEP_BENCH_RUN=<run-id>",
)


def pytest_configure(config):
    """Register the authoring_eval marker (selection only, not the gate)."""
    config.addinivalue_line(
        "markers",
        "authoring_eval: gated behavioural eval of the AI test-authoring "
        "workflow (spec 021/022). Gated on CEP_AI_EVAL=1 (explicit opt-in); "
        "use -m 'not authoring_eval' to exclude.",
    )
    config.addinivalue_line(
        "markers",
        "skills_bench: gated before/after benchmark of the project skills "
        "(spec 033). Needs CEP_AI_EVAL=1 and CEP_BENCH_RUN; "
        "use -m 'not skills_bench' to exclude.",
    )

# Spectate mode: run browsers headed so a human can watch the tests.
# Set CEP_SPECTATE=1 to enable.  Injects --headed, slower highlight
# timings, and Playwright slowMo so the spectator's eyes can follow.
_SPECTATE = bool(os.environ.get("CEP_SPECTATE", ""))
_SPECTATE_HIGHLIGHT_MS = os.environ.get("CEP_VISION_HIGHLIGHT_MS", "2000")
_SPECTATE_SLOW_MO = os.environ.get("CEP_SLOW_MO", "400")

# VNC fallback: when CEP_VNC=1 is also set alongside CEP_SPECTATE=1,
# --vnc is injected so the container starts Xtigervnc internally instead
# of forwarding the host display.  Use on Wayland hosts where direct
# display forwarding fails (e.g. Wayland + SELinux).
_VNC = bool(os.environ.get("CEP_VNC", ""))

# ---------------------------------------------------------------------------
# Import derive_testident directly from src/check_cep (single source of truth)
# ---------------------------------------------------------------------------

_loader = importlib.machinery.SourceFileLoader("check_cep_mod", str(CEP_PLUGIN))
_spec = importlib.util.spec_from_file_location("check_cep_mod", str(CEP_PLUGIN), loader=_loader)
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
derive_testident = _mod.derive_testident

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def omd_env(tmp_path):
    """Simulate an OMD site environment for check_cep subprocess calls."""
    return {"OMD_ROOT": str(tmp_path), "OMD_SITE": "testsite"}


@pytest.fixture
def test_env(tmp_path, write_playwright_config):
    """Provide isolated test-input and result directories.

    Returns a dict with:
      test_dir   — dir containing playwright.config.ts + *.test.ts (flat layout)
      result_dir — empty dir for check_cep results

    Uses the shared write_playwright_config fixture from tests/conftest.py
    (single source of truth for playwright.config.ts content).
    """
    test_dir = tmp_path / "test_input"
    result_dir = tmp_path / "results"

    test_dir.mkdir()
    result_dir.mkdir(mode=0o777)

    write_playwright_config(test_dir)

    return {
        "test_dir": test_dir,
        "result_dir": result_dir,
    }


# ---------------------------------------------------------------------------
# Container-owned file cleanup
# ---------------------------------------------------------------------------


def _container_rm(paths):
    """Remove files owned by the container's sub-UID via podman.

    Rootless Podman maps pwuser to a host sub-UID that the host user cannot
    delete.  We re-use the test image as root to rm -rf the offending paths.
    """
    for p in paths:
        p = str(p)
        if not os.path.exists(p):
            continue
        subprocess.run(
            [
                "podman",
                "run",
                "--rm",
                "--user",
                "root",
                "--volume",
                f"{p}:/cleanup:rw,z",
                CEP_IMAGE,
                "bash",
                "-c",
                "rm -rf /cleanup/*",
            ],
            capture_output=True,
            timeout=30,
        )


@pytest.fixture
def container_cleanup():
    """Fixture that cleans up container-owned files after the test.

    Tests register paths via the returned list; teardown deletes them.
    """
    paths = []
    yield paths
    _container_rm(paths)


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------


def run_check_cep(test_dir=None, result_dir=None, extra_args=None, env=None, proc_timeout=180, spectate=None):
    """Run check_cep as a subprocess and return (combined_output, returncode).

    combined_output is stdout + stderr joined for easy assertion.
    proc_timeout is the Python subprocess timeout (should exceed check_cep's
    own --timeout to avoid a race).
    env, if given, is merged on top of the current os.environ.

    When spectate is True, or CEP_SPECTATE is set and spectate is None,
    --headed and slow-motion env vars are injected automatically so the
    spectator can watch the browser on their desktop.
    """
    cmd = [
        "python3",
        str(CEP_PLUGIN),
        "--host-name",
        "testhost",
        "--service-description",
        "pytest_test",
        "--image",
        CEP_IMAGE,
        "--probe-location",
        "local",
        "--test-source",
        "local",
        "--result-dest",
        "local",
    ]
    if test_dir is not None:
        cmd.extend(["--test-dir", str(test_dir)])
    if result_dir is not None:
        cmd.extend(["--result-dir", str(result_dir)])
    if extra_args:
        cmd.extend(extra_args)

    merged_env = {**os.environ}
    if env:
        merged_env.update(env)

    spectate_enabled = bool(merged_env.get("CEP_SPECTATE", "")) if spectate is None else spectate

    if spectate_enabled:
        # Inject --headed unless already present
        if "--headed" not in cmd:
            cmd.append("--headed")
        # VNC fallback (CEP_VNC=1): use Xtigervnc inside container instead of
        # forwarding the host display directly.
        if _VNC and "--vnc" not in cmd:
            cmd.append("--vnc")
        # Bump the container-side Playwright timeout (slowMo + highlights add up)
        if "--timeout" not in cmd:
            cmd.extend(["--timeout", "300"])
        # Slow-motion defaults (overridable via explicit env vars)
        merged_env.setdefault("CEP_VISION_HIGHLIGHT_MS", _SPECTATE_HIGHLIGHT_MS)
        merged_env.setdefault("CEP_SLOW_MO", _SPECTATE_SLOW_MO)
        # More generous proc_timeout — headed + slowMo adds significant time
        proc_timeout = max(proc_timeout, 600)

    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=proc_timeout,
        env=merged_env,
    )
    combined = proc.stdout + proc.stderr
    return combined, proc.returncode


def local_test_dir(tmp_path, fixture_name, write_playwright_config):
    """Copy the entire fixture directory + write playwright.config.ts into a temp dir.

    Returns the Path of the directory containing the files — this is the
    value to pass as test_dir to run_check_cep().

    If the fixture already ships a committed playwright.config.ts, it is
    preserved (self-contained example fixtures).  Otherwise the shared
    config is written so flat fixtures from earlier specs keep working.
    """
    dest = tmp_path / "tests" / fixture_name
    src_dir = _FIXTURES_DIR / fixture_name
    shutil.copytree(src_dir, dest)
    if not (dest / "playwright.config.ts").exists():
        write_playwright_config(dest)
    return dest


def run_check_cep_s3(
    fixture_name,
    omd_env,
    tmp_path,
    cep_image,
    s3_client,
    write_playwright_config,
    extra_args=None,
    proc_timeout=180,
    cleanup_paths=None,
):
    """Run check_cep in S3 mode against the compose S3 service (SeaweedFS).

    Uploads scripts.tgz to cep-tests/{testident}/scripts.tgz,
    then invokes check_cep with --test-source s3 --result-dest s3.

    The full fixture directory tree is staged (copytree) so that example
    fixtures with assets/, pages/, functions/, variables/ subdirectories
    are packaged correctly.  If the fixture ships its own
    playwright.config.ts it is preserved; otherwise the shared config is
    written into the staging root.

    If cleanup_paths (list) is passed, dirs with container-owned files are
    appended so the container_cleanup fixture can remove them at teardown.

    Returns (output, exit_code, resolved_result_dir, report_prefix).
    """
    short = uuid.uuid4().hex[:8]
    hostname = f"testhost-{short}"
    service = f"{fixture_name}-{short}"
    testident = derive_testident(hostname, service)

    # Stage: copy the entire fixture tree into a temp staging dir
    stage = tmp_path / "stage" / fixture_name
    src_dir = _FIXTURES_DIR / fixture_name
    shutil.copytree(src_dir, stage)
    if not (stage / "playwright.config.ts").exists():
        write_playwright_config(stage)

    # Pack as flat tests.tgz (no leading directory)
    tgz_path = tmp_path / "tests.tgz"
    with tarfile.open(str(tgz_path), "w:gz") as tar:
        tar.add(str(stage), arcname=".")

    # Upload to the S3 service — artifact path: /cep-tests/{testident}/tests.tgz
    s3_key = f"{testident}/tests.tgz"
    s3_client.upload_file(str(tgz_path), "cep-tests", s3_key)
    test_artifact = f"/cep-tests/{s3_key}"

    # Prepare host-side dirs
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir(exist_ok=True)
    result_template = str(tmp_path / "results" / "%h" / "%s")

    cmd_extra = [
        "--host-name",
        hostname,
        "--service-description",
        service,
        "--image",
        cep_image,
        "--test-source",
        "s3",
        "--result-dest",
        "s3",
        "--s3-endpoint",
        "http://host.containers.internal:9000",
        "--aws-access-key-id",
        "minioadmin",
        "--aws-secret-access-key",
        "minioadmin",
        "--test-artifact",
        test_artifact,
        "--s3-report-bucket",
        "cep-reports",
        "--s3-report-path",
        "%h/%s",
        "--testscripts-cache",
        str(cache_dir),
        "--result-dir",
        result_template,
    ]
    if extra_args:
        cmd_extra.extend(extra_args)

    # S3 mode does not mount a local test dir; skip --test-dir entirely.
    # Extra args override base args (argparse uses last occurrence for store).
    output, code = run_check_cep(
        test_dir=None,
        result_dir=None,
        extra_args=cmd_extra,
        env=omd_env,
        proc_timeout=proc_timeout,
    )

    resolved_result_dir = tmp_path / "results" / hostname / service
    report_prefix = f"{hostname}/{service}"

    # Register dirs that contain container-owned (sub-UID) files for cleanup
    if cleanup_paths is not None:
        cleanup_paths.append(cache_dir)
        cleanup_paths.append(tmp_path / "results")

    return output, code, resolved_result_dir, report_prefix


def query_loki(host_name: str, service_description: str, timeout: int = 10) -> dict:
    """Poll Loki until a log entry for the given host/service appears.

    Returns the first matching stream value dict.
    Raises TimeoutError if nothing arrives within timeout seconds.
    """
    query = '{job="cep",host_name="' + host_name + '"}'
    encoded = urllib.parse.urlencode({"query": query, "limit": "10"})
    url = f"http://localhost:3100/loki/api/v1/query_range?{encoded}"

    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=3) as resp:
                import json as _json

                data = _json.loads(resp.read())
                streams = data.get("data", {}).get("result", [])
                for stream in streams:
                    labels = stream.get("stream", {})
                    if labels.get("service_description") == service_description:
                        values = stream.get("values", [])
                        if values:
                            return {"labels": labels, "values": values}
        except Exception:
            pass
        time.sleep(1)

    raise TimeoutError(
        f"No Loki log entry for host_name={host_name!r} service_description={service_description!r} within {timeout}s"
    )
