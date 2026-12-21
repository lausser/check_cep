"""cep_browser (image helper): browser language and time zone of an authoring session (spec 035).

No image needed: the script is loaded as a module with a temporary home and
workspace; the browser probe and the Playwright config loader are replaced.
Both run for real in tests/integration/test_browser_locale.py.
"""
import importlib.machinery
import importlib.util
import json
import os
import shlex
import subprocess
from pathlib import Path

import pytest

CEP_BROWSER = Path(__file__).resolve().parents[2] / "src" / "container" / "image" / "cep_browser"
TEMPLATE = (Path(__file__).resolve().parents[2] / ".agents" / "skills" / "cep-test-authoring"
            / "references" / "intent-template.ai")
BAKED = {"browser": {"browserName": "chromium", "launchOptions": {},
                     "contextOptions": {"viewport": {"width": 1280, "height": 720}}}}
# The zones the tests use; a host without the legacy names (e.g. Debian
# without tzdata-legacy) must not decide the result.
ZONES = ("Europe/Vienna", "Europe/London", "Europe/Berlin", "Europe/Kiev", "US/Pacific", "Etc/GMT+1",
         "America/Argentina/Buenos_Aires", "UTC", "GMT", "Asia/Tokyo", "localtime", "posix/UTC")
TZIF = b"TZif" + b"\0" * 16 + b"\0\0\0\0" * 4 + b"\0\0\0\x01" + b"\0\0\0\x04" + b"\0" * 6 + b"UTC\0"

MARKER = "<!-- ═════\n     DO NOT ALTER THE LINES ABOVE once this document\n     ═════ -->\n"


def _load_module():
    loader = importlib.machinery.SourceFileLoader("cep_browser_mod", str(CEP_BROWSER))
    spec = importlib.util.spec_from_file_location("cep_browser_mod", str(CEP_BROWSER), loader=loader)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def effective(locale=None, timezone=None, project="chromium", in_context_options=()):
    return {"project": project, "locale": locale, "timezoneId": timezone,
            "in_context_options": list(in_context_options)}


def canonical_shape(locale=None, timezone=None):
    """The config the skill writes: process.env.X || '<value>', only for resolved values."""
    def load(workspace, env):
        return [effective((env.get("CEP_LOCALE") or locale) if locale else None,
                          (env.get("CEP_TIMEZONE") or timezone) if timezone else None)]
    return load


class Session:
    """One authoring container: a home, a workspace and an environment."""

    def __init__(self, tmp_path, monkeypatch, capsys):
        self.mod = _load_module()
        self.home = tmp_path / "home"
        self.ws = tmp_path / "ws"
        self.home.mkdir()
        self.ws.mkdir()
        self.cli = self.home / ".playwright" / "cli.config.json"
        self.cli.parent.mkdir()
        self.cli.write_text(json.dumps(BAKED))
        self.record = self.home / ".cep-browser.json"
        self.probes = []
        self.probe_result = None
        self.monkeypatch, self.capsys = monkeypatch, capsys
        monkeypatch.setattr(self.mod, "WORKSPACE", str(self.ws))
        monkeypatch.setattr(self.mod, "probe_browser", self._probe)
        monkeypatch.setenv("HOME", str(self.home))
        for name in ("CEP_LOCALE", "CEP_TIMEZONE", "CEP_HOST_LOCALE", "CEP_HOST_TIMEZONE"):
            monkeypatch.delenv(name, raising=False)
        # the process's own settings must never count as a source (FR-003a)
        monkeypatch.setenv("LANG", "fr_FR.UTF-8")
        monkeypatch.setenv("TZ", "Asia/Tokyo")

    def _probe(self, locale, timezone):
        self.probes.append((locale, timezone))
        return self.probe_result

    def env(self, **values):
        for name, value in values.items():
            self.monkeypatch.setenv(name, value)
        return self

    def intent(self, section="", name="Shop", below=""):
        path = self.ws / (name + ".ai")
        path.write_text(f"# Test Intent: {name}\n\n## Target URL\n\nhttp://x\n\n{section}\n"
                        f"## Success Criteria\n\nok\n\n{MARKER}\n## Lessons Learned\n{below}")
        return path

    def config(self, load, name="playwright.config.ts"):
        (self.ws / name).write_text("export default {};\n")
        self.monkeypatch.setattr(self.mod, "load_config", load)
        return self

    def run(self, *args):
        self.capsys.readouterr()
        code = self.mod.main([str(a) for a in args])
        cap = self.capsys.readouterr()
        return code, cap.out, cap.err

    def apply(self, out):
        """`eval "$exports"` in the session's shell."""
        for line in out.splitlines():
            words = shlex.split(line)
            if words[0] == "unset":
                for name in words[1:]:
                    self.monkeypatch.delenv(name, raising=False)
            else:
                assert words[0] == "export" and len(words) == 2, line
                self.monkeypatch.setenv(*words[1].split("=", 1))

    def files(self):
        return (self.record.read_bytes() if self.record.exists() else None, self.cli.read_bytes())

    def resolved(self):
        rec = json.loads(self.record.read_text())
        return (rec["locale"]["value"], rec["locale"]["source"],
                rec["timezone"]["value"], rec["timezone"]["source"])

    def fails(self, *args):
        """Exit 2, nothing on stdout, record and cli config byte-identical; returns stderr."""
        before = self.files()
        code, out, err = self.run(*args)
        assert (code, out) == (2, ""), err
        assert self.files() == before
        return err


