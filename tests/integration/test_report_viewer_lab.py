"""Lab acceptance tests for the report viewer (spec 026, quickstart.md).

Run only against a prepared OMD site; skipped unless configured:

    CEP_VIEWER_BASE_URL   https://127.0.0.1:28443/minisforum
    CEP_VIEWER_ADMIN      omdadmin:PASSWORD       (role authorized_for_all_services)
    CEP_VIEWER_USER_A     cep_a:PASSWORD          (direct contact of SERVICE_A only)
    CEP_VIEWER_USER_B     cep_b:PASSWORD          (contact-group member, SERVICE_B only)
    CEP_VIEWER_SERVICE_A  host/service
    CEP_VIEWER_SERVICE_B  host/service
    CEP_VIEWER_SITE_SHELL command running a bash script as the site user,
                          e.g. "podman exec -i minisforum su - minisforum -c"
optional:
    CEP_VIEWER_ROOT_SHELL command running a bash script as root (foreign-owned
                          file for quickstart #22), e.g. "podman exec -i minisforum bash -c"
    CEP_VIEWER_DISRUPTIVE=1  stop/start the core for quickstart #9

Fixture run folders are created below the site's report root with run
epochs 1500000001.. and the hosts cep-fixture-orphan / cep-fixture-many,
and removed afterwards.
"""
import http.cookiejar
import json
import os
import re
import shlex
import ssl
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request

import pytest

BASE = os.environ.get("CEP_VIEWER_BASE_URL", "").rstrip("/")
SITE_SHELL = os.environ.get("CEP_VIEWER_SITE_SHELL", "")
ROOT_SHELL = os.environ.get("CEP_VIEWER_ROOT_SHELL", "")
REQUIRED = ["CEP_VIEWER_BASE_URL", "CEP_VIEWER_ADMIN", "CEP_VIEWER_USER_A", "CEP_VIEWER_USER_B",
            "CEP_VIEWER_SERVICE_A", "CEP_VIEWER_SERVICE_B", "CEP_VIEWER_SITE_SHELL"]

pytestmark = pytest.mark.skipif(
    any(not os.environ.get(v) for v in REQUIRED),
    reason="report viewer lab test: set " + ", ".join(REQUIRED))

SITE = urllib.parse.urlsplit(BASE).path if BASE else ""
CGI = f"{SITE}/thruk/cgi-bin/check_cep.cgi"
ORPHAN = ("cep-fixture-orphan", "cep-fixture-svc")
MANY = ("cep-fixture-many", "cep-fixture-svc")
FIX_TS = {"incomplete": 1500000001, "no_report": 1500000002, "damaged": 1500000003, "report": 1500000004}


def q(value):
    return urllib.parse.quote(value, safe="")


def service_env(name):
    host, service = os.environ.get(name, "/").split("/", 1)
    return host, service


def site_shell(script, root=False):
    cmd = shlex.split(ROOT_SHELL if root else SITE_SHELL) + [script]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=600, check=True).stdout


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Client:
    """A logged-in (or anonymous) browser session against the site."""

    def __init__(self, credentials=None, cookie=None):
        self.jar = http.cookiejar.CookieJar()
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=ctx), urllib.request.HTTPCookieProcessor(self.jar), _NoRedirect)
        self.cookie = cookie
        if credentials:
            user, password = credentials.split(":", 1)
            self.user = user
            self.request("POST", f"{SITE}/thruk/cgi-bin/login.cgi",
                         data=urllib.parse.urlencode({"login": user, "password": password, "submit": "Login"}))

    def request(self, method, path, data=None):
        url = path if path.startswith("http") else urllib.parse.urlsplit(BASE)._replace(path="", query="").geturl() + path
        req = urllib.request.Request(url, method=method, data=data.encode() if data else None)
        if self.cookie:
            req.add_header("Cookie", self.cookie)
        start = time.monotonic()
        try:
            with self.opener.open(req, timeout=60) as resp:
                body = resp.read()
                return resp.status, resp.headers, body, time.monotonic() - start
        except urllib.error.HTTPError as err:
            return err.code, err.headers, err.read(), time.monotonic() - start

    def get(self, path, follow=False):
        status, headers, body, elapsed = self.request("GET", path)
        hops = 0
        while follow and status in (301, 302, 303) and hops < 5:
            status, headers, body, elapsed = self.request("GET", headers["Location"])
            hops += 1
        return status, headers, body, elapsed

    def thruk_lists(self, host, service):
        """True when Thruk's own service list shows host/service to this user."""
        status, _, body, _ = self.get(
            f"{SITE}/thruk/r/services?host_name={q(host)}&description={q(service)}&columns=description")
        assert status == 200, body[:200]
        return len(json.loads(body)) > 0


