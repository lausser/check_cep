"""AI image surface (spec 034 FR-019a, FR-022 – FR-024, contracts/authoring-browser.md).

Exploration has one tool, `playwright-cli`: a shim for the image's own
Playwright, configured for the browser the check runs on (Chromium headless
shell headless, Chromium `chrome.real` headed, 1280x720). chrome-devtools-mcp
and its launcher are gone. Every command the project skills and the
orchestrator name must exist in the image's CLIs (research.md R12).

Needs the AI image (`make image-ai`); no network, no model.
"""
import json
import re
import shlex
import subprocess
from pathlib import Path

import pytest

from conftest import CEP_AI_IMAGE, requires_ai_image

pytestmark = requires_ai_image

_REPO = Path(__file__).parent.parent.parent
_SKILLS = ("cep-test-authoring", "check-cep-vision", "sakuli-migration")
_PLAYWRIGHT_VERSION = re.search(
    r"^PLAYWRIGHT_VERSION=(\S+)$",
    (_REPO / "src" / "container" / "versions.env").read_text(), re.MULTILINE).group(1)

# The orchestrator (cep_authoring) and cep_model call these; never empty.
_FIXED_OPENCODE_SURFACE = (
    ("run", "-m"), ("run", "--agent"), ("models", "--standalone"),
    ("debug config", "--standalone"),
)

# contracts/authoring-browser.md §2
_CLI_CONFIG = {"browser": {"browserName": "chromium", "launchOptions": {},
                           "contextOptions": {"viewport": {"width": 1280, "height": 720}}}}

# A page served over HTTP: playwright-cli blocks file: URLs.
_SERVE = ("mkdir -p /tmp/site && echo '<title>surface</title><h1>Surface</h1>' > /tmp/site/index.html && "
          "(cd /tmp/site && python3 -m http.server 8765 >/dev/null 2>&1 &) && sleep 1")
_URL = "http://127.0.0.1:8765/index.html"
_BROWSER_PATHS = "ps -eo args | grep -o '^/ms-playwright/[^ ]*\\|^/opt/[^ ]*' | sort -u"


def _ai(script, timeout=180, env=None):
    """Run a bash script as pwuser in the AI image; return (rc, stdout+stderr)."""
    env_args = [arg for key, value in (env or {}).items() for arg in ("-e", f"{key}={value}")]
    proc = subprocess.run(
        ["podman", "run", "--rm", "--network", "none", *env_args, "--entrypoint", "bash",
         CEP_AI_IMAGE, "-lc", script],
        capture_output=True, text=True, timeout=timeout)
    return proc.returncode, proc.stdout + proc.stderr


def _skill_texts():
    for name in _SKILLS:
        for path in sorted((_REPO / ".agents" / "skills" / name).rglob("*.md")):
            yield path, path.read_text(encoding="utf-8")


def _named_commands(tool):
    """`tool <sub> [--opt]` spans in the project skills -> {(sub, opt-or-None)}."""
    found = set()
    pattern = re.compile(r"`" + re.escape(tool) + r" ([a-z][a-z-]*)(?: [^`]*?)?(?: (--[a-z][a-z-]*))?[^`]*`")
    for _, text in _skill_texts():
        for match in pattern.finditer(text):
            found.add((match.group(1), match.group(2)))
    return found


def test_playwright_cli_is_the_shim_of_the_image_playwright():
    rc, out = _ai("readlink -f \"$(command -v playwright-cli)\"; cat \"$(command -v playwright-cli)\"; "
                  "playwright-cli --version; playwright-cli install --skills=agents -g >/dev/null && echo SKILLS-OK")
    assert rc == 0, out
    assert "/home/pwuser/.local/bin/playwright-cli" in out
    assert "/home/pwuser/node_modules/.bin/playwright cli" in out
    assert f"Version {_PLAYWRIGHT_VERSION}" in out
    assert "SKILLS-OK" in out


def test_one_playwright_core_and_no_removed_tools():
    rc, out = _ai("cd /home/pwuser && npm ls playwright-core --all --parseable 2>/dev/null | "
                  "xargs -I{} node -p 'require(\"{}/package.json\").version' | sort -u; echo ---; "
                  "ls node_modules/@playwright; ls -d node_modules/chrome-devtools-mcp "
                  "node_modules/.bin/chrome-devtools-mcp .local/bin/cep-cdp-mcp 2>&1 | grep -v 'No such' ; echo END")
    assert rc == 0, out
    versions, rest = out.split("---", 1)
    assert versions.split() == [_PLAYWRIGHT_VERSION], out
    assert "cli" not in rest.split("END")[0].split(), out
    assert "chrome-devtools-mcp" not in rest and "cep-cdp-mcp" not in rest, out