@pytest.fixture
def session(tmp_path, monkeypatch, capsys):
    import zoneinfo
    zones = tmp_path / "zoneinfo"
    for name in ZONES:
        (zones / name).parent.mkdir(parents=True, exist_ok=True)
        (zones / name).write_bytes(TZIF)
    zoneinfo.reset_tzpath(to=[str(zones)])
    zoneinfo.ZoneInfo.clear_cache()
    yield Session(tmp_path, monkeypatch, capsys)
    zoneinfo.reset_tzpath()
    zoneinfo.ZoneInfo.clear_cache()


# --- validation (research R4) ------------------------------------------------

@pytest.mark.parametrize("value,canonical", [
    ("en-US", "en-US"), ("de-AT", "de-AT"), ("zh-Hant-TW", "zh-Hant-TW"), ("sr-Latn", "sr-Latn"),
    ("de-DE-u-co-phonebk", "de-DE-u-co-phonebk"), ("de", "de"), ("es-419", "es-419"),
    ("de-at", "de-AT"), ("en-gb", "en-GB"), ("ZH-HANT-tw", "zh-Hant-TW"), ("iw", "iw"),
    ("sl-rozaj", "sl-rozaj"), ("de-x-priv", "de-x-priv"),
])
def test_validate_locale_accepts_and_canonicalises(session, value, canonical):
    assert session.mod.validate_locale(value) == canonical


@pytest.mark.parametrize("value", [
    "", "de_AT", "x-private", "i-klingon", "en-", "-en", "en--US", "german1", "e", "root", "de-AT.UTF-8",
    "en-u", "en-u-co-u-nu", "sl-rozaj-rozaj", "en-US\n", "en US", "en'US", "dé"])
def test_validate_locale_rejects(session, value):
    with pytest.raises(ValueError, match="expected a language tag.*en-US"):
        session.mod.validate_locale(value)


@pytest.mark.parametrize("value", ["Europe/Kiev", "US/Pacific", "Etc/GMT+1",
                                   "America/Argentina/Buenos_Aires", "UTC", "GMT"])
def test_validate_timezone_accepts(session, value):
    assert session.mod.validate_timezone(value) == value


@pytest.mark.parametrize("value", ["", "Europe/Wien", "CET-1CEST", "../etc/passwd", "/etc/passwd", "Europe",
                                   "localtime", "posix/UTC", "Europe/../UTC", "UTC\n", "a'b", "Europe/Vienna/"])
def test_validate_timezone_rejects(session, value):
    with pytest.raises(ValueError, match="expected an IANA time zone.*UTC"):
        session.mod.validate_timezone(value)


@pytest.mark.parametrize("env,kind,value", [
    ({"CEP_LOCALE": "de_AT"}, "language", "de_AT"),
    ({"CEP_TIMEZONE": "Europe/Wien"}, "time zone", "Europe/Wien"),
])
def test_invalid_value_names_value_source_and_form(session, env, kind, value):
    err = session.env(**env).fails("env")
    assert f"cep_browser: invalid {kind} '{value}' from authoring call: expected " in err
    assert session.probes == []


def test_each_invalid_value_gets_its_own_line(session):
    err = session.env(CEP_LOCALE="de_AT", CEP_HOST_TIMEZONE="Europe/Wien").fails("env")
    lines = [l for l in err.splitlines() if l.startswith("cep_browser: invalid")]
    assert len(lines) == 2
    assert "from authoring call" in lines[0] and "from authoring host" in lines[1]


# --- env: output and side effects --------------------------------------------

def _cli(session):
    return json.loads(session.cli.read_text())["browser"]


