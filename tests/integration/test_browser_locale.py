"""Browser language and time zone from authoring to the scheduled check (spec 035 FR-018).

The fixture site (tests/fixtures/browser_locale_site) picks its language from
the browser and logs what each browser presents. Every session goes through
the argv `check_cep --authoring` builds; only the final `exec bash -i` is
replaced by a script. No model is involved. The AI image must be built from
this tree: `make test-image test-image-ai`, CEP_AI_IMAGE=check_cep:test-ai.
"""
import http.client
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from conftest import CEP_AI_IMAGE, CEP_IMAGE, _mod as cep, requires_ai_image, run_check_cep
from test_browser_channels import _VNC_PORT, needs_vnc_port
from test_modes import _make_config, _make_ctx

SITE = Path(__file__).parent.parent / "fixtures" / "browser_locale_site"
IMAGE_DIR = Path(__file__).parent.parent.parent / "src" / "container" / "image"
URL = "http://127.0.0.1:8765"
AUSTRIA = {"LANG": "de_AT.UTF-8", "TZ": "Europe/Vienna"}
NO_HOST = {"LANG": "C.UTF-8", "TZ": "UTC"}
CONTAINER_USER = ["--userns=keep-id:uid=1001,gid=1001", "--security-opt", "label=disable"]

# What a browser presents: (language header, navigator.language, zone, 1234.5, hour of 12:00 UTC)
DE_VIENNA = ("de-AT", "de-AT", "Europe/Vienna", "1\xa0234,5", "13")
EN_UTC = ("en-US", "en-US", "UTC", "1,234.5", "12")


def config_text(locale=None, zone=None, use="", extra=""):
    """playwright.config.ts as the skill writes it; only the given values appear."""
    lines = [f"    locale: process.env.CEP_LOCALE || '{locale}',"] if locale else []
    lines += [f"    timezoneId: process.env.CEP_TIMEZONE || '{zone}',"] if zone else []
    return ("import { defineConfig } from '@playwright/test';\nexport default defineConfig({\n"
            "  testDir: '.',\n  use: {\n" + "\n".join(lines + [use]) + "\n  },\n" + extra +
            "  webServer: { command: 'python3 server.py 8765', url: 'http://127.0.0.1:8765/shop', "
            "reuseExistingServer: true },\n});\n")


@pytest.fixture
def ws(tmp_path):
    """A service workspace without a Playwright config: an authoring session's start."""
    folder = tmp_path / "etc" / "check_cep" / "tests" / "testhost" / "Portfolio"
    folder.mkdir(parents=True)
    for name in ("server.py", "Shop.test.ts"):
        shutil.copy(SITE / name, folder / name)
    return folder


@pytest.fixture
def results(tmp_path):
    folder = tmp_path / "results"
    folder.mkdir()
    folder.chmod(0o777)
    return folder


def write_intent(ws, section="", name="Shop"):
    text = (SITE / "ShopLogin.ai").read_text().replace("## Success Criteria", section + "\n## Success Criteria")
    (ws / f"{name}.ai").write_text(text)


def browser_section(language=None, zone=None):
    return ("## Browser\n" + (f"Language: {language}\n" if language else "")
            + (f"Time zone: {zone}\n" if zone else ""))


def authoring(monkeypatch, tmp_path, results, script, host=NO_HOST, environ=(), vnc=False):
    """Run `script` in place of the interactive shell of `check_cep --authoring`."""
    for name in ("LC_ALL", "LANGUAGE"):
        monkeypatch.delenv(name, raising=False)
    for name, value in host.items():
        monkeypatch.setenv(name, value)
    config = _make_config(image=CEP_AI_IMAGE, authoring=True, shell=True, vnc=vnc, environ=list(environ),
                          result_dir=str(results))
    ctx = _make_ctx(config, str(tmp_path))
    env = cep.build_env_vars(ctx)
    argv = [a for a in cep.build_podman_command(ctx, "podman", env) if a != "--tty"]
    assert argv[-1].endswith("exec bash -i")
    argv[-1] = argv[-1][:-len("exec bash -i")] + script
    return subprocess.run(argv, env={**os.environ, **env}, capture_output=True, text=True, timeout=180)


