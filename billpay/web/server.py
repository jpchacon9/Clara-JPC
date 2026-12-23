"""Web app: the same engine as the CLI behind a small JSON API and one page.

Standard library only (http.server). Security choices:

* Basic-auth when APP_USER and APP_PASS are set (prod). Compared in constant time.
  /healthz stays open for the platform's health check.
* Uploads: a ZIP sent as the request body. Size limited before reading, only the
  eight expected file names are extracted (by base name, so "../" paths cannot
  escape), total uncompressed size is capped (zip bombs), nothing in it is executed,
  and it is processed in a temporary directory that is deleted at once.
* Uploaded datasets live in memory only, at most MAX_DATASETS at a time.
* Security headers on every response; strict Content-Security-Policy.
* Logs carry method, route and status only, never company data.
"""
import base64
import hmac
import io as _io
import json
import mimetypes
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("image/svg+xml", ".svg")
import os
import sys
import tempfile
import threading
import time
import uuid
import zipfile
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from ..io import FILES, DataError, load_folder
from ..review import COLUMNS, STATES, review

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
MAX_UPLOAD = 20 * 1024 * 1024          # compressed bytes
MAX_UNCOMPRESSED = 200 * 1024 * 1024   # total bytes after extraction
MAX_MEMBERS = 64
MAX_DATASETS = 4                        # default + 3 uploads

HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
    "Content-Security-Policy": ("default-src 'self'; script-src 'self'; style-src 'self'; "
                                "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; "
                                "base-uri 'none'; form-action 'none'"),
}


def _jsonable(value):
    from datetime import date, datetime
    from decimal import Decimal
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat(sep=" ") if isinstance(value, datetime) else value.isoformat()
    if isinstance(value, (set, tuple)):
        return list(value)
    raise TypeError(type(value).__name__)


API_VERSION = 4   # bumped when routes change; the page warns if the server is older
LANG = threading.local()   # per-request language ("es" default, "en" on ?lang=en)


def _web_text(value):
    """Generated server copy in the request's language (Spanish first, English on request).

    The engine writes English; Spanish is produced by billpay.i18n. Translation never
    touches ids, codes or numbers, and never the five review columns.
    """
    if getattr(LANG, "value", "es") == "en":
        return value
    from ..i18n import localize
    return localize(value, "es")


def _client_key(handler):
    """Rate-limit key: the client address. Behind one reverse proxy (EasyPanel) the last
    X-Forwarded-For entry is the one the proxy wrote; earlier entries are client-supplied.
    The daily cap applies across all keys, so a spoofed key cannot raise the total cost."""
    forwarded = [x.strip() for x in handler.headers.get("X-Forwarded-For", "").split(",") if x.strip()]
    return forwarded[-1] if forwarded else handler.client_address[0]


_GZ = {}


def _gzip(body):
    """gzip with a small cache keyed by content (static files repeat; JSON mostly does too)."""
    import gzip
    import hashlib
    key = hashlib.sha1(body).digest()
    hit = _GZ.get(key)
    if hit is None:
        hit = gzip.compress(body, 6)
        if len(_GZ) > 256:
            _GZ.clear()
        _GZ[key] = hit
    return hit


PUBLIC_BIND = False      # set by serve(): True when listening beyond loopback (prod)
MIN_PASSWORD = 12
LOCKED_REASONS = {
    "locked_missing": "locked: this server is public and APP_USER / APP_PASS are not set",
    "locked_weak": "locked: APP_PASS must have at least %d characters" % MIN_PASSWORD,
}


def auth_mode():
    """on: basic-auth required. off: local only, no auth. locked_*: public without good
    credentials, so every route but /healthz answers 503 (fail closed)."""
    user, password = os.environ.get("APP_USER"), os.environ.get("APP_PASS")
    if user and password:
        return "on" if len(password) >= MIN_PASSWORD else "locked_weak"
    if PUBLIC_BIND and os.environ.get("ALLOW_PUBLIC_NO_AUTH") != "1":
        return "locked_missing"
    return "off"


class FailedLogins:
    """At most `limit` failed sign-ins per client in `window` seconds; then 429."""

    def __init__(self, limit=10, window=900):
        self.limit, self.window = limit, window
        self.lock = threading.Lock()
        self.hits = {}

    def _recent(self, key, now):
        return [t for t in self.hits.get(key, []) if now - t < self.window]

    def allowed(self, key):
        with self.lock:
            return len(self._recent(key, time.time())) < self.limit

    def fail(self, key):
        now = time.time()
        with self.lock:
            hits = self._recent(key, now)
            hits.append(now)
            self.hits[key] = hits
            if len(self.hits) > 5000:   # bound memory under a spray of addresses
                self.hits = {k: v for k, v in self.hits.items() if self._recent(k, now)}