def test_nothing_resolved(session):
    code, out, err = session.run("env")
    assert code == 0
    assert "LANG" not in out
    assert out.splitlines() == ["unset CEP_LOCALE", "unset CEP_TIMEZONE",
                                "unset CEP_HOST_LOCALE CEP_HOST_TIMEZONE"]
    assert err.splitlines() == ["check_cep: browser language none (Playwright default en-US)",
                                "check_cep: browser time zone none (Playwright default UTC)"]
    assert session.resolved() == (None, "none", None, "none")
    assert json.loads(session.record.read_text())["intent"] is None
    # the test's default, so exploration and test see the same page (FR-009)
    assert _cli(session)["contextOptions"] == {"viewport": {"width": 1280, "height": 720}, "locale": "en-US"}
    assert session.probes == []
    code, out, _ = session.run("show")
    assert code == 0
    assert "Browser language: none — Playwright default en-US; set no locale" in out
    assert "Browser time zone: none — Playwright default UTC; set no timezoneId" in out


def test_only_the_time_zone_resolved(session):
    code, out, _ = session.env(CEP_TIMEZONE="Europe/London").run("env")
    assert code == 0
    assert "LANG" not in out and "unset CEP_LOCALE" in out
    assert "export CEP_TIMEZONE='Europe/London'" in out
    assert _cli(session)["contextOptions"]["locale"] == "en-US"
    assert _cli(session)["contextOptions"]["timezoneId"] == "Europe/London"
    assert session.probes == [(None, "Europe/London")]


@pytest.mark.parametrize("locale,lang", [
    ("en-US", "en_US.UTF-8"), ("de", "de.UTF-8"), ("zh-Hant-TW", "zh_TW.UTF-8"),
    ("de-DE-u-co-phonebk", "de_DE.UTF-8"), ("sr-Latn", "sr.UTF-8")])
def test_resolved_exports(session, locale, lang):
    code, out, err = session.env(CEP_LOCALE=locale, CEP_TIMEZONE="UTC").run("env")
    assert code == 0
    assert out.splitlines() == [f"export LANG='{lang}'", f"export CEP_LOCALE='{locale}'",
                                "export CEP_TIMEZONE='UTC'",
                                "unset CEP_HOST_LOCALE CEP_HOST_TIMEZONE"]
    assert f"check_cep: browser language {locale} (authoring call)" in err
    assert "LC_ALL" not in out
    assert session.probes == [(locale, "UTC")]


def test_cli_config_keeps_every_other_key(session):
    session.env(CEP_LOCALE="en-GB", CEP_TIMEZONE="Europe/London").run("env")
    cfg = json.loads(session.cli.read_text())
    ctx = cfg["browser"]["contextOptions"]
    assert (ctx.pop("locale"), ctx.pop("timezoneId")) == ("en-GB", "Europe/London")
    assert cfg == BAKED


def test_probe_rejection_names_value_and_source(session):
    session.probe_result = "Invalid locale name"
    err = session.env(CEP_LOCALE="en-GB", CEP_HOST_TIMEZONE="Europe/Vienna").fails("env")
    assert "'en-GB' from authoring call" in err and "'Europe/Vienna' from authoring host" in err
    assert "Invalid locale name" in err
    assert not session.record.exists()


def test_show_without_record(session):
    code, out, err = session.run("show")
    assert (code, out) == (2, "")
    assert "run inside an authoring session" in err


def test_show_names_values_and_sources(session):
    session.env(CEP_LOCALE="en-GB").run("env")
    code, out, _ = session.run("show")
    assert code == 0 and "Browser language: en-GB (source: authoring call)" in out


@pytest.mark.parametrize("args", [[], ["nonsense"], ["env", "--nonsense"], ["env", "--intent"]])
def test_usage_errors_exit_2(session, args):
    code, out, err = session.run(*args)
    assert (code, out) == (2, "") and "usage" in err


def test_script_is_executable():
    assert os.access(str(CEP_BROWSER), os.X_OK)
    assert CEP_BROWSER.read_text().startswith("#!/usr/bin/env python3\n")


def test_unexpected_error_is_exit_2_without_exports(session):
    session.cli.write_text("{not json")
    err = session.fails("env")
    assert "cli.config.json" in err


# --- authoring call and frozen record ----------------------------------------

def test_call_wins_over_host_and_empty_is_unset(session):
    code, _, err = session.env(CEP_LOCALE="en-GB", CEP_HOST_LOCALE="de-AT", CEP_TIMEZONE="",
                               CEP_HOST_TIMEZONE="Europe/Vienna").run("env")
    assert code == 0
    assert session.resolved() == ("en-GB", "authoring call", "Europe/Vienna", "authoring host")
    assert "check_cep: browser language overrides de-AT (authoring host)" in err