def history_url(host, service, flag="show_history=1"):
    return f"{CGI}?host={q(host)}&service={q(service)}&{flag}"


def file_url(host, service, ts, rel):
    return f"{CGI}/{q(host)}/{q(service)}/{ts}/{rel}"


def legacy_url(host, service, ts, rel):
    return f"{SITE}/check_cep/{q(host)}/{q(service)}/{ts}/{rel}"


FIXTURE_SCRIPT = r"""
set -e
R="$OMD_ROOT/var/tmp/check_cep"
A="$R/{a_host}/{a_svc}"
mkdir -p "$A"
mk() {{ mkdir -p "$1"; }}
meta() {{ printf '{{"status":"%s","started":"%s","duration":"7.5","probe_location":"lab"}}' "$2" "$3" > "$1/test-meta.json"; }}
mk "$A/{incomplete}"
mk "$A/{no_report}"; meta "$A/{no_report}" UNKNOWN {no_report}
mk "$A/{damaged}/playwright-report"; printf '{{"status":' > "$A/{damaged}/test-meta.json"; echo '<html>x</html>' > "$A/{damaged}/playwright-report/index.html"
mk "$A/{report}/playwright-report/trace"; mk "$A/{report}/data"; meta "$A/{report}" CRITICAL {report}
echo '<html>report</html>' > "$A/{report}/playwright-report/index.html"
echo '{{"steps":[]}}' > "$A/{report}/steps.json"
printf '<html><script>fetch("../../../../status.cgi")</script></html>' > "$A/{report}/data/evil.html"
printf '<svg xmlns="http://www.w3.org/2000/svg"><script>fetch("/")</script></svg>' > "$A/{report}/data/evil.svg"
mk "$A/not-a-run"
O="$R/{o_host}/{o_svc}/1500000000"; mk "$O/playwright-report"; meta "$O" OK 1500000000; echo orphan > "$O/playwright-report/index.html"
M="$R/{m_host}/{m_svc}"; mk "$M"
now=$(date +%s)
for i in $(seq 0 1499); do
  ts=$((now - 90000 + i * 60)); d="$M/$ts"; mk "$d/playwright-report"
  meta "$d" OK "$ts"; echo r > "$d/playwright-report/index.html"
done
old=$((now - 3 * 86400))
mk "$M/$old"; meta "$M/$old" OK "$old"                                   # old complete: deleted by retention
mk "$M/$((old + 1))"                                                      # old incomplete: kept
mk "$M/$((old + 2))"; printf '{{"schema":1,"status":"UNKNOWN","exitcode":3,"summary":"UNKNOWN - old"}}' > "$M/$((old + 2))/cep-result.json"; chmod 644 "$M/$((old + 2))/cep-result.json"
T="$OMD_ROOT/tmp/cep_fixture_tests"; mk "$T"; echo '// fixture' > "$T/x.test.ts"
PLUGIN="${{CEP_VIEWER_PLUGIN:-$OMD_ROOT/local/lib/monitoring-plugins/check_cep}}"
"$PLUGIN" --host-name {m_host} --service-description {m_svc} --image localhost/cep-fixture-does-not-exist:none \
  --probe-location lab --test-source local --test-artifact "$T" --result-dest local \
  --result-dir "$R/%h/%s/%t" --report-retention 48h --timeout 60 >/dev/null 2>&1 || true
echo "old=$old"
"""

CLEANUP_SCRIPT = r"""
R="$OMD_ROOT/var/tmp/check_cep"
rm -rf "$R/{a_host}/{a_svc}/"15000000?? "$R/{a_host}/{a_svc}/not-a-run" "$R/{o_host}" "$R/{m_host}" "$OMD_ROOT/tmp/cep_fixture_tests"
"""