def direct(ws, results, script, env=()):
    """The AI image without check_cep: no host values reach the container."""
    return subprocess.run(
        ["podman", "run", "--rm", *CONTAINER_USER, "--volume", f"{ws}:/home/pwuser/tests:rw",
         "--volume", f"{results}:/home/pwuser/results:rw", "--workdir", "/home/pwuser/tests",
         *[a for e in env for a in ("--env", e)], "--entrypoint", "bash", CEP_AI_IMAGE, "-c", script],
        capture_output=True, text=True, timeout=180)


def explore_and_run(config=None):
    """Exploration, then the config the agent writes, then a verification run
    as cep_authoring's RUN starts it, then the gate's check."""
    write = f"cat > playwright.config.ts <<'CONFIG'\n{config}CONFIG\n" if config else ""
    return (f"""set -e
python3 server.py 8765 >/dev/null 2>&1 &
until curl -s -o /dev/null {URL}/shop; do sleep 0.1; done
playwright-cli open '{URL}/probe?from=explore' >/dev/null
playwright-cli eval "document.querySelector('#out').textContent"
playwright-cli close >/dev/null
{write}env -u CEP_LOCALE -u CEP_TIMEZONE npx playwright test --output /tmp/test-results
cep_browser verify
cep_browser show
""")


def identities(results, visitor):
    """The distinct identities the site saw from this visitor."""
    log = (results / "access.log").read_text().splitlines()
    return {(e["header"].split(",")[0], e["language"], e["zone"], e["number"].replace("\u202f", "\xa0"), e["hour"])
            for e in map(json.loads, log) if e["path"] == "/report" and e["from"] == visitor}


def check(ws, tmp_path, *extra, host=None, name="check"):
    """A scheduled check of the workspace on a host with other settings."""
    folder = tmp_path / name
    folder.mkdir()
    folder.chmod(0o777)
    out, code = run_check_cep(ws, folder, extra_args=list(extra), spectate=False,
                              env=host or {"LANG": "en_US.UTF-8", "TZ": "UTC"})
    return folder, out, code


# --- the fixture itself ------------------------------------------------------