def test_second_env_reports_the_original_sources(session):
    _, out, _ = session.env(CEP_HOST_LOCALE="de-AT", CEP_TIMEZONE="Europe/London").run("env")
    session.apply(out)
    assert os.environ["CEP_LOCALE"] == "de-AT" and "CEP_HOST_LOCALE" not in os.environ
    before = session.files()
    code, out2, err = session.run("env")
    assert (code, out2) == (0, out)
    assert "browser language de-AT (authoring host)" in err
    assert session.files() == before
    assert len(session.probes) == 1


# --- workspace .playwright/cli.config.json (it wins over the home file) -------

@pytest.mark.parametrize("ctx,ok", [
    ({"locale": "fr-FR"}, False), ({"timezoneId": "Asia/Tokyo"}, False),
    ({"locale": "en-GB", "timezoneId": "Europe/London"}, True), ({"viewport": {"width": 1, "height": 1}}, True)])
def test_workspace_cli_config(session, ctx, ok):
    (session.ws / ".playwright").mkdir()
    (session.ws / ".playwright" / "cli.config.json").write_text(json.dumps({"browser": {"contextOptions": ctx}}))
    session.env(CEP_LOCALE="en-GB", CEP_TIMEZONE="Europe/London")
    if ok:
        assert session.run("env")[0] == 0
    else:
        assert ".playwright/cli.config.json" in session.fails("env")


def test_workspace_cli_config_is_checked_against_the_default_too(session):
    (session.ws / ".playwright").mkdir()
    (session.ws / ".playwright" / "cli.config.json").write_text(
        json.dumps({"browser": {"contextOptions": {"locale": "de-AT"}}}))
    assert ".playwright/cli.config.json" in session.fails("env")


# --- existing test and host (T017) -------------------------------------------

def test_test_beats_host_and_host_beats_none_per_value(session):
    session.config(canonical_shape(locale="en-US")).env(CEP_HOST_LOCALE="de-AT",
                                                        CEP_HOST_TIMEZONE="Europe/Vienna")
    code, _, err = session.run("env")
    assert code == 0, err
    assert session.resolved() == ("en-US", "existing test", "Europe/Vienna", "authoring host")
    assert "overrides de-AT (authoring host)" in err


def test_own_lang_and_tz_are_no_source(session):
    session.run("env")
    assert session.resolved() == (None, "none", None, "none")


def test_config_loads_are_check_like(session):
    seen = []

    def load(workspace, env):
        seen.append(dict(env))
        return [effective()]
    session.config(load).env(CEP_LOCALE="en-GB", CEP_HOST_LOCALE="de-AT", CEP_HOST_TIMEZONE="Europe/Vienna")
    assert session.run("env")[0] == 0
    assert len(seen) == 2
    for env in seen:
        assert not {"CEP_LOCALE", "CEP_TIMEZONE", "CEP_HOST_LOCALE", "CEP_HOST_TIMEZONE"} & set(env)
    assert sorted((e["LANG"], e["TZ"]) for e in seen) == [("C.UTF-8", "UTC"), ("de_DE.UTF-8", "Asia/Tokyo")]


def _fixed(*projects):
    return lambda workspace, env: list(projects)


def _host_dependent(workspace, env):
    return [effective(env["LANG"].split(".")[0].replace("_", "-"), None)]


def _throws(session):
    def load(workspace, env):
        raise session.mod.ConfigError("Error: BASE_URL is not set")
    return load


@pytest.mark.parametrize("case,reason", [
    ("differ", "projects"), ("one-unset", "projects"), ("context", "contextOptions"),
    ("throws", "BASE_URL is not set"), ("host", "the host it runs on"),
    ("name", "playwright.config.mjs"), ("several", "playwright.config.js"),
])
def test_undeterminable_test_value(session, case, reason):
    loads = {"differ": _fixed(effective("en-US"), effective("de-AT", project="b")),
             "one-unset": _fixed(effective("en-US"), effective(project="b")),
             "context": _fixed(effective(in_context_options=["locale"])),
             "throws": _throws(session), "host": _host_dependent}
    session.config(loads.get(case, _fixed(effective())),
                   name="playwright.config.mjs" if case == "name" else "playwright.config.ts")
    if case == "several":
        (session.ws / "playwright.config.js").write_text("module.exports = {};\n")
    err = session.env(CEP_HOST_LOCALE="de-AT").fails("env")
    assert reason in err
    assert "## Browser" in err and "--environ CEP_LOCALE" in err
    # a higher source turns it into a warning
    session.env(CEP_LOCALE="en-GB", CEP_TIMEZONE="UTC")
    code, _, err = session.run("env")
    assert code == 0, err
    assert "warning" in err and reason in err
    assert session.resolved()[:2] == ("en-GB", "authoring call")