@pytest.fixture(scope="module")
def lab():
    a_host, a_svc = service_env("CEP_VIEWER_SERVICE_A")
    names = dict(a_host=a_host, a_svc=a_svc, o_host=ORPHAN[0], o_svc=ORPHAN[1], m_host=MANY[0], m_svc=MANY[1])
    out = site_shell(FIXTURE_SCRIPT.format(**names, **FIX_TS))
    old = int(re.search(r"old=(\d+)", out).group(1))
    if ROOT_SHELL:
        site_shell(f"""
            d="/omd/sites/$(basename {shlex.quote(SITE)})/var/tmp/check_cep/{a_host}/{a_svc}/{FIX_TS['report']}"
            cp "$d/data/evil.html" "$d/playwright-report/trace/index.html"
            chown 999:999 "$d/playwright-report/trace/index.html"
        """, root=True)
    clients = {
        "admin": Client(os.environ["CEP_VIEWER_ADMIN"]),
        "a": Client(os.environ["CEP_VIEWER_USER_A"]),
        "b": Client(os.environ["CEP_VIEWER_USER_B"]),
    }
    yield {"clients": clients, "a": (a_host, a_svc), "b": service_env("CEP_VIEWER_SERVICE_B"), "old": old}
    site_shell(CLEANUP_SCRIPT.format(**names))


def normalized(body, names):
    """Drop Thruk page-header variables that vary per request: JSON key order
    of per-process hashes, server time, and the echoed request URL."""
    text = body.decode("utf-8", "replace")
    for name in names:
        text = text.replace(q(name), "NAME").replace(name, "NAME")
    return "\n".join(l for l in text.splitlines()
                     if not re.search(r"var (initial_backends|sites|thruk_user|referer|menuState|server_time_\w+|full_uri)\b", l))


# ---------------------------------------------------------------------------
# SC-008 contact matrix, FR-018a..c (quickstart #4, #5, #6)
# ---------------------------------------------------------------------------

def test_contact_matrix_equals_thruk(lab):
    deviations = []
    for user, client in lab["clients"].items():
        for host, service in (lab["a"], lab["b"]):
            allowed = client.thruk_lists(host, service)
            # newest run of that service with a test-meta.json, via the admin
            _, _, hist, _ = lab["clients"]["admin"].get(history_url(host, service))
            ts = re.search(r"/(\d{10,12})/playwright-report/index\.html", hist.decode()).group(1)
            for url in (history_url(host, service), f"{CGI}?host={q(host)}&service={q(service)}",
                        file_url(host, service, ts, "test-meta.json"), file_url(host, service, ts, "steps.json"),
                        legacy_url(host, service, ts, "test-meta.json")):
                status = client.get(url, follow=True)[0]
                if (status == 200) != allowed:
                    deviations.append((user, host, service, url, status, allowed))
    assert deviations == []


def test_not_available_is_identical(lab):
    a = lab["clients"]["a"]
    b_host, b_svc = lab["b"]
    cases = [
        (history_url(b_host, b_svc), (b_host, b_svc)),                       # unauthorized
        (history_url("cep-no-such-host", "nosvc"), ("cep-no-such-host", "nosvc")),  # unknown
        (history_url(*ORPHAN), ORPHAN),                                       # orphaned
        (f"{CGI}?host={q(b_host)}&service={q(b_svc)}&ts=1", (b_host, b_svc)),  # forward
    ]
    responses = []
    for url, names in cases:
        status, headers, body, _ = a.get(url)
        hdrs = sorted((k.lower(), v) for k, v in headers.items() if k.lower() not in ("date", "content-length"))
        responses.append((status, hdrs, normalized(body, names)))
    assert all(r[0] == 404 for r in responses)
    assert all(r == responses[0] for r in responses[1:])
    assert b"not available" in a.get(cases[0][0])[2]