def test_fixture_site_languages(tmp_path):
    """Each path, the banner and the journey have the language the cases rely on."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    proc = subprocess.Popen([sys.executable, str(SITE / "server.py"), str(port)],
                            env={**os.environ, "SITE_LOG": str(tmp_path / "log")})

    def get(path, language=None):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", path, headers={"Accept-Language": language} if language else {})
        return conn.getresponse().read().decode()
    try:
        deadline = time.time() + 10
        while True:
            try:
                get("/shop")
                break
            except OSError:
                assert time.time() < deadline
                time.sleep(0.05)
        german, english = "Weiter zur Übersicht", "Continue to overview"
        for path, language, journey, banner in (
                ("/shop", "de-AT,de;q=0.9", german, False), ("/shop", "en-US", english, False),
                ("/shop", None, english, False), ("/en", "de-AT", english, False),
                ("/banner", "en-US", german, True)):
            page = get(path, language)
            assert journey in page and (german if journey == english else english) not in page
            assert ("We use cookies." in page) is banner
    finally:
        proc.kill()
        proc.wait()


# --- one identity in exploration, verification run and scheduled check (SC-002) ------

ROWS = {
    # name: (host, intent section, --environ, expected identity, sources)
    "both-from-host": (AUSTRIA, "", (), DE_VIENNA, ("authoring host", "authoring host")),
    "nothing": (NO_HOST, "", (), EN_UTC, None),
    "language-only-intent": (NO_HOST, browser_section("en-GB"), (),
                             ("en-GB", "en-GB", "UTC", "1,234.5", "12"), ("intent", None)),
    "zone-only-call": (NO_HOST, "", (("CEP_TIMEZONE", "Europe/Vienna"),),
                       ("en-US", "en-US", "Europe/Vienna", "1,234.5", "13"), (None, "authoring call")),
    "both-from-intent": (AUSTRIA, browser_section("en-GB", "Europe/London"), (),
                         ("en-GB", "en-GB", "Europe/London", "1,234.5", "12"), ("intent", "intent")),
    "intent-and-call": (AUSTRIA, browser_section("de-DE"), (("CEP_TIMEZONE", "Europe/Berlin"),),
                        ("de-DE", "de-DE", "Europe/Berlin", "1.234,5", "13"), ("intent", "authoring call")),
    "intent-beats-call": (NO_HOST, browser_section("de-AT", "Europe/Vienna"), (("CEP_LOCALE", "fr-FR"),),
                          DE_VIENNA, ("intent", "intent")),
}


@requires_ai_image
@pytest.mark.parametrize("row", ROWS)
def test_three_browsers_present_the_same_identity(row, monkeypatch, tmp_path, ws, results):
    host, section, environ, expected, sources = ROWS[row]
    write_intent(ws, section)
    _, language, zone, _, _ = expected
    language_source, zone_source = sources or (None, None)
    config = config_text(language if language_source else None, zone if zone_source else None)
    proc = authoring(monkeypatch, tmp_path, results, explore_and_run(config), host=host, environ=environ)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    for label, value, source in (("language", language, language_source), ("time zone", zone, zone_source)):
        line = f"check_cep: browser {label} " + (f"{value} ({source})" if source else "none (Playwright default")
        assert line in proc.stderr
    if row == "intent-beats-call":
        assert "check_cep: browser language overrides fr-FR (authoring call)" in proc.stderr
    assert identities(results, "explore") == {expected}
    assert identities(results, "test") == {expected}
    folder, out, code = check(ws, tmp_path)
    assert code == 0, out
    assert identities(folder, "test") == {expected}


@requires_ai_image
def test_direct_session_has_no_host_source(ws, results):
    """FR-003a: the container's own LANG and TZ are no source, and exploration
    still presents what the test presents."""
    write_intent(ws)
    shop = f"playwright-cli open {URL}/shop >/dev/null; playwright-cli eval 'document.documentElement.lang'; "
    script = ('exports="$(cep_browser env --intent /home/pwuser/tests/Shop.ai)" || exit 2; eval "$exports"; '
              + explore_and_run(config_text()) + shop)
    proc = direct(ws, results, script, env=["LANG=de_AT.UTF-8", "TZ=Europe/Vienna"])
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "browser language none" in proc.stderr and "browser time zone none" in proc.stderr
    assert '"en"' in proc.stdout
    assert {i[:2] for i in identities(results, "explore")} == {("en-US", "en-US")}
    assert {i[:2] for i in identities(results, "test")} == {("en-US", "en-US")}


@requires_ai_image
@needs_vnc_port
def test_headed_browser_speaks_the_resolved_language(monkeypatch, tmp_path, ws, results):
    """FR-008a: LANG drives the browser's own pages only."""
    write_intent(ws)
    script = explore_and_run() .split("playwright-cli close")[0] + (
        "playwright-cli goto http://127.0.0.1:9/ >/dev/null 2>&1 || true\n"
        "playwright-cli eval 'document.body.innerText'\nplaywright-cli close >/dev/null\n"
        # The default isolated profile has an empty start page, a profile on disk the real one.
        "playwright-cli open --persistent >/dev/null\nplaywright-cli goto chrome://newtab >/dev/null\n"
        "playwright-cli eval '`START PAGE ${document.documentElement.lang} ${document.title}`'\n"
        "playwright-cli close >/dev/null\n")
    proc = authoring(monkeypatch, tmp_path, results, script, host=AUSTRIA, vnc=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "nicht erreichbar" in proc.stdout or "Verbindung abgelehnt" in proc.stdout, proc.stdout
    assert '"START PAGE de Neuer Tab"' in proc.stdout, proc.stdout
    assert identities(results, "explore") == {DE_VIENNA}


@pytest.mark.parametrize("settings", [("LANG=ja_JP.UTF-8", "TZ=Asia/Tokyo"), ()], ids=["other-host", "plain"])
def test_plain_playwright_presents_the_authored_values(tmp_path, results, settings):
    """US1.3: the package outside check_cep."""
    folder = tmp_path / "pkg"
    shutil.copytree(SITE, folder)
    proc = subprocess.run(
        ["podman", "run", "--rm", *CONTAINER_USER, "--volume", f"{folder}:/home/pwuser/tests:rw",
         "--volume", f"{results}:/home/pwuser/results:rw", "--workdir", "/home/pwuser/tests",
         *[a for e in settings for a in ("--env", e)], "--entrypoint", "npx", CEP_IMAGE,
         "playwright", "test", "--output", "/tmp/test-results"], capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert identities(results, "test") == {DE_VIENNA}


# --- invalid values and session binding (FR-003) ----------------------------------

@requires_ai_image
@pytest.mark.parametrize("source", ["intent", "authoring call", "existing test", "authoring host"])
def test_invalid_value_stops_the_shell_before_the_prompt(source, monkeypatch, tmp_path, ws, results):
    host, environ = dict(NO_HOST), ()
    write_intent(ws, browser_section("de_AT") if source == "intent" else "")
    if source == "authoring call":
        environ = (("CEP_LOCALE", "de_AT"),)
    elif source == "existing test":
        (ws / "playwright.config.ts").write_text(config_text("de_AT"))
    elif source == "authoring host":
        host["LANG"] = "de_AT_x.UTF-8"
    proc = authoring(monkeypatch, tmp_path, results, "echo PROMPT", host=host, environ=environ)
    assert proc.returncode == 2 and "PROMPT" not in proc.stdout, proc.stdout + proc.stderr
    assert "cep_browser: invalid language" in proc.stderr and f"from {source}" in proc.stderr


@requires_ai_image
def test_invalid_value_stops_cep_authoring_before_the_session(ws, results):
    write_intent(ws, browser_section(zone="Europe/Wien"))
    proc = direct(ws, results, "cep_authoring Shop.ai")
    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert "invalid time zone 'Europe/Wien' from intent" in proc.stderr
    assert json.loads((results / "Shop-metrics.json").read_text())["outcome"] == "preflight_fail"
    assert "AUTHOR" not in proc.stdout


@requires_ai_image
def test_intent_written_after_the_shell_start(monkeypatch, tmp_path, ws, results):
    """The shell resolved without an intent: a differing section ends
    cep_authoring with exit 2, an equal one is adopted; the values never change."""
    write_intent(ws, browser_section("en-GB"), name="Differs")
    write_intent(ws, browser_section("de-AT", "Europe/Vienna"), name="Equal")
    script = ("cp ~/.cep-browser.json /tmp/before; cep_authoring --dry-run Differs.ai; echo RC=$?; "
              "cmp /tmp/before ~/.cep-browser.json && echo UNCHANGED; "
              "cep_authoring --dry-run Equal.ai; echo RC=$?; cep_browser show")
    proc = authoring(monkeypatch, tmp_path, results, script, host=AUSTRIA)
    assert [l for l in proc.stdout.splitlines() if l.startswith("RC=")] == ["RC=2", "RC=0"], proc.stdout + proc.stderr
    assert "UNCHANGED" in proc.stdout and "start it again" in proc.stderr
    assert "Browser language: de-AT (source: intent)" in proc.stdout


# --- the resolver against the real browser and the real loader ----------------------

LANGUAGES = {"en-US": True, "de-AT": True, "zh-Hant-TW": True, "sr-Latn": True, "de-DE-u-co-phonebk": True,
             "iw": True, "de_AT": False, "x-private": False, "i-klingon": False, "en-": False}
TIME_ZONES = {"Europe/Kiev": True, "US/Pacific": True, "Etc/GMT+1": True, "GMT": True,
              "America/Argentina/Buenos_Aires": True, "UTC": True, "Europe/Wien": False, "CET-1CEST": False,
              "../etc/passwd": False, "localtime": False}

CHROMIUM_JS = """
const { chromium } = require('@playwright/test');
(async () => {
  const browser = await chromium.launch({ headless: true });
  const decided = {};
  for (const [option, values] of Object.entries(JSON.parse(process.argv[1])))
    for (const value of values) {
      try {
        const page = await (await browser.newContext({ [option]: value })).newPage();
        await page.evaluate(([option, value]) => option === 'locale' ? Intl.getCanonicalLocales(value)
          : new Intl.DateTimeFormat('en', { timeZone: value }), [option, value]);
        decided[value] = true;
      } catch { decided[value] = false; }
    }
  await browser.close();
  console.log(JSON.stringify(decided));
})();
"""
# Runs in the container; PRELUDE loads cep_browser as a module.
PRELUDE = """
import importlib.machinery, importlib.util, json, os, pathlib, shutil, sys
loader = importlib.machinery.SourceFileLoader("cb", "/home/pwuser/.local/bin/cep_browser")
cb = importlib.util.module_from_spec(importlib.util.spec_from_file_location("cb", loader.path, loader=loader))
sys.dont_write_bytecode = True
loader.exec_module(cb)
"""
BOUNDARY_PY = PRELUDE + """
decided = {}
for kind, values in json.loads(sys.argv[1]).items():
    for value in values:
        try:
            accepted = cb.VALIDATE[kind](value)
            args = (accepted, None) if kind == "locale" else (None, accepted)
            decided[value] = cb.probe_browser(*args) is None
        except ValueError:
            decided[value] = False
print(json.dumps(decided))
"""


def last_json(proc):
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return json.loads(proc.stdout.strip().splitlines()[-1])


@requires_ai_image
def test_cep_browser_and_chromium_decide_alike():
    def run(*cmd):
        return last_json(subprocess.run(["podman", "run", "--rm", "--network", "none", "--entrypoint", cmd[0],
                                         CEP_AI_IMAGE, *cmd[1:]], capture_output=True, text=True, timeout=180))
    chromium = run("node", "-e", CHROMIUM_JS, json.dumps({"locale": list(LANGUAGES), "timezoneId": list(TIME_ZONES)}))
    assert chromium == {**LANGUAGES, **TIME_ZONES}
    ours = run("python3", "-c", BOUNDARY_PY, json.dumps({"locale": list(LANGUAGES), "timezone": list(TIME_ZONES)}))
    assert ours == chromium


WRAPPED = "import { defineConfig } from './functions';\nexport default defineConfig({ testDir: '.' });\n"
FUNCTIONS = ("import { defineConfig as base } from '@playwright/test';\n"
             "export const defineConfig = (c: any) => base({ ...c, use: { ...c.use, locale: 'en-GB' } });\n")
CONFIGS = {
    # name: (files, expected locale: value, None, or the reason it cannot be determined)
    "shape": ({"playwright.config.ts": config_text("en-GB")}, "en-GB"),
    "pinned": ({"playwright.config.ts": config_text(use="    locale: 'en-US',")}, "en-US"),
    "none": ({"playwright.config.ts": config_text()}, None),
    "metadata": ({"playwright.config.ts": config_text(extra="  metadata: { locale: 'ja-JP' },\n")}, None),
    "functions-wrapper": ({"playwright.config.ts": WRAPPED, "functions/index.ts": FUNCTIONS}, "en-GB"),
    "commonjs": ({"playwright.config.js": "module.exports = { use: { locale: 'en-GB' } };\n"}, "en-GB"),
    "esm": ({"playwright.config.js": "export default { use: { locale: 'en-GB' } };\n"}, "en-GB"),
    "projects-agree": ({"playwright.config.ts": config_text(extra=(
        "  projects: [{ name: 'a', use: { locale: 'de-DE' } }, { name: 'b', use: { locale: 'de-DE' } }],\n"))},
        "de-DE"),
    "projects-differ": ({"playwright.config.ts": config_text("en-GB", extra=(
        "  projects: [{ name: 'a' }, { name: 'b', use: { locale: 'de-DE' } }],\n"))}, "projects of"),
    "project-undefined": ({"playwright.config.ts": config_text("en-GB", extra=(
        "  projects: [{ name: 'a', use: { locale: undefined } }],\n"))}, "en-GB"),
    "context-options": ({"playwright.config.ts": config_text(use="    contextOptions: { locale: 'de-DE' },")},
                        "contextOptions"),
    "throws": ({"playwright.config.ts": "throw new Error('BASE_URL is not set');\n"}, "BASE_URL is not set"),
    "from-lang": ({"playwright.config.ts": config_text(
        use="    locale: (process.env.LANG || '').startsWith('de') ? 'de-DE' : 'en-US',")}, "the host it runs on"),
    "from-cep-host": ({"playwright.config.ts": config_text(
        use="    locale: process.env.CEP_HOST_LOCALE || 'en-US',")}, "en-US"),
}
LOADER_PY = PRELUDE + """
found = {}
for name, files in json.loads(sys.argv[1]).items():
    ws = pathlib.Path("/home/pwuser/cases") / name
    for path, text in files.items():
        (ws / path).parent.mkdir(parents=True, exist_ok=True)
        (ws / path).write_text(text)
    values = cb.read_test_values(str(ws))
    found[name] = [type(values["locale"]).__name__, values["locale"], values["timezone"]]
    left = sorted(str(p.relative_to(ws)) for p in ws.rglob("*") if p.is_file())
    assert left == sorted(files), left
print(json.dumps(found))
"""


@requires_ai_image
def test_existing_configs_through_the_real_loader():
    found = last_json(subprocess.run(
        ["podman", "run", "--rm", "--network", "none", "--env", "CEP_HOST_LOCALE=ja-JP", "--env", "CEP_LOCALE=fr-FR",
         "--entrypoint", "python3", CEP_AI_IMAGE, "-c", LOADER_PY,
         json.dumps({name: files for name, (files, _) in CONFIGS.items()})],
        capture_output=True, text=True, timeout=240))
    for name, (_, expected) in CONFIGS.items():
        kind, locale, zone = found[name]
        if kind == "Undeterminable":
            assert expected and expected in locale, f"{name}: {locale}"
        else:
            assert locale == expected, name
            assert zone is None, name


@requires_ai_image
def test_system_time_zone_in_a_config_is_host_dependent():
    files = {"playwright.config.ts": config_text(
        use="    timezoneId: Intl.DateTimeFormat().resolvedOptions().timeZone,")}
    found = last_json(subprocess.run(
        ["podman", "run", "--rm", "--network", "none", "--entrypoint", "python3", CEP_AI_IMAGE, "-c", LOADER_PY,
         json.dumps({"zone": files})], capture_output=True, text=True, timeout=120))
    assert "the host it runs on" in found["zone"][2]


@requires_ai_image
def test_reauthoring_keeps_the_tests_language(monkeypatch, tmp_path, ws, results):
    """A pinned en-US re-authored on an Austrian host stays en-US, and verify
    asks for the overridable form."""
    write_intent(ws)
    (ws / "playwright.config.ts").write_text(config_text(use="    locale: 'en-US',"))
    proc = authoring(monkeypatch, tmp_path, results, "cep_browser show; cep_browser verify; echo RC=$?", host=AUSTRIA)
    assert "Browser language: en-US (source: existing test)" in proc.stdout, proc.stdout + proc.stderr
    assert "Browser time zone: Europe/Vienna (source: authoring host)" in proc.stdout
    assert "check_cep: browser language overrides de-AT (authoring host)" in proc.stderr
    assert "RC=2" in proc.stdout
    violations = [l for l in proc.stderr.splitlines() if l.startswith("playwright.config.ts:")]
    assert len(violations) == 2
    assert "with CEP_LOCALE=" in violations[0] and "presents no timezoneId" in violations[1]


# --- check mode: unchanged without settings, overridable with them ---------------------

@pytest.mark.parametrize("environ", [(), ("--environ", "CEP_LOCALE=de-DE", "--environ", "CEP_TIMEZONE=Asia/Tokyo")],
                         ids=["plain", "environ-not-read"])
def test_check_without_settings_is_unchanged(environ, tmp_path, ws):
    """FR-013: en-US and UTC, whatever the monitoring host's settings are."""
    (ws / "playwright.config.ts").write_text(config_text())
    folder, out, code = check(ws, tmp_path, *environ, host=AUSTRIA)
    assert code == 0, out
    assert identities(folder, "test") == {EN_UTC}


@pytest.mark.parametrize("environ,expected", [
    ((), DE_VIENNA),
    (("CEP_LOCALE=en-GB",), ("en-GB", "en-GB", "Europe/Vienna", "1,234.5", "13")),
    (("CEP_TIMEZONE=Asia/Tokyo",), ("de-AT", "de-AT", "Asia/Tokyo", "1\xa0234,5", "21")),
    (("CEP_LOCALE=en-GB", "CEP_TIMEZONE=Asia/Tokyo"), ("en-GB", "en-GB", "Asia/Tokyo", "1,234.5", "21")),
    (("CEP_LOCALE=", "CEP_TIMEZONE="), DE_VIENNA),
], ids=["none", "language", "zone", "both", "empty"])
def test_check_mode_override(environ, expected, tmp_path):
    """US3. The site's request log decides."""
    folder, out, code = check(SITE, tmp_path, *[a for e in environ for a in ("--environ", e)])
    assert code == 0, out
    assert identities(folder, "test") == {expected}


def test_lightpanda_ignores_language_and_time_zone(tmp_path):
    """Measured, not fixed here (FR-018); docs/writing-tests.md says so. If this
    fails because Lightpanda learned it, update that section."""
    folder, out, code = check(SITE, tmp_path, "--browser", "lightpanda")
    assert code == 0, out
    (seen,) = identities(folder, "test")
    assert "de-AT" not in seen[:2] and seen[2] != "Europe/Vienna", seen