def test_no_config_is_no_value(session):
    _, _, err = session.env(CEP_HOST_LOCALE="de-AT").run("env")
    assert session.resolved()[:2] == ("de-AT", "authoring host")
    assert "warning" not in err


def test_host_value_for_a_test_that_sets_none_warns(session):
    """FR-001: the host applies, but the test ran as en-US until now."""
    session.config(canonical_shape())
    _, _, err = session.env(CEP_HOST_LOCALE="de-AT").run("env")
    assert session.resolved()[:2] == ("de-AT", "authoring host")
    assert ("warning: the existing test sets no language and ran with en-US; this session changes it to de-AT "
            "(authoring host)") in err
    assert "sets no time zone" not in err


def test_no_warning_when_the_author_names_the_value(session):
    session.config(canonical_shape())
    assert "sets no language" not in session.env(CEP_LOCALE="de-AT").run("env")[2]


@pytest.mark.parametrize("line,found", [
    ("test.use({ locale: 'de-DE' });", True), ("await browser.newContext({ 'timezoneId': tz });", True),
    ("await browser.newContext({ locale });", True), ("  locale,", True),
    ("const s = value.toLocaleString();", False), ("// locale: 'de-DE'", False),
    ("export function day(d: Date, locale: string) {", False),
    ("new Intl.DateTimeFormat(locale, { timeZone });", False),
    ("{ timeZone: process.env.CEP_TIMEZONE || 'UTC' }", False),
    ("export function money(v: number, locale: Intl.LocalesArgument) {", False),
    ("use({ locale: Intl.DateTimeFormat().resolvedOptions().locale })", True),
])
def test_value_in_another_script_file(session, line, found):
    session.config(canonical_shape())
    (session.ws / "functions").mkdir()
    (session.ws / "functions" / "index.ts").write_text("// helpers\n" + line + "\n")
    (session.ws / "notes.txt").write_text("locale: 'x'\n")
    (session.ws / "node_modules").mkdir()
    (session.ws / "node_modules" / "a.js").write_text("x = { locale: 'x' }\n")
    for generated in ("playwright-report", "test-results"):
        (session.ws / generated).mkdir()
        (session.ws / generated / "a.js").write_text("x = { locale: 'x' }\n")
    code, _, err = session.run("env")
    assert code == 0
    assert ("functions/index.ts:2" in err) is found, err
    assert "notes.txt" not in err and "node_modules" not in err
    code, _, err = session.run("verify")
    assert (code == 2) is found, err
    assert ("functions/index.ts:2" in err) is found


def test_unreadable_script_is_skipped_with_a_warning(session):
    session.config(canonical_shape())
    (session.ws / "x.ts").symlink_to("/nonexistent/x.ts")
    code, _, err = session.run("env")
    assert code == 0 and "warning: x.ts cannot be read" in err


# --- verify (T018) -------------------------------------------------------------

def _verify(session, load, **resolved):
    assert session.env(**resolved).run("env")[0] == 0
    session.config(load)
    return session.run("verify")


RESOLVED = dict(CEP_LOCALE="en-US", CEP_TIMEZONE="Europe/London")


def test_verify_passes_the_canonical_shape(session):
    code, _, err = _verify(session, canonical_shape("en-US", "Europe/London"), **RESOLVED)
    assert code == 0, err


def test_verify_passes_without_values_when_none_resolved(session):
    assert _verify(session, canonical_shape())[0] == 0


def test_verify_runs_the_four_loads_of_the_contract(session):
    seen = []

    def load(workspace, env):
        seen.append((env.get("CEP_LOCALE"), env.get("CEP_TIMEZONE"), env["LANG"], env["TZ"]))
        return canonical_shape("en-US", "Europe/London")(workspace, env)
    assert _verify(session, load, **RESOLVED)[0] == 0
    probe = [s for s in seen if s[0]]
    assert len(seen) == 4 and len(probe) == 1
    assert probe[0][0] != "en-US" and probe[0][1] != "Europe/London"
    assert {s for s in seen if not s[0]} == {
        (None, None, "C.UTF-8", "UTC"), ("", "", "C.UTF-8", "UTC"), (None, None, "de_DE.UTF-8", "Asia/Tokyo")}


def _missing(ws, env):
    return [effective(None, env.get("CEP_TIMEZONE") or "Europe/London")]


def _different(ws, env):
    return [effective(env.get("CEP_LOCALE") or "en-GB", env.get("CEP_TIMEZONE") or "Europe/London")]


def _hard_coded(ws, env):
    return [effective("en-US", env.get("CEP_TIMEZONE") or "Europe/London")]


def _nullish(ws, env):
    return [effective(env.get("CEP_LOCALE", "en-US"), env.get("CEP_TIMEZONE") or "Europe/London")]


