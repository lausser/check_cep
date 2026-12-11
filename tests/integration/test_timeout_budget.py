"""Spec 031: --timeout limits the whole run (quickstart.md cases 1-5, 7, 8).

Each case writes a small test into a scratch folder and runs the real plugin
against check_cep:test. The wall time of the plugin must stay within
--timeout, the report must be written and no container may be left.
"""
import json
import subprocess
import time

import pytest

from conftest import CEP_IMAGE, run_check_cep

CONFIG = """\
import { defineConfig } from '@playwright/test';
export default defineConfig({
  testDir: '.',
  timeout: %(timeout)d,
  use: { headless: true },
  projects: [{ name: 'chromium', use: { browserName: 'chromium' } }],
});
"""

HANG_ON_MISSING_ELEMENT = """\
import { test } from '@playwright/test';
test('click a missing element', async ({ page }) => {
  await page.setContent('<button>ok</button>');
  await page.locator('#does-not-exist').click({ timeout: 0 });
});
"""

LONG_SETTIMEOUT = """\
import { test } from '@playwright/test';
test('long wait', async () => {
  test.setTimeout(600000);
  await new Promise(() => {});
});
"""

BUSY_LOOP = """\
import { test } from '@playwright/test';
test('busy loop', async () => {
  while (true) {}
});
"""


def make_test(tmp_path, name, source, config_timeout=300000):
    test_dir = tmp_path / "tests" / name
    test_dir.mkdir(parents=True)
    (test_dir / "playwright.config.ts").write_text(CONFIG % {"timeout": config_timeout})
    (test_dir / f"{name}.test.ts").write_text(source)
    return test_dir


def run(tmp_path, omd_env, name, source, timeout, config_timeout=300000, extra=None):
    test_dir = make_test(tmp_path, name, source, config_timeout)
    result_dir = tmp_path / "results"
    start = time.time()
    output, code = run_check_cep(
        test_dir, result_dir,
        extra_args=["--host-name", "testhost", "--service-description", name,
                    "--timeout", str(timeout)] + (extra or []),
        env=omd_env, proc_timeout=timeout + 60)
    return output, code, time.time() - start, result_dir


def containers_left():
    out = subprocess.run(["podman", "ps", "-a", "--format", "{{.Names}}"],
                         capture_output=True, text=True).stdout
    return [n for n in out.split() if "testhost" in n]


@pytest.mark.parametrize("timeout", [10, 30])
def test_hanging_test_ends_within_timeout(tmp_path, omd_env, timeout):
    output, code, wall, result_dir = run(tmp_path, omd_env, "hang", HANG_ON_MISSING_ELEMENT, timeout)
    assert output.startswith("CRITICAL - test hang timed out"), output
    assert code == 2
    assert wall <= timeout, f"took {wall:.1f}s\n{output}"
    assert (result_dir / "steps.json").exists(), "report must still be written"
    assert containers_left() == []


def test_long_set_timeout_does_not_beat_the_budget(tmp_path, omd_env):
    output, code, wall, _ = run(tmp_path, omd_env, "longwait", LONG_SETTIMEOUT, 12)
    assert code == 2 and output.startswith("CRITICAL - "), output
    assert wall <= 12, output


def test_busy_loop_is_stopped(tmp_path, omd_env):
    output, code, wall, _ = run(tmp_path, omd_env, "busy", BUSY_LOOP, 12)
    assert code == 2 and output.startswith("CRITICAL - test busy timed out"), output
    assert wall <= 12, output
    assert containers_left() == []


def test_shorter_config_timeout_still_wins(tmp_path, omd_env):
    output, code, wall, _ = run(tmp_path, omd_env, "short", HANG_ON_MISSING_ELEMENT, 60,
                                config_timeout=3000)
    assert code == 2 and output.startswith("CRITICAL - "), output
    assert wall < 30, f"config timeout 3 s must end the test early, took {wall:.1f}s"


def test_timeout_below_minimum_is_rejected(tmp_path, omd_env):
    output, code, wall, _ = run(tmp_path, omd_env, "tiny", BUSY_LOOP, 4)
    assert code == 3
    assert output.startswith("UNKNOWN - --timeout must be at least 5"), output
    assert wall < 5
    assert containers_left() == []


def test_minimum_timeout_exits_in_time(tmp_path, omd_env):
    output, code, wall, _ = run(tmp_path, omd_env, "five", LONG_SETTIMEOUT, 5)
    assert code in (2, 3), output
    assert wall <= 5, f"took {wall:.1f}s\n{output}"
    assert containers_left() == []


HANG_AFTER_DEBUG_OUTPUT = """\
import { test } from '@playwright/test';
test('hang after a vision call', async ({ page }) => {
  await page.setContent('<button>ok</button>');
  // what check-cep-vision prints on its debug path
  console.log('[CEP' + 'DBG] best=0.93 reason=found');  // split: the code frame must not contain the marker
  await page.locator('#does-not-exist').click({ timeout: 0 });
});
"""

PASSING_WITH_STEPS = """\
import { test } from '@playwright/test';
test('passes', async ({ page }) => {
  await test.step('open_page', async () => { await page.setContent('<p>x</p>'); });
  await test.step('Leave as Auswählen (empty)', async () => { await page.setContent('<p>y</p>'); });
});
"""

MARKERS = ("[CEPDBG]", "CEPPHASE", "PWTIMEOUT_EXCEEDED", "CEPUNKNOWN [[[")


def test_internal_lines_hidden_without_debug_shown_with(tmp_path, omd_env):
    output, code, _, _ = run(tmp_path, omd_env, "dbg", HANG_AFTER_DEBUG_OUTPUT, 12)
    assert code == 2 and output.startswith("CRITICAL - test dbg timed out"), output
    for marker in MARKERS:
        assert marker not in output, f"{marker} leaked:\n{output}"
    # the runner's own message names the file, line and code
    assert "dbg.test.ts" in output and "does-not-exist" in output, output

    (tmp_path / "again").mkdir()
    output, _, _, _ = run(tmp_path / "again", omd_env, "dbg", HANG_AFTER_DEBUG_OUTPUT, 12,
                          extra=["--debug"])
    assert "[CEPDBG] best=0.93" in output and "CEPPHASE [[[test]]]" in output


def test_passing_test_gets_snake_case_labels(tmp_path, omd_env):
    output, code, _, _ = run(tmp_path, omd_env, "labels", PASSING_WITH_STEPS, 60)
    assert code == 0, output
    perf = output.splitlines()[0].split(" | ", 1)[1]
    labels = [item.split("=")[0].strip("'") for item in perf.split(" '")]
    labels = [l.strip("'") for l in labels]
    assert {"open_page", "leave_as_auswaehlen_empty", "test_duration", "run_duration"} <= set(labels), perf
    import re
    assert all(re.match(r"^[a-z0-9_]+$", l) for l in labels), labels
