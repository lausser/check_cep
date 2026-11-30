"""Unit tests for expand_url_template (spec 026 FR-004a, contracts/plugin-cli.md).

Single-pass placeholder expansion; path part byte-identical to 0.25.0 for
values without placeholder sequences; query values encoded once as query
values.
"""
import urllib.parse

import pytest

from conftest import _cep_mod as cep

expand_url_template = cep.expand_url_template


def legacy_0_25_0(template, values):
    """The 0.25.0 algorithm: resolve_report_url replace chain + whole-URL quote."""
    url = template
    for key in "hsilbt":
        url = url.replace("%" + key, values[key])
    return urllib.parse.quote(url, safe=":/?&=")


def vals(**kw):
    base = dict(h="web01", s="Login", i="web01__Login", l="local", b="", t="1796030520")
    base.update(kw)
    return base


# ---------------------------------------------------------------------------
# Byte identity for legacy path templates (SC-006)
# ---------------------------------------------------------------------------

LEGACY_TEMPLATES = [
    "/minisforum/check_cep/%h/%s/%t/playwright-report/index.html",
    "https://reports.example.com/%l/%b/%i/%t/index.html",
    "/site/check_cep/%h/%s/%t/",
    "%h-%s-%t",
    "/no/placeholders/at/all",
    "https://r//%b/end",
]

LEGACY_NAMES = [
    ("web01", "Login"),
    ("shop & co", "m5 price"),
    ("host#1", "svc?x=1"),
    ("Müller-GmbH", "Prüfung ü/ß"),
    ("a+b", "c=d"),
    ("100%", "%41 literal"),
    ("host with spaces", "service:colon"),
    ("<b>", "\"quoted\""),
]


@pytest.mark.parametrize("template", LEGACY_TEMPLATES)
@pytest.mark.parametrize("host,service", LEGACY_NAMES)
def test_legacy_path_templates_byte_identical(template, host, service):
    v = vals(h=host, s=service)
    assert expand_url_template(template, v) == legacy_0_25_0(template, v)


# ---------------------------------------------------------------------------
# Query values (FR-004a)
# ---------------------------------------------------------------------------

VIEWER = "/cep/thruk/cgi-bin/check_cep.cgi?host=%h&service=%s&ts=%t"


def test_contract_example():
    out = expand_url_template(VIEWER, vals(h="shop & co", s="m5 price", t="1796030520"))
    assert out == "/cep/thruk/cgi-bin/check_cep.cgi?host=shop%20%26%20co&service=m5%20price&ts=1796030520"


@pytest.mark.parametrize("value,encoded", [
    ("&", "%26"),
    ("=", "%3D"),
    ("#", "%23"),
    ("?", "%3F"),
    ("+", "%2B"),
    ("%", "%25"),
    ("/", "%2F"),
    (" ", "%20"),
    ("ü", "%C3%BC"),
    ("%41", "%2541"),
    ("plain-name_1.x~", "plain-name_1.x~"),
])
def test_query_value_encoded_once(value, encoded):
    out = expand_url_template("/v?host=%h", vals(h=value))
    assert out == "/v?host=" + encoded


@pytest.mark.parametrize("value", ["shop & co", "a=b&c=d", "x#y", "q?r", "1+1", "100%", "%41", "ü ß/€", "a%sb"])
def test_query_value_round_trip(value):
    out = expand_url_template(VIEWER, vals(h=value, s=value))
    query = urllib.parse.urlsplit(out).query
    params = urllib.parse.parse_qs(query, keep_blank_values=True)
    assert params["host"] == [value]
    assert params["service"] == [value]
    assert params["ts"] == ["1796030520"]


def test_literal_query_text_quoted_like_path():
    out = expand_url_template("/v?a=x y&b=%h&c=:/", vals(h="h"))
    assert out == "/v?a=x%20y&b=h&c=:/"


def test_no_double_encoding_of_percent():
    out = expand_url_template("/p/%h?host=%h", vals(h="50%"))
    assert out == "/p/50%25?host=50%25"
    assert "%2525" not in out


# ---------------------------------------------------------------------------
# Single pass: placeholder-like values are inserted literally
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("host", ["a%sb", "a%hb", "x%t", "%l%b%i"])
def test_placeholder_like_value_in_path_literal(host):
    out = expand_url_template("/r/%h/%s/%t/index.html", vals(h=host, s="svc"))
    assert out == "/r/" + urllib.parse.quote(host, safe=":/?&=") + "/svc/1796030520/index.html"


@pytest.mark.parametrize("host", ["a%sb", "a%hb", "x%t"])
def test_placeholder_like_value_in_query_literal(host):
    out = expand_url_template("/v?host=%h&service=%s", vals(h=host, s="svc"))
    assert out == "/v?host=" + urllib.parse.quote(host, safe="") + "&service=svc"


def test_legacy_path_regression_a_percent_s_b():
    """0.25.0 expanded %s inside the host value a second time (bug fix, CHANGES.md)."""
    v = vals(h="a%sb", s="SVC")
    template = "/site/check_cep/%h/%s/%t/playwright-report/index.html"
    assert legacy_0_25_0(template, v) == "/site/check_cep/aSVCb/SVC/1796030520/playwright-report/index.html"
    assert expand_url_template(template, v) == "/site/check_cep/a%25sb/SVC/1796030520/playwright-report/index.html"


def test_all_placeholders():
    out = expand_url_template("/x/%h/%s/%i/%l/%b/%t?h=%h&s=%s&i=%i&l=%l&b=%b&t=%t",
                              vals(b="bucket"))
    assert out == ("/x/web01/Login/web01__Login/local/bucket/1796030520"
                   "?h=web01&s=Login&i=web01__Login&l=local&b=bucket&t=1796030520")


def test_only_first_question_mark_splits():
    out = expand_url_template("/v?a=%h?b=%s", vals(h="?", s="&"))
    assert out == "/v?a=%3F?b=%26"