def _other_host(ws, env):
    return [effective(env.get("CEP_LOCALE") or ("en-US" if env["TZ"] == "UTC" else "ja-JP"),
                      env.get("CEP_TIMEZONE") or "Europe/London")]


def _in_context(ws, env):
    return [dict(canonical_shape("en-US", "Europe/London")(ws, env)[0], in_context_options=["locale"])]


def _one_project_wrong(ws, env):
    return canonical_shape("en-US", "Europe/London")(ws, env) + [
        effective("en-US", env.get("CEP_TIMEZONE") or "Europe/London", project="fixed")]


@pytest.mark.parametrize("load,parts", [
    (_missing, ["presents no locale", "expected 'en-US' (authoring call)"]),
    (_different, ["presents locale 'en-GB'", "expected 'en-US' (authoring call)"]),
    (_hard_coded, ["CEP_LOCALE", "presents locale 'en-US'"]),
    (_nullish, ["empty CEP_LOCALE", "presents locale ''"]),
    (_other_host, ["another host", "'ja-JP'"]),
    (_in_context, ["contextOptions", "locale"]),
    (_one_project_wrong, ["project 'fixed'", "CEP_LOCALE"]),
])
def test_verify_one_line_per_violation(session, load, parts):
    code, out, err = _verify(session, load, **RESOLVED)
    assert (code, out) == (2, "")
    lines = err.strip().splitlines()
    assert len(lines) == 1, err
    assert lines[0].startswith("playwright.config.ts: project '")
    for part in parts:
        assert part in lines[0]
    assert "locale: process.env.CEP_LOCALE || 'en-US'" in lines[0]


def test_verify_rejects_an_unresolved_value_that_is_set(session):
    code, _, err = _verify(session, canonical_shape("en-US", "Europe/London"), CEP_LOCALE="en-US")
    assert code == 2
    assert "presents timezoneId 'Europe/London'" in err and "expected none" in err
    assert "locale 'en-US'" not in err


def test_verify_allows_an_unresolved_value_that_only_reads_the_variable(session):
    """`timezoneId: process.env.CEP_TIMEZONE || undefined`: unset without the variable."""
    def load(ws, env):
        return [effective(env.get("CEP_LOCALE") or "en-US", env.get("CEP_TIMEZONE") or None)]
    assert _verify(session, load, CEP_LOCALE="en-US")[0] == 0


def test_verify_probe_value_differs_from_the_resolved_one(session):
    for locale, zone in (("fr-FR", "Pacific/Auckland"), ("pt-BR", "America/Lima")):
        assert session.mod.probe_value("locale", locale) != locale
        assert session.mod.probe_value("timezone", zone) != zone


def test_verify_config_problems(session):
    session.env(**RESOLVED).run("env")
    code, _, err = session.run("verify")
    assert code == 2 and "no playwright.config.ts" in err
    session.config(canonical_shape("en-US", "Europe/London"))
    (session.ws / "playwright.config.js").write_text("module.exports = {};\n")
    code, _, err = session.run("verify")
    assert code == 2 and "playwright.config.js" in err
    (session.ws / "playwright.config.js").unlink()
    session.config(_throws(session))
    code, _, err = session.run("verify")
    assert code == 2 and "BASE_URL is not set" in err and len(err.strip().splitlines()) == 1


def test_verify_without_record(session):
    code, _, err = session.run("verify")
    assert code == 2 and "run inside an authoring session" in err


def test_timed_out_process_group_is_killed(session, tmp_path):
    """A grandchild that survives would be a leftover Chromium (research R13)."""
    pidfile = tmp_path / "pid"
    rc, _ = session.mod.run_group(["sh", "-c", f"sleep 300 & echo $! > {pidfile}; wait"], 1,
                                  env=dict(os.environ))
    assert rc is None
    pid = int(pidfile.read_text())
    for _ in range(50):
        state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout
        if not state.strip() or state.startswith("Z"):
            return
        import time
        time.sleep(0.1)
    pytest.fail("grandchild still running")


# --- intent grammar (T032) -----------------------------------------------------

def _section(*lines):
    return "## Browser\n" + "\n".join(lines) + "\n"


def test_intent_fields(session):
    session.intent(_section("(optional)", "", "Language: en-US", "Time zone: UTC"))
    code, _, err = session.run("env")
    assert code == 0
    assert session.resolved() == ("en-US", "intent", "UTC", "intent")
    assert "check_cep: browser section of Shop.ai: language en-US, time zone UTC" in err


