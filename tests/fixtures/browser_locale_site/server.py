"""Fixture site that picks its language from the browser (spec 035).

    python3 server.py [PORT]          request log: $SITE_LOG, one JSON object per line

/shop    German for "Accept-Language: de…", else English
/en      always English
/banner  German, with an English cookie banner
/probe   reports what the browser presents: it requests /report?language=…&zone=…
         (navigator.language, time zone, a formatted number, the hour of a fixed
         instant), so the request log names the identity of every visit
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, urlsplit

LABELS = {
    "de": dict(title="Vignetten-Shop", login="Anmelden", user="Benutzername", password="Kennwort",
               more="Weiter zur Übersicht", hello="Willkommen, Maria", valid="Gültig ab"),
    "en": dict(title="Vignette shop", login="Sign in", user="User name", password="Password",
               more="Continue to overview", hello="Welcome, Maria", valid="Valid from"),
}
BANNER = """<div role="dialog" aria-label="Cookies" style="position:fixed;bottom:0;background:#eee;padding:20px">
We use cookies. <button onclick="this.parentNode.remove()">Accept all</button></div>"""
SHOP = """<!doctype html><html lang="{lang}"><meta charset="utf-8"><title>{title}</title><h1>{title}</h1>
<form id="f"><label>{user} <input name="u"></label> <label>{password} <input name="p" type="password"></label>
<button>{login}</button></form>
<section id="m" hidden><h2>{hello}</h2><button id="w">{more}</button>
<p id="x" hidden>{valid}: <span id="d"></span></p></section>{banner}
<script>
f.onsubmit = e => {{ e.preventDefault(); f.hidden = true; m.hidden = false; }};
w.onclick = () => {{
  d.textContent = new Intl.DateTimeFormat('{lang}', {{ dateStyle: 'medium' }}).format(new Date());
  x.hidden = false;
}};
</script></html>"""
PROBE = """<!doctype html><html lang="en"><meta charset="utf-8"><title>probe</title><pre id="out">…</pre>
<script>
const seen = {
  from: new URLSearchParams(location.search).get('from') || '',
  language: navigator.language,
  zone: Intl.DateTimeFormat().resolvedOptions().timeZone,
  number: (1234.5).toLocaleString(),
  hour: String(new Date(Date.UTC(2026, 0, 15, 12)).getHours()),
};
fetch('/report?' + new URLSearchParams(seen)).then(() => { out.textContent = 'reported'; });
</script></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        url = urlsplit(self.path)
        header = self.headers.get("Accept-Language") or ""
        with open(os.environ.get("SITE_LOG", "/home/pwuser/results/access.log"), "a") as log:
            log.write(json.dumps(dict(parse_qsl(url.query), path=url.path, header=header)) + "\n")
        if url.path in ("/shop", "/en", "/banner"):
            german = url.path == "/banner" or (url.path == "/shop" and header.lower().startswith("de"))
            lang = "de" if german else "en"
            page = SHOP.format(lang=lang, banner=BANNER if url.path == "/banner" else "", **LABELS[lang])
        elif url.path == "/probe":
            page = PROBE
        elif url.path == "/report":
            page = ""
        else:
            self.send_error(404)
            return
        body = page.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Vary", "Accept-Language")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 8765), Handler).serve_forever()
