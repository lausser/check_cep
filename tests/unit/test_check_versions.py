"""scripts/check-versions.py: one Playwright source, VERSION == CEP_VERSION (spec 024 FR-014, R-3),
exact AI and container pins, no git clone, no @playwright/cli (spec 034 FR-008)."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).parent.parent.parent / "scripts" / "check-versions.py"

ENV = "src/container/versions.env"
PKG = "src/container/package.json"
LOCK = "src/container/package-lock.json"
DOCKERFILE = "src/container/Dockerfile"
MAKEFILE = "Makefile"

# Minimal stand-in for the real Dockerfile: only what the guard reads.
_DOCKERFILE = """ARG PLAYWRIGHT_VERSION
FROM mcr.microsoft.com/playwright:v${PLAYWRIGHT_VERSION}-noble AS base
ARG LIGHTPANDA_BROWSER_VERSION=1.0.5
RUN npx playwright install --with-deps chrome
FROM base AS ai
ARG OPENCODE_VERSION=2.4.1
ARG AI_NODE_PACKAGES="@opencode/cli@${OPENCODE_VERSION}"
RUN npm install $AI_NODE_PACKAGES
"""

_PKG_DEPS = {
    "@playwright/test": "1.60.0",
    "check-cep-helpers": "file:./check-cep-helpers",
    "opencv-wasm": "4.3.0-10",
    "pngjs": "7.0.0",
}


def _pkg(**overrides):
    return json.dumps({"dependencies": {**_PKG_DEPS, **overrides}})


def _lock(version):
    return {"name": "x", "lockfileVersion": 3, "packages": {
        "": {"dependencies": {"@playwright/test": version}},
        "node_modules/@playwright/test": {"version": version},
    }}


@pytest.fixture
def tree(tmp_path):
    (tmp_path / "src" / "container").mkdir(parents=True)
    files = {
        ENV: "# comment\nPLAYWRIGHT_VERSION=1.60.0\nPLAYWRIGHT_BASE_DIGEST=sha256:abc\n",
        PKG: _pkg(),
        LOCK: json.dumps(_lock("1.60.0")),
        DOCKERFILE: _DOCKERFILE,
        MAKEFILE: "OPENCODE_VERSION ?= 2.4.1\n",
        "VERSION": "0.23.0\n",
        "src/check_cep": 'import os\nCEP_VERSION = "0.23.0"\n',
    }
    for rel, text in files.items():
        (tmp_path / rel).write_text(text)
    return tmp_path


def _run(root):
    proc = subprocess.run([sys.executable, str(_SCRIPT), "--root", str(root)],
                          capture_output=True, text=True, timeout=30)
    assert "Traceback" not in proc.stderr, proc.stderr
    return proc.returncode, proc.stdout + proc.stderr


def test_consistent(tree):
    assert _run(tree)[0] == 0


def test_real_repository_is_consistent():
    assert _run(_SCRIPT.parent.parent)[0] == 0


def test_range_not_exact(tree):
    (tree / PKG).write_text(_pkg(**{"@playwright/test": "~1.60.0"}))
    rc, out = _run(tree)
    assert rc == 1
    assert f"{PKG}: ~1.60.0" in out
    # @playwright/test has its own, stricter check: reported once, not twice.
    assert len([line for line in out.splitlines() if line.startswith(PKG)]) == 1


def test_package_json_differs(tree):
    (tree / PKG).write_text(_pkg(**{"@playwright/test": "1.59.0"}))
    rc, out = _run(tree)
    assert rc == 1
    line = next(line for line in out.splitlines() if line.startswith(PKG))
    assert "1.59.0" in line and ENV in line and "1.60.0" in line


def test_lockfile_differs(tree):
    (tree / LOCK).write_text(json.dumps(_lock("1.59.0")))
    rc, out = _run(tree)
    assert rc == 1
    assert f"{LOCK}: 1.59.0" in out


def test_version_differs_from_cep_version(tree):
    (tree / "VERSION").write_text("0.24.0\n")
    rc, out = _run(tree)
    assert rc == 1
    assert "src/check_cep" in out and "0.23.0" in out and "0.24.0" in out


def test_all_conflicts_listed(tree):
    (tree / PKG).write_text(_pkg(**{"@playwright/test": "1.59.0"}))
    (tree / LOCK).write_text(json.dumps(_lock("1.58.0")))
    (tree / "VERSION").write_text("0.24.0\n")
    rc, out = _run(tree)
    assert rc == 1
    for rel in (PKG, LOCK, "src/check_cep"):
        assert rel in out


@pytest.mark.parametrize("rel,content", [
    (ENV, "PLAYWRIGHT_BASE_DIGEST=sha256:abc\n"),
    (ENV, None),
    (PKG, None),
    (PKG, "{not json"),
    (PKG, json.dumps({"dependencies": {}})),
    (LOCK, None),
    (LOCK, "{not json"),
    (LOCK, json.dumps({"packages": {}})),
    ("VERSION", None),
    ("VERSION", "\n"),
    ("src/check_cep", None),
    ("src/check_cep", "import os\n"),
    ("src/check_cep", 'CEP_VERSION = "0.23.0"\nCEP_VERSION = "0.23.0"\n'),
    (DOCKERFILE, None),
    (DOCKERFILE, _DOCKERFILE.replace('ARG AI_NODE_PACKAGES=', 'ARG AI_PACKAGES=')),
    (DOCKERFILE, _DOCKERFILE.replace('ARG OPENCODE_VERSION=2.4.1\n', '')),
    (MAKEFILE, None),
    (MAKEFILE, "all:\n"),
])
def test_broken_sources_named(tree, rel, content):
    path = tree / rel
    if content is None:
        path.unlink()
    else:
        path.write_text(content)
    rc, out = _run(tree)
    assert rc == 1
    assert rel in out


# ── spec 034 FR-008: exact pins, no git clone, no @playwright/cli ────────────

def _dockerfile(tree, text):
    (tree / DOCKERFILE).write_text(text)


@pytest.mark.parametrize("packages,shown", [
    ('"@opencode/cli"', "@opencode/cli"),
    ('"@opencode/cli@latest"', "@opencode/cli@latest"),
    ('"@opencode/cli@^2.4.1"', "@opencode/cli@^2.4.1"),
    ('"@opencode/cli@${OPENCODE_VERSION} typescript"', "typescript"),
    ('"@opencode/cli@${NOT_DECLARED}"', "@opencode/cli@${NOT_DECLARED}"),
    ('@opencode/cli@2.4', "@opencode/cli@2.4"),
])
def test_ai_package_without_exact_version(tree, packages, shown):
    _dockerfile(tree, _DOCKERFILE.replace('"@opencode/cli@${OPENCODE_VERSION}"', packages))
    rc, out = _run(tree)
    assert rc == 1
    assert f"{DOCKERFILE}: AI_NODE_PACKAGES {shown} (expected an exact @X.Y.Z version)" in out


def test_ai_package_version_resolved_from_arg(tree):
    _dockerfile(tree, _DOCKERFILE.replace("ARG OPENCODE_VERSION=2.4.1", "ARG OPENCODE_VERSION=latest"))
    (tree / MAKEFILE).write_text("OPENCODE_VERSION ?= latest\n")
    rc, out = _run(tree)
    assert rc == 1
    assert f"{DOCKERFILE}: AI_NODE_PACKAGES @opencode/cli@latest (expected an exact @X.Y.Z version)" in out


def test_git_clone_named_with_line(tree):
    _dockerfile(tree, _DOCKERFILE + "# a git clone in a comment does not count\n"
                "RUN apt-get install -y git && \\\n    git clone --depth 1 https://example.invalid/x.git /tmp/x\n")
    rc, out = _run(tree)
    assert rc == 1
    clones = [line for line in out.splitlines() if "git clone" in line]
    assert clones == [f"{DOCKERFILE}: git clone on line 11 "
                      "(expected no git clone, components come from pinned packages)"]


@pytest.mark.parametrize("value", ["^7.0.0", "~7.0.0", ">=7.0.0", "7.x", "*", "latest", "7"])
def test_container_dependency_range(tree, value):
    (tree / PKG).write_text(_pkg(pngjs=value))
    rc, out = _run(tree)
    assert rc == 1
    assert f"{PKG}: pngjs {value} (expected an exact version or file:)" in out


@pytest.mark.parametrize("value", ["4.3.0-10", "1.2.3-rc.1", "file:./check-cep-vision"])
def test_container_dependency_exact_forms_accepted(tree, value):
    (tree / PKG).write_text(_pkg(**{"opencv-wasm": value}))
    assert _run(tree) == (0, "")


@pytest.mark.parametrize("spec", ["@playwright/cli", "@playwright/cli@0.1.26"])
def test_playwright_cli_package_refused(tree, spec):
    _dockerfile(tree, _DOCKERFILE.replace('${OPENCODE_VERSION}"', '${OPENCODE_VERSION} ' + spec + '"'))
    rc, out = _run(tree)
    assert rc == 1
    lines = [line for line in out.splitlines() if "@playwright/cli" in line]
    assert lines == [f"{DOCKERFILE}: AI_NODE_PACKAGES {spec} "
                     "(expected none, the CLI comes from the image's Playwright)"]


def test_opencode_version_drift(tree):
    _dockerfile(tree, _DOCKERFILE.replace("ARG OPENCODE_VERSION=2.4.1", "ARG OPENCODE_VERSION=2.5.0"))
    rc, out = _run(tree)
    assert rc == 1
    assert f"{MAKEFILE}: OPENCODE_VERSION 2.4.1 (expected 2.5.0 from {DOCKERFILE})" in out


def test_new_conflicts_all_listed(tree):
    _dockerfile(tree, _DOCKERFILE.replace('"@opencode/cli@${OPENCODE_VERSION}"',
                                          '"@opencode/cli@${OPENCODE_VERSION} @playwright/cli"')
                + "RUN git clone https://example.invalid/x.git\n")
    (tree / PKG).write_text(_pkg(pngjs="^7.0.0"))
    (tree / MAKEFILE).write_text("OPENCODE_VERSION ?= 2.3.0\n")
    rc, out = _run(tree)
    assert rc == 1
    assert len(out.splitlines()) == 4, out


def test_ai_packages_over_continued_lines_all_checked(tree):
    # Docker joins `\`-continued lines; a package on a later line is checked too.
    _dockerfile(tree, _DOCKERFILE.replace(
        '"@opencode/cli@${OPENCODE_VERSION}"', '"@opencode/cli@${OPENCODE_VERSION} \\\n    typescript"'))
    rc, out = _run(tree)
    assert rc == 1
    assert f"{DOCKERFILE}: AI_NODE_PACKAGES typescript (expected an exact @X.Y.Z version)" in out


def test_ai_packages_over_continued_lines_pinned_pass(tree):
    _dockerfile(tree, _DOCKERFILE.replace(
        '"@opencode/cli@${OPENCODE_VERSION}"', '"@opencode/cli@${OPENCODE_VERSION} \\\n    typescript@5.9.3"'))
    assert _run(tree) == (0, "")


@pytest.mark.parametrize("spec", ["chrome-devtools-mcp", "chrome-devtools-mcp@1.5.0"])
def test_chrome_devtools_mcp_refused(tree, spec):
    # Spec 034 FR-022: exploration uses playwright cli only.
    _dockerfile(tree, _DOCKERFILE.replace('${OPENCODE_VERSION}"', '${OPENCODE_VERSION} ' + spec + '"'))
    rc, out = _run(tree)
    assert rc == 1
    lines = [line for line in out.splitlines() if "chrome-devtools-mcp" in line]
    assert lines == [f"{DOCKERFILE}: AI_NODE_PACKAGES {spec} "
                     "(expected none, exploration uses playwright cli)"]


@pytest.mark.parametrize("line", [
    "RUN npx playwright install --with-deps msedge chrome",
    "RUN npx playwright install msedge",
    "RUN npx playwright install --with-deps chrome msedge-beta",
])
def test_msedge_install_refused_with_line(tree, line):
    # Spec 034 FR-025: Edge is not shipped.
    _dockerfile(tree, _DOCKERFILE.replace("RUN npx playwright install --with-deps chrome", line))
    rc, out = _run(tree)
    assert rc == 1
    assert out.splitlines() == [f"{DOCKERFILE}: playwright install msedge on line 4 "
                                "(expected none, Edge is not shipped)"]


def test_msedge_outside_install_line_is_fine(tree):
    _dockerfile(tree, _DOCKERFILE + "# msedge was removed in spec 034\n")
    assert _run(tree) == (0, "")