@pytest.mark.parametrize("lines,expected", [
    (["LANGUAGE: en-gb", "timezone: Europe/London"], ("en-GB", "Europe/London")),
    (["  Language :  en-GB  ", "TIME ZONE:Europe/London"], ("en-GB", "Europe/London")),
    (["We want British customers.", "Language: en-GB"], ("en-GB", None)),
    (["<optional, e.g.", "Language: en-US", "Time zone: UTC>", "Language: en-GB"], ("en-GB", None)),
    (["### Note", "Language: en-GB"], ("en-GB", None)),
])
def test_intent_accepted_forms(session, lines, expected):
    fields, _ = session.mod.parse_intent(_section(*lines))
    assert (fields.get("locale"), fields.get("timezone")) in (expected, ("en-gb", expected[1]))
    session.intent(_section(*lines))
    assert session.run("env")[0] == 0
    assert (session.resolved()[0], session.resolved()[2]) == expected


@pytest.mark.parametrize("line", ["Langauge: de", "- Language: de-AT", "Zone: UTC", "**Language:** de-AT",
                                  "- **Time zone**: Europe/London", "* _Language_: de", "1. Language: de"])
def test_intent_unknown_field_warns(session, line):
    session.intent(_section(line))
    code, _, err = session.run("env")
    assert code == 0 and session.resolved()[1] == "none"
    assert "warning: unknown field" in err and "misspelled?" in err


@pytest.mark.parametrize("lines,parts", [
    (["Language: de", "language: en"], ["Language", "twice"]),
    (["Time zone: UTC", "Timezone: UTC"], ["Time zone", "twice"]),
    (["Language:"], ["Language", "empty"]),
    (["Language: de_AT"], ["language 'de_AT'"]),
    (["Time zone: Europe/Wien"], ["time zone 'Europe/Wien'"]),
    (["Time zone: CET-1CEST"], ["time zone 'CET-1CEST'"]),
    (["Language: en-US (or German)"], ["language 'en-US (or German)'"]),
])
def test_intent_bad_field_is_exit_2(session, lines, parts):
    session.intent(_section(*lines))
    err = session.fails("env")
    assert "from intent" in err
    for part in parts:
        assert part in err


@pytest.mark.parametrize("section", [
    "", "## Browser\n\n## Element Hints\nLanguage: de-AT\n", "## Browser\n# Other\nLanguage: de-AT\n",
    "<see\n## Browser\nLanguage: de-AT\n>\n", "## Browsers\nLanguage: de-AT\n"])
def test_intent_no_value(session, section):
    session.intent(section)
    assert session.run("env")[0] == 0
    assert session.resolved() == (None, "none", None, "none")


@pytest.mark.parametrize("heading", ["## Browser (optional)", "## Browser:", "## Browser ##", "# Browser",
                                     "### Browser", "## **Browser**"])
def test_intent_heading_that_is_not_read_warns(session, heading):
    session.intent(heading + "\nLanguage: de-AT\n")
    code, _, err = session.run("env")
    assert code == 0 and session.resolved()[1] == "none"
    assert f"warning: heading '{heading}' is not read; write '## Browser'" in err


def test_intent_section_below_the_marker_is_ignored(session):
    session.intent(below="## Browser\nLanguage: de-AT\n")
    session.run("env")
    assert session.resolved()[1] == "none"


def test_intent_template_sets_nothing_and_warns_nothing(session):
    (session.ws / "Shop.ai").write_bytes(TEMPLATE.read_bytes())
    assert "## Browser" in TEMPLATE.read_text()
    code, _, err = session.run("env")
    assert code == 0 and "warning" not in err
    assert session.resolved() == (None, "none", None, "none")


def test_intent_crlf_and_bom(session):
    path = session.intent()
    path.write_bytes(b"\xef\xbb\xbf## Browser\r\nLanguage: en-GB\r\nTime zone: Europe/London\r\n\r\n## X\r\n")
    assert session.run("env", "--intent", path)[0] == 0
    assert session.resolved() == ("en-GB", "intent", "Europe/London", "intent")


# --- full order and session binding (T033) --------------------------------------

@pytest.mark.parametrize("top,locale,source", [
    (0, "en-GB", "intent"), (1, "fr-FR", "authoring call"), (2, "en-US", "existing test"),
    (3, "de-AT", "authoring host"), (4, None, "none")])