def test_orphaned_folder_only_for_admin(lab):
    assert lab["clients"]["admin"].get(history_url(*ORPHAN))[0] == 200
    assert lab["clients"]["admin"].get(file_url(*ORPHAN, 1500000000, "playwright-report/index.html"))[0] == 200
    for user in ("a", "b"):
        assert lab["clients"][user].get(history_url(*ORPHAN))[0] == 404


@pytest.mark.parametrize("flag", ["show_history=1", "show_history=", "show_history"])
def test_show_history_variants(lab, flag):
    status, _, body, _ = lab["clients"]["a"].get(history_url(*lab["a"], flag=flag))
    assert status == 200
    assert b"Report history" in body


# ---------------------------------------------------------------------------
# FR-001a / FR-006 explanatory pages (quickstart #7, #14, #20)
# ---------------------------------------------------------------------------

def test_explanatory_pages(lab):
    a = lab["clients"]["a"]
    host, svc = lab["a"]
    fwd = f"{CGI}?host={q(host)}&service={q(svc)}&ts="
    status, _, body, _ = a.get(fwd + "1000000000")
    assert status == 404 and b"This report has expired" in body and b"show_history=1" in body
    for ts in (FIX_TS["incomplete"], FIX_TS["no_report"], FIX_TS["damaged"]):
        status, _, body, _ = a.get(fwd + str(ts))
        assert status == 404 and b"No Playwright report was produced" in body and b"show_history=1" in body
    status, headers, _, _ = a.get(fwd + str(FIX_TS["report"]))
    assert status == 302
    assert headers["Location"].endswith(f"/{q(host)}/{q(svc)}/{FIX_TS['report']}/playwright-report/index.html")


def test_history_rows_for_fixture_runs(lab):
    _, _, body, _ = lab["clients"]["a"].get(history_url(*lab["a"]))
    text = body.decode()
    assert "not-a-run" not in text
    report_links = re.findall(r"/(\d+)/playwright-report/index\.html", text)
    assert str(FIX_TS["report"]) in report_links
    for ts in (FIX_TS["incomplete"], FIX_TS["no_report"], FIX_TS["damaged"]):
        assert str(ts) not in report_links


# ---------------------------------------------------------------------------
# FR-018 login (quickstart #8)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("cookie", [None, "thruk_auth=0123456789abcdef0123456789abcdef"])
def test_login_redirect_keeps_path_and_query(lab, cookie):
    url = history_url(*lab["a"])
    status, headers, _, _ = Client(cookie=cookie).get(url)
    assert status in (302, 303)
    location = urllib.parse.unquote(headers["Location"])
    assert "login.cgi" in location
    assert url.lstrip("/").split("?")[0] in location
    assert "show_history=1" in location


# ---------------------------------------------------------------------------
# FR-018a fail closed (quickstart #9), disruptive
# ---------------------------------------------------------------------------

@pytest.mark.skipif(os.environ.get("CEP_VIEWER_DISRUPTIVE") != "1", reason="set CEP_VIEWER_DISRUPTIVE=1")
def test_fail_closed_when_core_is_down(lab):
    site_shell("omd stop naemon >/dev/null 2>&1; true")
    try:
        status, _, body, _ = lab["clients"]["a"].get(history_url(*lab["a"]))
        assert status == 503 and b"Authorization could not be checked" in body
        assert lab["clients"]["admin"].get(history_url(*lab["a"]))[0] == 200
    finally:
        site_shell("omd start naemon >/dev/null 2>&1; true")


# ---------------------------------------------------------------------------
# FR-015/016/018c hostile input and methods (quickstart #10, #17), SC-004
# ---------------------------------------------------------------------------

PAYLOADS = ["..", "%2e%2e", "%252e%252e", "%2F", "%252F", "%2Fetc%2Fpasswd", "%3Cscript%3Ealert(1)%3C%2Fscript%3E",
            "%25", "%C3%BC", "a%20b", "%00", "%5C..%5C"]