FAILED_LOGINS = FailedLogins()

class Sessions:
    """Signed-in browsers: a random token in an HttpOnly, SameSite=Strict cookie, kept in
    memory with an expiry (a restart signs everyone out, which is fine for this app)."""
    COOKIE = "bp_session"
    TTL = 12 * 3600

    def __init__(self):
        self.lock = threading.Lock()
        self.tokens = {}

    def create(self):
        import secrets
        token = secrets.token_urlsafe(32)
        now = time.time()
        with self.lock:
            self.tokens = {t: exp for t, exp in self.tokens.items() if exp > now}
            if len(self.tokens) > 2000:
                self.tokens.pop(min(self.tokens, key=self.tokens.get))
            self.tokens[token] = now + self.TTL
        return token

    def valid(self, token):
        if not token:
            return False
        with self.lock:
            exp = self.tokens.get(token)
            if exp is None or exp < time.time():
                self.tokens.pop(token, None)
                return False
            return True

    def drop(self, token):
        with self.lock:
            self.tokens.pop(token, None)


SESSIONS = Sessions()


def _cookie(handler, name):
    for part in handler.headers.get("Cookie", "").split(";"):
        k, _, v = part.strip().partition("=")
        if k == name:
            return v
    return None


PUBLIC_STATIC = {"gate.css", "login.css", "login.js", "clara-logo.svg", "favicon.svg",
                 "vendor/fonts/geist.woff2", "vendor/fonts/source-serif-4.woff2"}
GATE_TEXT = {
    "locked": ("Acceso cerrado", "Este servidor está cerrado por seguridad.",
               "Es público y todavía no tiene usuario y contraseña configurados, así que no entrega ningún dato. "
               "Quien lo administra debe definir APP_USER y APP_PASS (12 caracteres o más) y volver a desplegar.",
               "Access closed · this public server has no credentials yet, so it serves no data."),
    "signin": ("Acceso restringido", "Necesitas usuario y contraseña.",
               "Este radar contiene datos del caso de BillPay México. Recarga la página para que el navegador "
               "te pida las credenciales.",
               "Restricted · reload the page to sign in."),
    "throttled": ("Demasiados intentos", "Pausamos el acceso desde tu conexión.",
                  "Hubo 10 intentos fallidos en 15 minutos. Espera 15 minutos y vuelve a intentarlo.",
                  "Too many failed sign-ins · try again in 15 minutes."),
}


def _gate(kind):
    """The sign-in screens (closed, sign in, too many tries): static text, no data, no script."""
    title, head, body, en = GATE_TEXT[kind]
    return ("<!DOCTYPE html><html lang=\"es\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            "<title>Clara · %s</title><link rel=\"icon\" href=\"/static/favicon.svg\" type=\"image/svg+xml\">"
            "<link rel=\"stylesheet\" href=\"/static/gate.css\"></head><body class=\"gate %s\">"
            "<main><img src=\"/static/clara-logo.svg\" alt=\"Clara\" width=\"120\" height=\"24\">"
            "<div class=\"lock\" aria-hidden=\"true\"><svg viewBox=\"0 0 24 24\"><rect x=\"5\" y=\"10.5\" width=\"14\" height=\"10\" rx=\"2.5\"/>"
            "<path d=\"M8 10.5V8a4 4 0 0 1 8 0v2.5\"/></svg></div>"
            "<p class=\"tag\">%s</p><h1>%s</h1><p>%s</p><p class=\"en\">%s</p>"
            "<footer>BillPay México · Radar de retención · caso de estudio, no es un producto oficial de Clara</footer>"
            "</main></body></html>") % (title, kind, title, head, body, en)


COPILOT_LIMIT = None


def _copilot_limiter():
    global COPILOT_LIMIT
    if COPILOT_LIMIT is None:
        from ..copilot import RateLimiter
        COPILOT_LIMIT = RateLimiter()
    return COPILOT_LIMIT


