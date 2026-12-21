"""Authoring host's language and time zone (spec 035 R2, FR-003a, FR-004a, FR-013)."""
import pytest

from conftest import _cep_mod as cep, make_config, make_ctx

NAMES = {"CEP_HOST_LOCALE", "CEP_HOST_TIMEZONE"}


@pytest.mark.parametrize("lang,tag", [
    ("de_AT.UTF-8", "de-AT"), ("de_AT@euro", "de-AT"), ("de_AT.ISO-8859-15@euro", "de-AT"), ("de", "de"),
    ("en_US", "en-US"), (None, None), ("", None), ("C", None), ("POSIX", None), ("C.UTF-8", None),
    ("C.utf8", None)])
def test_host_locale(lang, tag):
    assert cep.host_locale(lang) == tag


@pytest.fixture
def root(tmp_path):
    zones = tmp_path / "usr" / "share" / "zoneinfo"
    for name in ("Europe/Vienna", "Europe/Berlin", "Europe/London", "UTC", "Etc/UTC"):
        (zones / name).parent.mkdir(parents=True, exist_ok=True)
        (zones / name).write_bytes(b"TZif2")
    (zones / "tzdata.zi").write_text("# text")
    (tmp_path / "etc").mkdir()
    return tmp_path


def _localtime(root, target):
    (root / "etc" / "localtime").symlink_to(target)


def test_timezone_candidates_in_order(root):
    (root / "etc" / "timezone").write_text("Europe/London\n")
    assert cep.host_timezone(None, str(root)) == "Europe/London"
    _localtime(root, "../usr/share/zoneinfo/Europe/Berlin")
    assert cep.host_timezone(None, str(root)) == "Europe/Berlin"
    assert cep.host_timezone("", str(root)) == "Europe/Berlin"
    assert cep.host_timezone("Europe/Vienna", str(root)) == "Europe/Vienna"
    assert cep.host_timezone(":Europe/Vienna", str(root)) == "Europe/Vienna"


@pytest.mark.parametrize("tz", ["CET-1CEST", "../zoneinfo/Europe/Vienna", "Europe/../Europe/Vienna",
                                "/usr/share/zoneinfo/Europe/Vienna", "tzdata.zi", "Europe", "Europe/Wien"])
def test_unusable_tz_falls_through(root, tz):
    _localtime(root, "/usr/share/zoneinfo/Europe/Berlin")
    assert cep.host_timezone(tz, str(root)) == "Europe/Berlin"


@pytest.mark.parametrize("tree", ["posix", "right"])
def test_posix_and_right_trees_give_the_plain_name(root, tree):
    """cep_browser and the browser accept only the IANA name."""
    zones = root / "usr" / "share" / "zoneinfo"
    (zones / tree / "Europe").mkdir(parents=True)
    (zones / tree / "Europe" / "Vienna").write_bytes(b"TZif2")
    _localtime(root, f"/usr/share/zoneinfo/{tree}/Europe/Vienna")
    assert cep.host_timezone(None, str(root)) == "Europe/Vienna"
    assert cep.host_timezone(f"{tree}/UTC", str(root)) is None


@pytest.mark.parametrize("tz", ["localtime", "posixrules"])
def test_zoneinfo_files_that_are_no_names_fall_through(root, tz):
    (root / "usr" / "share" / "zoneinfo" / tz).write_bytes(b"TZif2")
    _localtime(root, "/usr/share/zoneinfo/Europe/Berlin")
    assert cep.host_timezone(tz, str(root)) == "Europe/Berlin"


def test_plain_localtime_copy_uses_etc_timezone(root):
    (root / "etc" / "localtime").write_bytes(b"TZif2")
    (root / "etc" / "timezone").write_text("Europe/Vienna\n")
    assert cep.host_timezone(None, str(root)) == "Europe/Vienna"


def test_nothing_found(root):
    assert cep.host_timezone(None, str(root)) is None
    assert cep.host_timezone("CET-1CEST", str(root)) is None


@pytest.mark.parametrize("tz", [
    "UTC", "Etc/UTC", "UCT", "Etc/UCT", "Universal", "Etc/Universal", "Zulu", "Etc/Zulu", "GMT", "Etc/GMT",
    "GMT0", "Etc/GMT0", "Greenwich", "Etc/Greenwich"])
def test_utc_counts_as_none(root, tz):
    _localtime(root, "/usr/share/zoneinfo/Europe/Berlin")
    assert cep.host_timezone(tz, str(root)) is None


@pytest.fixture
def austrian_host(monkeypatch):
    monkeypatch.setenv("LANG", "de_AT.UTF-8")
    monkeypatch.setenv("LC_ALL", "fr_FR.UTF-8")
    monkeypatch.setenv("LANGUAGE", "fr")
    monkeypatch.setattr(cep, "host_timezone", lambda tz, root="/": "Europe/Vienna")


def test_authoring_passes_the_derived_values(austrian_host, tmp_path):
    ctx = make_ctx(omd_root=str(tmp_path), config=make_config(authoring=True, shell=True))
    env = cep.build_env_vars(ctx)
    assert (env["CEP_HOST_LOCALE"], env["CEP_HOST_TIMEZONE"]) == ("de-AT", "Europe/Vienna")
    assert not {"LANG", "LC_ALL", "LANGUAGE", "TZ"} & set(env)


def test_authoring_omits_what_the_host_does_not_have(monkeypatch, tmp_path):
    monkeypatch.setenv("LANG", "C.UTF-8")
    monkeypatch.setattr(cep, "host_timezone", lambda tz, root="/": None)
    ctx = make_ctx(omd_root=str(tmp_path), config=make_config(authoring=True, shell=True))
    assert not NAMES & set(cep.build_env_vars(ctx))


@pytest.mark.parametrize("mode", [{}, {"shell": True}, {"headed": True}, {"vnc": True}])
def test_no_other_mode_forwards_anything(austrian_host, mode):
    env = cep.build_env_vars(make_ctx(config=make_config(**mode)))
    assert not (NAMES | {"LANG", "TZ", "CEP_LOCALE", "CEP_TIMEZONE"}) & set(env)