@pytest.mark.parametrize("payload", PAYLOADS)
def test_payloads_never_leak(lab, payload):
    admin = lab["clients"]["admin"]
    host, svc = lab["a"]
    urls = [f"{CGI}?host={payload}&service={q(svc)}&show_history=1",
            f"{CGI}?host={q(host)}&service={payload}&ts={payload}",
            f"{CGI}/{payload}/{q(svc)}/{FIX_TS['report']}/test-meta.json",
            f"{CGI}/{q(host)}/{q(svc)}/{FIX_TS['report']}/{payload}/test-meta.json",
            f"{CGI}/{q(host)}/{q(svc)}/{FIX_TS['report']}/data/{payload}",
            f"{SITE}/check_cep/{payload}/{q(svc)}/{FIX_TS['report']}/test-meta.json"]
    for url in urls:
        status, _, body, _ = admin.get(url, follow=True)
        assert status in (200, 400, 403, 404), url
        assert b"root:x:0:0" not in body, url
        assert b"<script>alert(1)</script>" not in body, url
        if status == 200 and "show_history" not in url:
            pytest.fail(f"payload served content: {url}")


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE"])
def test_other_methods_refused(lab, method):
    host, svc = lab["a"]
    for url in (history_url(host, svc), file_url(host, svc, FIX_TS["report"], "test-meta.json"),
                legacy_url(host, svc, FIX_TS["report"], "test-meta.json")):
        status, headers, _, _ = lab["clients"]["admin"].request(method, url)
        assert status == 405, (method, url)
        assert "Location" not in headers


@pytest.mark.parametrize("rel", ["playwright-report/index.html", "test-meta.json", "data/evil.svg"])
def test_legacy_and_new_url_equivalent(lab, rel):
    admin = lab["clients"]["admin"]
    host, svc = lab["a"]
    status, headers, _, _ = admin.get(legacy_url(host, svc, FIX_TS["report"], rel))
    assert status == 302
    assert headers["Location"].endswith(file_url(host, svc, FIX_TS["report"], rel))
    assert admin.get(legacy_url(host, svc, FIX_TS["report"], rel), follow=True)[2] == \
        admin.get(file_url(host, svc, FIX_TS["report"], rel))[2]


# ---------------------------------------------------------------------------
# Active content policy (research.md R-10, quickstart #15, #22)
# ---------------------------------------------------------------------------

def _csp(headers):
    return ",".join(headers.get_all("Content-Security-Policy") or [])


def test_attachments_sandboxed(lab):
    admin = lab["clients"]["admin"]
    host, svc = lab["a"]
    for rel in ("data/evil.html", "data/evil.svg"):
        status, headers, _, _ = admin.get(file_url(host, svc, FIX_TS["report"], rel))
        assert status == 200
        assert re.search(r"(^|[,;]\s*)sandbox\b", _csp(headers)), rel
        assert headers["X-Content-Type-Options"] == "nosniff"
        assert "no-store" in headers["Cache-Control"]
    status, headers, _, _ = admin.get(file_url(host, svc, FIX_TS["report"], "playwright-report/index.html"))
    assert status == 200 and not re.search(r"(^|[,;]\s*)sandbox\b", _csp(headers))


@pytest.mark.skipif(not ROOT_SHELL, reason="needs CEP_VIEWER_ROOT_SHELL to create a foreign-owned file")
def test_foreign_owned_playwright_page_sandboxed(lab):
    status, headers, _, _ = lab["clients"]["admin"].get(
        file_url(*lab["a"], FIX_TS["report"], "playwright-report/trace/index.html"))
    assert status == 200
    assert re.search(r"(^|[,;]\s*)sandbox\b", _csp(headers))


# ---------------------------------------------------------------------------
# SC-003 and "Incomplete runs and retention" (quickstart #11)
# ---------------------------------------------------------------------------

def test_history_of_1500_runs_after_retention(lab):
    status, _, body, elapsed = lab["clients"]["admin"].get(history_url(*MANY))
    assert status == 200
    assert elapsed < 2.0, f"history took {elapsed:.2f}s"
    text = body.decode()
    rows = re.findall(r"<tr>\s*<td class=\"whitespace-nowrap\">", text)
    # 1,500 complete + old incomplete + old final-only + the plugin's own UNKNOWN run
    assert len(rows) == 1503
    old = lab["old"]
    assert f"/{old}/" not in text                    # old complete run deleted by retention
    assert text.count("state PENDING") == 1          # old incomplete run listed
    assert text.count("state UNKNOWN") == 2          # old final-only + plugin's own run
