"""scripts/teaser/check_teaser.py: the gates of the monitoring teaser (spec 027)."""
import importlib.util
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).parent.parent.parent / "scripts" / "teaser" / "check_teaser.py"
_spec = importlib.util.spec_from_file_location("check_teaser", _SCRIPT)
ct = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ct)

GOOD_TEST = """import { test, expect } from '@playwright/test';
import { vision } from 'check-cep-vision';

const card = { region: { x: 1, y: 2, width: 3, height: 4 } };

test('operator signs in', async ({ page }) => {
  await page.goto('http://cloudops-portal:8080/login.html');
  await vision.typeByImage(page, 'a.png', 'operator', card);
  await vision.clickByImage(page, 'b.png', card);
  await expect(page.locator('#result')).toContainText('Signed in');
});
"""


def _write(tmp_path, text, name="x.test.ts"):
    p = tmp_path / name
    p.write_text(text)
    return p


# ---------------------------------------------------------------- glimpse

def test_glimpse_prints_test_range_with_file_line_numbers(tmp_path, capsys):
    f = _write(tmp_path, GOOD_TEST)
    assert ct.main(["glimpse", str(f)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "6\ttest('operator signs in', async ({ page }) => {"
    assert lines[-1] == "11\t});"
    assert len(lines) == 6


def test_glimpse_accepts_exactly_14_lines(tmp_path):
    body = "\n".join(f"  // pad {i}" for i in range(14 - 6))
    text = GOOD_TEST.replace("  await page.goto", body + "\n  await page.goto")
    f = _write(tmp_path, text)
    assert ct.main(["glimpse", str(f)]) == 0


def test_glimpse_rejects_15_lines(tmp_path, capsys):
    body = "\n".join(f"  // pad {i}" for i in range(15 - 6))
    text = GOOD_TEST.replace("  await page.goto", body + "\n  await page.goto")
    f = _write(tmp_path, text)
    assert ct.main(["glimpse", str(f)]) == 1
    assert "15" in capsys.readouterr().err


@pytest.mark.parametrize("missing", ["goto", "typeByImage", "clickByImage", "toContainText"])
def test_glimpse_requires_every_step(tmp_path, missing):
    text = GOOD_TEST.replace(missing, "noop")
    f = _write(tmp_path, text)
    assert ct.main(["glimpse", str(f)]) == 1


def test_glimpse_accepts_fill_instead_of_typebyimage(tmp_path):
    text = GOOD_TEST.replace("vision.typeByImage(page, 'a.png', 'operator', card)", "page.fill('#u', 'operator')")
    f = _write(tmp_path, text)
    assert ct.main(["glimpse", str(f)]) == 0


def test_glimpse_without_test_call_fails(tmp_path):
    f = _write(tmp_path, "const x = 1;\n")
    assert ct.main(["glimpse", str(f)]) == 1


# ------------------------------------------------------------------ texts

def _texts(tmp_path, content, *extra):
    d = tmp_path / "texts"
    d.mkdir(exist_ok=True)
    (d / "services-1.txt").write_text(content)
    return ct.main(["texts", str(d), *extra])


def test_texts_clean_dir_passes(tmp_path):
    assert _texts(tmp_path, "E2E_Login CRITICAL at 127.0.0.1") == 0


def test_texts_email_is_a_hit(tmp_path, capsys):
    assert _texts(tmp_path, "contact: someone@example.org") == 1
    assert "services-1.txt" in capsys.readouterr().out


def test_texts_loopback_range_allowed(tmp_path):
    assert _texts(tmp_path, "127.0.0.1 127.255.0.3") == 0


def test_texts_other_private_address_is_a_hit_without_allow(tmp_path):
    assert _texts(tmp_path, "10.0.1.166") == 1


def test_texts_allowed_rfc1918_passes_but_other_one_hits(tmp_path):
    assert _texts(tmp_path, "10.88.0.5", "--allow-ip", "10.88.0.5") == 0
    assert _texts(tmp_path, "10.88.0.6", "--allow-ip", "10.88.0.5") == 1


def test_texts_allow_ip_public_address_refused(tmp_path, capsys):
    assert _texts(tmp_path, "8.8.8.8", "--allow-ip", "8.8.8.8") == 1
    assert "8.8.8.8" in capsys.readouterr().err


def test_texts_deny_word_case_insensitive(tmp_path):
    assert _texts(tmp_path, "Welcome to MyHost.Example", "--deny", "myhost.example") == 1
    assert _texts(tmp_path, "nothing here", "--deny", "myhost.example") == 0


def test_texts_empty_deny_word_ignored(tmp_path):
    assert _texts(tmp_path, "anything", "--deny", "") == 0


# -------------------------------------------------------------------- gif

def _gif(tmp_path, size):
    p = tmp_path / "t.gif"
    p.write_bytes(b"\0" * size)
    return p


@pytest.fixture
def probe(monkeypatch):
    def set_(duration, width):
        monkeypatch.setattr(ct, "probe_gif", lambda path: (duration, width))
    return set_


def test_gif_limits_at_boundary_pass(tmp_path, probe):
    probe(60.0, 830)
    assert ct.main(["gif", str(_gif(tmp_path, 5_000_000))]) == 0


def test_gif_duration_over_limit_fails(tmp_path, probe):
    probe(60.01, 800)
    assert ct.main(["gif", str(_gif(tmp_path, 1000))]) == 1


def test_gif_width_over_limit_fails(tmp_path, probe):
    probe(40.0, 831)
    assert ct.main(["gif", str(_gif(tmp_path, 1000))]) == 1


def test_gif_size_over_limit_fails(tmp_path, probe):
    probe(40.0, 800)
    assert ct.main(["gif", str(_gif(tmp_path, 5_000_001))]) == 1


def test_gif_missing_file_fails(tmp_path, probe):
    probe(1.0, 1)
    assert ct.main(["gif", str(tmp_path / "nope.gif")]) == 1