@pytest.mark.parametrize("kind", ["locale", "timezone"])
def test_full_order_per_value(session, top, locale, source, kind):
    zones = {"en-GB": "Europe/London", "fr-FR": "Europe/Berlin", "en-US": "UTC", "de-AT": "Europe/Vienna",
             None: None}

    def val(v):
        return v if kind == "locale" else zones[v]
    if top <= 0:
        session.intent(_section(("Language: " if kind == "locale" else "Time zone: ") + val("en-GB")))
    if top <= 1:
        session.env(**{"CEP_LOCALE" if kind == "locale" else "CEP_TIMEZONE": val("fr-FR")})
    if top <= 2:
        session.config(canonical_shape(**{kind: val("en-US")}))
    if top <= 3:
        session.env(**{"CEP_HOST_LOCALE" if kind == "locale" else "CEP_HOST_TIMEZONE": val("de-AT")})
    code, _, err = session.run("env")
    assert code == 0, err
    got = session.resolved()
    assert (got[:2] if kind == "locale" else got[2:]) == (val(locale), source)
    assert (got[2:] if kind == "locale" else got[:2]) == (None, "none")
    overridden = json.loads(session.record.read_text())["overridden"]
    assert len(overridden) == max(0, 3 - top)
    assert all(o["value_kind"] == kind for o in overridden)
    assert err.count("overrides") == len(overridden)


def test_mixed_sources(session):
    session.intent(_section("Language: de-DE"))
    session.env(CEP_TIMEZONE="Europe/Berlin", CEP_HOST_LOCALE="de-AT", CEP_HOST_TIMEZONE="Europe/Vienna")
    session.run("env")
    assert session.resolved() == ("de-DE", "intent", "Europe/Berlin", "authoring call")


def test_invalid_overridden_value_is_a_warning(session):
    session.intent(_section("Language: en-GB"))
    code, _, err = session.env(CEP_LOCALE="de_AT").run("env")
    assert code == 0
    assert "warning" in err and "'de_AT' from authoring call" in err


@pytest.mark.parametrize("source", ["existing test", "authoring host"])
def test_invalid_value_per_lower_source(session, source):
    if source == "existing test":
        session.config(_fixed(effective("de_AT")))
    else:
        session.env(CEP_HOST_LOCALE="de_AT")
    assert f"invalid language 'de_AT' from {source}" in session.fails("env")


def test_intent_discovery(session):
    path = session.intent(_section("Language: en-GB"))
    session.run("env")
    assert json.loads(session.record.read_text())["intent"] == str(path)


def test_several_intents_bind_none(session):
    session.intent(_section("Language: en-GB"), name="A")
    session.intent(_section("Language: en-GB"), name="B")
    code, _, _ = session.env(CEP_HOST_LOCALE="de-AT").run("env")
    assert code == 0
    assert json.loads(session.record.read_text())["intent"] is None
    assert session.resolved()[:2] == ("de-AT", "authoring host")


def test_missing_intent_file(session):
    assert "Nope.ai" in session.fails("env", "--intent", session.ws / "Nope.ai")


def test_null_intent_bound_later_updates_the_sources(session):
    _, out, _ = session.env(CEP_HOST_LOCALE="de-AT").run("env")
    session.apply(out)
    path = session.intent(_section("Language: de-AT"))
    code, out2, err = session.run("env", "--intent", path)
    assert (code, out2) == (0, out)
    assert session.resolved() == ("de-AT", "intent", None, "none")
    rec = json.loads(session.record.read_text())
    assert rec["intent"] == str(path)
    assert rec["inputs"]["host"]["locale"] == "de-AT" and rec["inputs"]["call"]["locale"] is None
    assert "authoring host" in err and "intent" in err


def test_null_intent_with_differing_values_is_refused(session):
    _, out, _ = session.env(CEP_HOST_LOCALE="de-AT").run("env")
    session.apply(out)
    path = session.intent(_section("Language: en-GB"))
    err = session.fails("env", "--intent", path)
    assert "de-AT" in err and "en-GB" in err and "start it again" in err


def test_record_bound_to_another_intent(session):
    session.intent(name="Y")
    session.run("env")
    path = session.intent(name="X")
    err = session.fails("env", "--intent", path)
    assert "bound to" in err and "Y.ai" in err and "X.ai" in err


def test_config_edits_in_the_session_do_not_change_the_comparison(session):
    path = session.intent()
    _, out, _ = session.env(CEP_HOST_LOCALE="de-AT").run("env")
    session.apply(out)
    session.config(canonical_shape(locale="fr-FR"))
    code, out2, _ = session.run("env", "--intent", path)
    assert (code, out2) == (0, out)
    assert session.resolved()[:2] == ("de-AT", "authoring host")


def test_undeterminable_stays_frozen(session):
    """The intent hid the problem at the start; without its value it is an error again."""
    path = session.intent(_section("Language: en-GB", "Time zone: UTC"))
    session.config(_throws(session))
    assert session.run("env")[0] == 0
    session.intent()
    assert "BASE_URL is not set" in session.fails("env", "--intent", path)