def test_opencode_config_has_no_mcp_server():
    rc, out = _ai("opencode debug config --standalone 2>/dev/null")
    assert rc == 0, out
    documents = [doc for doc in json.loads(out[out.index("["):]) if doc.get("type") == "document"]
    assert documents, out
    for doc in documents:
        servers = (doc.get("info") or {}).get("mcp", {}).get("servers", {})
        assert servers == {}, f"{doc['path']}: MCP servers {sorted(servers)}"
    assert "chrome-devtools" not in out


def test_cli_config_and_environment():
    rc, out = _ai("stat -c %U /home/pwuser/.playwright/cli.config.json; "
                  "cat /home/pwuser/.playwright/cli.config.json; echo; echo ---; env | grep '^PLAYWRIGHT_MCP_' | sort")
    assert rc == 0, out
    owner, config, env = out.split("\n", 1)[0], out.split("\n", 1)[1].split("---")[0], out.split("---")[1]
    assert owner == "pwuser"
    assert json.loads(config) == _CLI_CONFIG
    assert "PLAYWRIGHT_MCP_OUTPUT_DIR=/home/pwuser/scratch/.playwright-cli" in env
    assert "PLAYWRIGHT_MCP_BROWSER" not in env


def test_headless_exploration_uses_the_headless_shell():
    # Started from the workspace directory, as cep_authoring does.
    rc, out = _ai(f"{_SERVE}; cd /home/pwuser/tests 2>/dev/null || cd /tmp; "
                  f"playwright-cli open {_URL} >/dev/null && playwright-cli snapshot | grep -c Surface; "
                  f"playwright-cli --raw eval '() => innerWidth + \"x\" + innerHeight'; {_BROWSER_PATHS}; "
                  "playwright-cli close >/dev/null; playwright-cli list")
    assert rc == 0, out
    assert '"1280x720"' in out
    assert re.search(r"/ms-playwright/chromium_headless_shell-\d+/\S*chrome-headless-shell", out), out
    assert "/opt/google" not in out and "chrome.real" not in out, out
    assert "(no browsers)" in out, out


def test_headed_exploration_uses_chromium_not_chrome():
    rc, out = _ai(f"{_SERVE}; Xvfb :9 -screen 0 1920x1080x24 >/dev/null 2>&1 & sleep 1; export DISPLAY=:9; "
                  f"playwright-cli open {_URL} >/dev/null && "
                  f"playwright-cli --raw eval '() => innerWidth + \"x\" + innerHeight'; {_BROWSER_PATHS}; "
                  "playwright-cli close >/dev/null; playwright-cli list",
                  env={"HEADED": "1", "PLAYWRIGHT_MCP_HEADLESS": "false"})
    assert rc == 0, out
    assert '"1280x720"' in out
    assert re.search(r"/ms-playwright/chromium-\d+/\S*chrome\.real", out), out
    assert "/opt/google" not in out and "headless_shell" not in out, out
    assert "(no browsers)" in out, out


def test_skills_name_no_chrome_devtools():
    named = [f"{path.relative_to(_REPO)}" for path, text in _skill_texts()
             if re.search(r"chrome-devtools|devtools mcp", text, re.IGNORECASE)]
    assert named == []


def test_named_cli_surface_exists():
    playwright = _named_commands("playwright-cli")
    opencode = _named_commands("opencode") | set(_FIXED_OPENCODE_SURFACE)
    if not playwright:
        print("no `playwright-cli <sub>` named in the project skills")
    checks = [("playwright-cli", sub, opt) for sub, opt in sorted(playwright, key=str)]
    checks += [("opencode", sub, opt) for sub, opt in sorted(opencode, key=str)]
    script = "; ".join(
        f"echo '=== {tool} {sub}'; {tool} {sub} --help 2>&1" for tool, sub, _ in checks)
    rc, out = _ai(script)
    sections = dict(re.findall(r"=== (\S+ [^\n]+)\n(.*?)(?=\n=== |\Z)", out, re.DOTALL))
    missing = []
    for tool, sub, opt in checks:
        text = sections.get(f"{tool} {sub}", "")
        known = (f"{tool} {sub}" in text.lower() or f"usage: {tool} {sub}" in text.lower()
                 or (tool == "playwright-cli" and f"playwright-cli {sub}" in text))
        if not known or "unknown command" in text.lower():
            missing.append(f"{tool} {sub}")
        elif opt and opt not in text:
            missing.append(f"{tool} {sub} {opt}")
    assert missing == [], f"not in --help: {missing}\n{shlex.quote(out[:3000])}"