class State:
    """One dataset and everything computed from it, computed lazily and cached."""

    def __init__(self, ds, label):
        self.ds = ds
        self.label = label
        self.lock = threading.Lock()
        self.cache = {}
        self.cache_locks = {}
        self.rows = review(ds)
        self.by_id = {r.company_id: r for r in self.rows}

    def cached(self, key, fn):
        with self.lock:
            if key in self.cache:
                return self.cache[key]
            key_lock = self.cache_locks.setdefault(key, threading.Lock())
        # A slow first calculation (for example the matching replay) must not
        # hold the dataset-wide lock and stall unrelated API requests.
        with key_lock:
            with self.lock:
                if key in self.cache:
                    return self.cache[key]
            value = fn()
            with self.lock:
                self.cache[key] = value
                self.cache_locks.pop(key, None)
            return value

    def summary(self):
        counts = {s: sum(1 for r in self.rows if r.retention_state == s) for s in STATES}
        return {"label": self.label, "companies": len(self.rows), "states": counts,
                "files": self.ds.summary(), "warnings": self.ds.warnings}

    def review_json(self):
        out = []
        for r in self.rows:
            row = r.as_csv()
            c = self.ds_company(r.company_id)
            row.update({
                "reasons": r.reasons,
                "acquisition_channel": c.get("acquisition_channel", ""),
                "offer_code": c.get("offer_code", ""),
                "employee_band": c.get("employee_band", ""),
                "finance_team_size": c.get("finance_team_size"),
                "erp_type": c.get("erp_type", ""),
                "industry": c.get("industry", ""),
            })
            out.append(row)
        return out

    def ds_company(self, cid):
        if "companies" not in self.cache:
            self.cache["companies"] = {c["company_id"]: c for c in self.ds.companies}
        return self.cache["companies"].get(cid, {})

    def review_csv(self):
        buf = _io.StringIO()
        import csv
        w = csv.DictWriter(buf, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        for r in self.rows:
            w.writerow(r.as_csv())
        return buf.getvalue()


class Registry:
    def __init__(self):
        self.lock = threading.Lock()
        self.items = OrderedDict()

    def put(self, key, state):
        with self.lock:
            self.items[key] = state
            self.items.move_to_end(key)
            while len(self.items) > MAX_DATASETS:
                for k in list(self.items):
                    if k != "default":
                        del self.items[k]
                        break

    def get(self, key):
        with self.lock:
            return self.items.get(key or "default")


REGISTRY = Registry()


def extract_zip(raw: bytes, dest: str) -> list:
    """Extract only the eight expected CSV files from a ZIP into dest. Returns names."""
    try:
        zf = zipfile.ZipFile(_io.BytesIO(raw))
    except zipfile.BadZipFile:
        raise DataError("the upload is not a valid ZIP file")
    members = zf.infolist()
    if len(members) > MAX_MEMBERS:
        raise DataError("the ZIP has too many entries (%d)" % len(members))
    wanted = set(FILES.values())
    total = 0
    found = {}
    for m in members:
        if m.is_dir():
            continue
        base = os.path.basename(m.filename.replace("\\", "/")).lower()
        if base not in wanted or base.startswith("."):
            continue
        if base in found:
            raise DataError("the ZIP contains %s more than once" % base)
        total += m.file_size
        if total > MAX_UNCOMPRESSED:
            raise DataError("the ZIP expands beyond %d MB" % (MAX_UNCOMPRESSED // 2**20))
        found[base] = m
    for base, m in found.items():
        written = 0
        with zf.open(m) as src, open(os.path.join(dest, base), "wb") as out:
            while True:
                chunk = src.read(1 << 16)
                if not chunk:
                    break
                written += len(chunk)
                if written > MAX_UNCOMPRESSED:  # header sizes can lie
                    raise DataError("the ZIP expands beyond the limit")
                out.write(chunk)
    return sorted(found)


class Handler(BaseHTTPRequestHandler):
    server_version = "billpay"
    sys_version = ""

    # ---- plumbing -------------------------------------------------------
    def log_message(self, fmt, *args):
        pass  # replaced by _log, which never prints company data

    def _log(self, status):
        route = urlparse(self.path).path.split("/")
        route = "/".join(route[:3])
        sys.stderr.write("%s %s %s %d\n" % (time.strftime("%H:%M:%S"), self.command, route, status))

    def _send(self, status, body, ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        extra = dict(extra or {})
        # Compress text over ~1 KB when the client accepts it (ECharts alone drops from ~1 MB to ~330 KB).
        if (len(body) > 1024 and "gzip" in self.headers.get("Accept-Encoding", "")
                and (ctype.startswith(("text/", "application/json", "application/javascript", "image/svg"))
                     or "javascript" in ctype)):
            body = _gzip(body)
            extra["Content-Encoding"] = "gzip"
            extra["Vary"] = "Accept-Encoding"
        if self.headers.get("X-Forwarded-Proto", "") == "https":
            extra["Strict-Transport-Security"] = "max-age=31536000"
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in HEADERS.items():
            if k == "Cache-Control" and "Cache-Control" in extra:
                continue
            self.send_header(k, v)
        for k, v in extra.items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)
        self._log(status)

    def _json(self, obj, status=200):
        self._send(status, json.dumps(obj, default=_jsonable))

    def _error(self, status, message):
        self._json({"error": message}, status)

    def _authorized(self):
        mode = auth_mode()
        if mode == "off":
            return True
        if mode != "on":
            return False
        key = _client_key(self)
        if not FAILED_LOGINS.allowed(key):
            return False
        if SESSIONS.valid(_cookie(self, Sessions.COOKIE)):
            return True
        user, password = os.environ.get("APP_USER"), os.environ.get("APP_PASS")
        header = self.headers.get("Authorization", "")
        if not header.startswith("Basic "):
            return False
        try:
            given = base64.b64decode(header[6:]).decode("utf-8")
        except Exception:
            FAILED_LOGINS.fail(key)
            return False
        expected = "%s:%s" % (user, password)
        if hmac.compare_digest(given.encode(), expected.encode()):
            return True
        FAILED_LOGINS.fail(key)
        return False

    def _deny(self):
        mode = auth_mode()
        html = "text/html" in self.headers.get("Accept", "") and not self.path.startswith("/api/")
        if mode != "on" and mode != "off":
            # Fail closed: a public server without good credentials serves nothing.
            if html:
                return self._send(503, _gate("locked"), "text/html; charset=utf-8")
            return self._send(503, json.dumps({"error": LOCKED_REASONS[mode]}), "application/json; charset=utf-8")
        if not FAILED_LOGINS.allowed(_client_key(self)):
            extra = {"Retry-After": str(FAILED_LOGINS.window)}
            if html:
                return self._static("login.html", status=429)
            return self._send(429, '{"error": "too many failed sign-ins; try again in 15 minutes"}', extra=extra)
        # No WWW-Authenticate header: browsers get the sign-in screen, never the native popup.
        # Scripts and CI can still send Basic credentials up front (curl -u).
        if html:
            return self._static("login.html", status=401)
        self._send(401, '{"error": "authentication required"}')

    # ---- routes -----------------------------------------------------------
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        url = urlparse(self.path)
        path = url.path
        if path == "/healthz":
            return self._send(200, "ok", "text/plain; charset=utf-8")
        if path.startswith("/static/") and path[len("/static/"):] in PUBLIC_STATIC:
            return self._static(path[len("/static/"):])   # the sign-in screen's own look; no data
        if not self._authorized():
            return self._deny()
        q = parse_qs(url.query)
        LANG.value = "en" if (q.get("lang") or ["es"])[0] == "en" else "es"
        state = REGISTRY.get((q.get("ds") or ["default"])[0])
        try:
            if path in ("/", "/index.html"):
                return self._static("index.html")
            if path.startswith("/static/"):
                return self._static(path[len("/static/"):])
            if state is None:
                return self._error(404, "dataset not found (uploads are kept in memory only)")
            if path == "/api/summary":
                return self._json(_web_text(state.summary()))
            if path == "/api/story":
                from ..story import portfolio_story
                return self._json(state.cached("portfolio_story", lambda: portfolio_story(state.ds)))
            if path == "/api/copilot/status":
                from ..openai_copilot import status
                from ..copilot import status as claude_status
                out = status()                      # top level: the company copilot (OpenAI)
                out["portfolio"] = claude_status()  # the portfolio copilot (Claude)
                return self._json(out)
            if path == "/api/review":
                return self._json(_web_text(state.cached("review_json", state.review_json)))
            if path == "/api/review.csv":
                return self._send(200, state.review_csv(), "text/csv; charset=utf-8",
                                  {"Content-Disposition": 'attachment; filename="company_review.csv"'})
            if path.startswith("/api/company/"):
                cid = unquote(path[len("/api/company/"):]).strip().upper()
                return self._company(state, cid)
            if path.startswith("/api/suggestions/"):
                cid = unquote(path[len("/api/suggestions/"):]).strip().upper()
                from ..matching import suggest_for_company
                return self._json(_web_text(suggest_for_company(state.ds, cid, ctx=self._ctx(state))))
            if path == "/api/atrisk":
                from ..atrisk import at_risk
                return self._json(_web_text(state.cached(
                    "atrisk", lambda: at_risk(state.ds, ctx=self._ctx(state)))))
            if path == "/api/retention":
                from ..analysis import retention_curves
                return self._json(_web_text(state.cached("retention", lambda: retention_curves(state.ds))))
            if path == "/api/findings":
                from ..analysis import key_findings
                return self._json(_web_text(state.cached("findings", lambda: key_findings(state.ds))))
            if path == "/api/decision":
                from ..analysis import decision_snapshot
                return self._json(state.cached("decision_snapshot", lambda: decision_snapshot(state.ds)))
            if path == "/api/evals":
                from ..matching import backtest
                return self._json(_web_text(state.cached(
                    "evals", lambda: backtest(state.ds, ctx=self._ctx(state)))))
            if path == "/api/risk":
                from ..risk import build as risk_build
                r = state.cached("risk", lambda: risk_build(state.ds))
                levels = {}
                for sc in r["scores"].values():
                    key = (sc["state"], sc["level"])
                    levels[key] = levels.get(key, 0) + 1
                # The model card and a summary; one company's score is /api/risk/<id>.
                return self._json({"model": r["model"], "n_scored": len(r["scores"]),
                                   "levels_by_state": [{"state": k[0], "level": k[1], "n": v}
                                                       for k, v in sorted(levels.items())]})
            if path.startswith("/api/risk/"):
                from ..risk import build as risk_build
                cid = path.rsplit("/", 1)[1]
                r = state.cached("risk", lambda: risk_build(state.ds))
                if cid not in r["scores"]:
                    return self._error(404, "no score for this company (under 30 days of history or unknown)")
                return self._json(r["scores"][cid])
            if path == "/api/alerts":
                from ..alerts import build as alerts_build, digest
                r = state.cached("alerts", lambda: alerts_build(state.ds, ctx=self._ctx(state)))
                out = dict(r)
                out["digest"] = digest(r, LANG.value, 15)
                return self._json(out)
            if path == "/api/simulate":
                from ..simulator import BOUNDS, simulate
                levers = {k: v[0][:24] for k, v in q.items() if k in BOUNDS and v}
                if not levers:
                    return self._json(state.cached("simulate_default", lambda: simulate(state.ds)))
                return self._json(simulate(state.ds, levers))
            if path == "/api/highlights":
                from ..highlights import SEGMENTS, build as highlights
                seg = (q.get("segment") or ["all"])[0]
                seg = seg if seg in SEGMENTS else "all"
                return self._json(state.cached("highlights:%s:%s" % (seg, LANG.value),
                                               lambda: highlights(state.ds, seg, LANG.value)))
            if path == "/api/session":
                return self._json({"auth": auth_mode() == "on",
                                   "session": SESSIONS.valid(_cookie(self, Sessions.COOKIE))})
            if path == "/api/version":
                return self._json({"api": API_VERSION})
            if path == "/api/tripwires":
                from ..tripwires import build as tw_build
                return self._json(state.cached("tripwires", lambda: tw_build(state.ds)))
            if path == "/api/incident/examples":
                from ..incident import examples
                return self._json({"examples": state.cached("incident_examples", lambda: examples(state.ds))})
            if path == "/api/incident":
                from ..incident import lookup
                return self._json(lookup(state.ds, (q.get("q") or [""])[0][:80], LANG.value))
            if path == "/api/whatif/cuts":
                from ..whatif import cuts
                return self._json({"cuts": cuts(LANG.value)})
            if path == "/api/whatif":
                from ..whatif import EDITABLE, WhatIfError, run
                changes = {k: v[0][:80] for k, v in q.items() if k in EDITABLE and v}
                try:
                    out = run(state.ds, changes)
                    if LANG.value != "en":
                        from ..i18n import translate
                        for m in out["moved"]:
                            m["why_before"] = translate(m["why_before"], "es")
                            m["why_after"] = translate(m["why_after"], "es")
                    return self._json(out)
                except WhatIfError as exc:
                    return self._error(400, str(exc))
            if path == "/api/synth":
                return self._synth(q)
            if path == "/api/data-quality":
                from ..quality import report
                return self._json(state.cached("data_quality", lambda: report(state.ds)))
            if path == "/api/experiment/retention":
                from ..experiment import retention_plan
                seed = (q.get("seed") or ["clara-retention-v1"])[0][:80]
                if seed == "clara-retention-v1":   # only the default plan is cached: any
                    return self._json(state.cached(  # other seed would grow memory per request
                        "experiment:" + seed, lambda: retention_plan(state.ds, seed)))
                return self._json(retention_plan(state.ds, seed))
            return self._error(404, "not found")
        except Exception as exc:  # never leak a traceback to the browser
            sys.stderr.write("error on %s: %s: %s\n" % (path.split("/")[1:3], type(exc).__name__, exc))
            return self._error(500, "internal error: %s" % type(exc).__name__)

    def _synth(self, q):
        """Build an unseen packet from the case packet, load it as a dataset, and check
        that every kept company's five columns are unchanged."""
        from .. import synth
        try:
            seed = max(0, min(9999, int((q.get("seed") or ["7"])[0][:6])))
        except ValueError:
            seed = 7
        source = REGISTRY.get("default")
        with tempfile.TemporaryDirectory(prefix="billpay-synth-") as tmp:
            info = synth.build(source.ds.folder, tmp, seed=seed)
            ds = load_folder(tmp)
            check = synth.check(source.ds, ds, info["company_map"])
            state = State(ds, "synthetic packet, seed %d" % seed)
        key = uuid.uuid4().hex[:12]
        REGISTRY.put(key, state)
        out = state.summary()
        out.update({"ds": key, "seed": seed, "companies": info["companies"], "of": info["of"],
                    "rows": info["rows"], "check": {k: v for k, v in check.items() if k != "differences"},
                    "differences": check["differences"][:10],
                    "sample_ids": sorted(info["company_map"].items())[:5]})
        return self._json(out)

    @staticmethod
    def _ctx(state):
        """Matching context (indexes, minutes per link), built once per dataset."""
        if "ctx" not in state.cache:
            from ..matching import get_context
            ctx = get_context(state.ds)
            with state.lock:
                state.cache.setdefault("ctx", ctx)
        return state.cache["ctx"]

    def _company(self, state, cid):
        if cid not in state.by_id:
            return self._error(404, "company %s is not in this dataset" % cid[:40])
        from ..company import company_data
        return self._json(_web_text(company_data(state.ds, cid, ctx=self._ctx(state))))

    def _static(self, name, status=200):
        name = os.path.normpath(name).lstrip("/\\")
        full = os.path.join(STATIC, name)
        if not full.startswith(STATIC + os.sep) or not os.path.isfile(full):
            return self._error(404, "not found")
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        extra = {"Cache-Control": "private, max-age=86400"} if name.startswith("vendor" + os.sep) else None
        with open(full, "rb") as f:
            return self._send(status, f.read(), ctype, extra)

    def _session_cookie(self, token, max_age):
        secure = "; Secure" if self.headers.get("X-Forwarded-Proto", "") == "https" else ""
        return "%s=%s; Path=/; Max-Age=%d; HttpOnly; SameSite=Strict%s" % (Sessions.COOKIE, token, max_age, secure)

    def _login(self):
        mode = auth_mode()
        if mode == "off":
            return self._send(200, '{"ok": true, "auth": "off"}')
        if mode != "on":
            return self._send(503, json.dumps({"error": "locked", "reason": LOCKED_REASONS[mode]}))
        # Same-origin only: a page on another site cannot sign a visitor in here.
        origin = self.headers.get("Origin")
        if origin and urlparse(origin).netloc != self.headers.get("Host", ""):
            return self._send(403, '{"error": "cross-origin sign-in refused"}')
        key = _client_key(self)
        if not FAILED_LOGINS.allowed(key):
            return self._send(429, json.dumps({"error": "throttled", "retry_after": FAILED_LOGINS.window}),
                              extra={"Retry-After": str(FAILED_LOGINS.window)})
        try:
            length = min(int(self.headers.get("Content-Length") or 0), 4096)
            payload = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            given_user, given_pass = str(payload.get("user", "")), str(payload.get("password", ""))
        except Exception:
            return self._send(400, '{"error": "bad request"}')
        user, password = os.environ.get("APP_USER", ""), os.environ.get("APP_PASS", "")
        ok_user = hmac.compare_digest(given_user.encode(), user.encode())
        ok_pass = hmac.compare_digest(given_pass.encode(), password.encode())
        if ok_user and ok_pass:
            token = SESSIONS.create()
            return self._send(200, '{"ok": true}', extra={"Set-Cookie": self._session_cookie(token, Sessions.TTL)})
        FAILED_LOGINS.fail(key)
        time.sleep(0.4)   # slows guessing a little more
        if not FAILED_LOGINS.allowed(key):
            return self._send(429, json.dumps({"error": "throttled", "retry_after": FAILED_LOGINS.window}),
                              extra={"Retry-After": str(FAILED_LOGINS.window)})
        left = FAILED_LOGINS.limit - len(FAILED_LOGINS._recent(key, time.time()))
        return self._send(401, json.dumps({"error": "invalid", "left": left}))

    def do_POST(self):
        url = urlparse(self.path)
        if url.path == "/auth/login":
            return self._login()
        if url.path == "/auth/logout":
            SESSIONS.drop(_cookie(self, Sessions.COOKIE))
            return self._send(200, '{"ok": true}', extra={"Set-Cookie": self._session_cookie("", 0)})
        if not self._authorized():
            return self._deny()
        LANG.value = "en" if (parse_qs(url.query).get("lang") or ["es"])[0] == "en" else "es"
        if url.path in ("/api/copilot/explain", "/api/copilot/ask"):
            if not _copilot_limiter().allow(_client_key(self)):
                return self._error(429, "too many copilot requests; try again in a few minutes"
                                   if LANG.value == "en" else
                                   "demasiadas consultas al copiloto; intenta en unos minutos")
            if url.path == "/api/copilot/ask":
                return self._copilot_ask(url)
            return self._copilot_explain(url)
        if url.path != "/api/upload":
            return self._error(404, "not found")
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self._error(400, "bad Content-Length")
        if length <= 0:
            return self._error(400, "send the ZIP as the request body")
        if length > MAX_UPLOAD:
            return self._error(413, "the ZIP is larger than %d MB" % (MAX_UPLOAD // 2**20))
        raw = self.rfile.read(length)
        tmp = None
        try:
            with tempfile.TemporaryDirectory(prefix="billpay-") as tmp:
                names = extract_zip(raw, tmp)
                ds = load_folder(tmp)
                state = State(ds, "upload")
            key = uuid.uuid4().hex[:12]
            REGISTRY.put(key, state)
            out = state.summary()
            out.update({"ds": key, "files_found": names})
            return self._json(out)
        except DataError as exc:
            msg = str(exc)
            if tmp:
                msg = msg.replace(tmp, "ZIP")  # never show the server's temporary path
            return self._error(422, msg)
        except Exception as exc:
            sys.stderr.write("upload failed: %s\n" % type(exc).__name__)
            return self._error(500, "could not process the upload: %s" % type(exc).__name__)

    def _copilot_explain(self, url):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self._error(400, "bad Content-Length")
        if length <= 0 or length > 16 * 1024:
            return self._error(413, "the request must be between 1 byte and 16 KB")
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._error(400, "request must be valid JSON")
        if not isinstance(payload, dict):
            return self._error(400, "request must be a JSON object")
        cid = str(payload.get("company_id") or "").strip().upper()
        question = payload.get("question", "")
        state = REGISTRY.get((parse_qs(url.query).get("ds") or ["default"])[0])
        if state is None:
            return self._error(404, "dataset not found")
        if not cid or cid not in state.by_id:
            return self._error(404, "company not found in this dataset")
        if not isinstance(question, str) or len(question) > 600:
            return self._error(400, "question must be text of at most 600 characters")
        try:
            from ..company import company_data
            from ..openai_copilot import CopilotError, explain
            company = _web_text(company_data(state.ds, cid, ctx=self._ctx(state)))
            return self._json(explain(company, question, LANG.value))
        except CopilotError as exc:
            return self._error(exc.status, str(exc))
        except Exception as exc:
            sys.stderr.write("copilot failed: %s\n" % type(exc).__name__)
            return self._error(500, "could not generate company explanation")

    def _copilot_ask(self, url):
        """Portfolio and company copilot (Claude). Streams NDJSON lines:
        {"t": text} ... then {"done": true, "source": "ai"|"deterministic"} or {"error": msg}.
        Without the SDK or a key it answers deterministically from the same data."""
        from .. import copilot
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self._error(400, "bad Content-Length")
        if length <= 0 or length > 64 * 1024:
            return self._error(413, "the request must be between 1 byte and 64 KB")
        try:
            raw = json.loads(self.rfile.read(length).decode("utf-8"))
            payload = copilot.validate(raw)
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._error(400, "request must be valid JSON")
        except copilot.CopilotError as exc:
            return self._error(copilot.HTTP_STATUS.get(exc.code, 400), exc.user_message)
        state = REGISTRY.get((parse_qs(url.query).get("ds") or ["default"])[0])
        if state is None:
            return self._error(404, "dataset not found")
        cid = payload.get("company_id")
        if cid and cid not in state.by_id:
            cid = payload["company_id"] = None
        try:
            from ..analysis import _build, key_findings
            from ..atrisk import at_risk
            from ..company import company_data
            metrics = state.cached("metrics", lambda: _build(state.ds)[0].metrics)
            findings = state.cached("findings", lambda: key_findings(state.ds))
            worklist = state.cached("atrisk", lambda: at_risk(state.ds, ctx=self._ctx(state)))
            company = company_data(state.ds, cid, ctx=self._ctx(state)) if cid else None
            if company:
                company = dict(company)
                company.pop("last_settled_payment", None)   # carries a payment id
            row = next((r for r in worklist if r["company_id"] == cid), None) if cid else None
            extra = row or {"cs_worklist_top15": [
                {k: r.get(k) for k in ("company_id", "employee_band", "finance_team_size",
                                       "unlinked_q1", "unlinked_q2", "contribution_3m_mxn",
                                       "est_minutes_month", "risk_flags", "suggested_action")}
                for r in worklist[:15]], "cs_worklist_size": len(worklist)}
            from ..alerts import build as alerts_build
            from ..risk import build as risk_build
            rk = state.cached("risk", lambda: risk_build(state.ds))
            al = state.cached("alerts", lambda: alerts_build(state.ds, ctx=self._ctx(state)))
            lang = payload["lang"]
            extra = dict(extra)
            extra["early_warning_model"] = {
                k: rk["model"][k] for k in ("kind", "window_days", "auc_test", "auc_segment_baseline",
                                            "brier_test", "brier_base_rate", "n_test", "caveat")}
            extra["early_warning_model"]["top_weights"] = [
                {"factor": c["label"][lang], "weight": c["weight"]} for c in rk["model"]["coefficients"][:6]]
            if cid and cid in rk["scores"]:
                sc = rk["scores"][cid]
                extra["risk_score"] = {"probability": sc["probability"], "level": sc["level"],
                                       "drivers": [d["label"][lang] for d in sc["drivers"]]}
            if not cid:
                extra["alerts_before_close"] = {
                    "close": al["close"], "act_by": al["due"], "counts": al["counts"],
                    "stake_mxn_month_total": al["stake_mxn_month_total"],
                    "top10": [{"company_id": a["company_id"], "kind": a["kind"],
                               "probability": a["probability"], "stake_mxn_month": a["stake_mxn_month"],
                               "why": a["why"][lang], "action": a["action"][lang]} for a in al["alerts"][:10]]}
            context = copilot.build_context(metrics, findings, company, extra)
        except Exception as exc:
            sys.stderr.write("copilot context failed: %s\n" % type(exc).__name__)
            return self._error(500, "could not prepare the copilot context")

        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        for k, v in HEADERS.items():
            self.send_header(k, v)
        self.send_header("Connection", "close")
        self.end_headers()

        def line(obj):
            self.wfile.write((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
            self.wfile.flush()

        try:
            if not copilot.status()["enabled"]:
                lang = payload["lang"]
                LANG.value = lang
                text = copilot.fallback_answer(payload, _web_text(company), _web_text(findings))
                if payload["mode"] == "chat" and not company:
                    top = al["alerts"][:5]
                    text += ("\n\n" + ("Alertas antes del cierre del %s (primeras 5 de %d):" if lang == "es"
                                        else "Alerts before the %s close (top 5 of %d):")
                             % (al["close"], len(al["alerts"])) + "\n"
                             + "\n".join("- %s (%s %.0f%%): %s" % (
                                 a["company_id"], "riesgo" if lang == "es" else "risk",
                                 a["probability"] * 100, a["action"][lang]) for a in top))
                if company and cid in rk["scores"]:
                    sc = rk["scores"][cid]
                    text += ("\n\n" + ("Riesgo de dejar BillPay: %.0f%% (%s)." if lang == "es"
                                        else "Risk of leaving BillPay: %.0f%% (%s).")
                             % (sc["probability"] * 100, "; ".join(d["label"][lang] for d in sc["drivers"])))
                line({"t": text})
                line({"done": True, "source": "deterministic"})
            else:
                for chunk in copilot.stream_answer(payload, context):
                    line({"t": chunk})
                line({"done": True, "source": "ai", "model": copilot.MODEL})
            self._log(200)
        except copilot.CopilotError as exc:
            line({"error": exc.user_message})
            self._log(502)
        except (BrokenPipeError, ConnectionResetError):
            self._log(499)
        except Exception as exc:
            sys.stderr.write("copilot stream failed: %s\n" % type(exc).__name__)
            try:
                line({"error": "internal error"})
            except Exception:
                pass
            self._log(500)


WARM_PATHS = ("/api/story", "/api/summary", "/api/highlights?segment=all", "/api/retention",
              "/api/findings", "/api/experiment/retention", "/api/decision",
              "/api/highlights?segment=offer", "/api/highlights?segment=mid",
              "/api/highlights?segment=small", "/api/tripwires", "/api/risk", "/api/alerts",
              "/api/atrisk", "/api/data-quality", "/api/highlights?segment=all&lang=en")


def _warm_up(port):
    """Ask this server for the first views once, right after start, so the first visitor
    reads cached answers. Same routes, same cache keys; failures are ignored."""
    import urllib.request
    headers = {}
    user, password = os.environ.get("APP_USER"), os.environ.get("APP_PASS")
    if auth_mode() == "on":
        headers["Authorization"] = "Basic " + base64.b64encode(("%s:%s" % (user, password)).encode()).decode()
    elif auth_mode() != "off":
        return
    started = time.time()
    for path in WARM_PATHS:
        try:
            req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), headers=headers)
            urllib.request.urlopen(req, timeout=120).read()
        except Exception:
            pass
    sys.stderr.write("warm-up done in %.1fs\n" % (time.time() - started))


def serve(data_folder, host="127.0.0.1", port=8000):
    started = time.time()
    ds = load_folder(data_folder)
    REGISTRY.put("default", State(ds, "packet: %s" % os.path.basename(os.path.abspath(data_folder))))
    for w in ds.warnings:
        sys.stderr.write("warning: %s\n" % w)
    global PUBLIC_BIND
    PUBLIC_BIND = host not in ("127.0.0.1", "localhost", "::1")
    mode = auth_mode()
    auth = {"on": "on", "off": "OFF (local)"}.get(mode, "LOCKED (%s)" % LOCKED_REASONS.get(mode, mode))
    sys.stderr.write("loaded %s in %.1fs; basic-auth %s; serving http://%s:%d\n"
                     % (data_folder, time.time() - started, auth, host, port))
    httpd = ThreadingHTTPServer((host, port), Handler)
    httpd.daemon_threads = True
    threading.Thread(target=_warm_up, args=(port,), daemon=True).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
