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


class State:
    """One dataset and everything computed from it, computed lazily and cached."""

    def __init__(self, ds, label):
        self.ds = ds
        self.label = label
        self.lock = threading.Lock()
        self.cache = {}
        self.rows = review(ds)
        self.by_id = {r.company_id: r for r in self.rows}

    def cached(self, key, fn):
        with self.lock:
            if key not in self.cache:
                self.cache[key] = fn()
            return self.cache[key]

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
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in HEADERS.items():
            self.send_header(k, v)
        for k, v in (extra or {}).items():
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
        user, password = os.environ.get("APP_USER"), os.environ.get("APP_PASS")
        if not user or not password:
            return True
        header = self.headers.get("Authorization", "")
        if not header.startswith("Basic "):
            return False
        try:
            given = base64.b64decode(header[6:]).decode("utf-8")
        except Exception:
            return False
        expected = "%s:%s" % (user, password)
        return hmac.compare_digest(given.encode(), expected.encode())

    def _deny(self):
        self._send(401, '{"error": "authentication required"}',
                   extra={"WWW-Authenticate": 'Basic realm="BillPay review", charset="UTF-8"'})

    # ---- routes -----------------------------------------------------------
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        url = urlparse(self.path)
        path = url.path
        if path == "/healthz":
            return self._send(200, "ok", "text/plain; charset=utf-8")
        if not self._authorized():
            return self._deny()
        q = parse_qs(url.query)
        state = REGISTRY.get((q.get("ds") or ["default"])[0])
        try:
            if path in ("/", "/index.html"):
                return self._static("index.html")
            if path.startswith("/static/"):
                return self._static(path[len("/static/"):])
            if state is None:
                return self._error(404, "dataset not found (uploads are kept in memory only)")
            if path == "/api/summary":
                return self._json(state.summary())
            if path == "/api/review":
                return self._json(state.cached("review_json", state.review_json))
            if path == "/api/review.csv":
                return self._send(200, state.review_csv(), "text/csv; charset=utf-8",
                                  {"Content-Disposition": 'attachment; filename="company_review.csv"'})
            if path.startswith("/api/company/"):
                cid = unquote(path[len("/api/company/"):]).strip().upper()
                return self._company(state, cid)
            if path.startswith("/api/suggestions/"):
                cid = unquote(path[len("/api/suggestions/"):]).strip().upper()
                from ..matching import suggest_for_company
                return self._json(suggest_for_company(state.ds, cid, ctx=self._ctx(state)))
            if path == "/api/atrisk":
                from ..atrisk import at_risk
                return self._json(state.cached(
                    "atrisk", lambda: at_risk(state.ds, ctx=self._ctx(state))))
            if path == "/api/retention":
                from ..analysis import retention_curves
                return self._json(state.cached("retention", lambda: retention_curves(state.ds)))
            if path == "/api/findings":
                from ..analysis import key_findings
                return self._json(state.cached("findings", lambda: key_findings(state.ds)))
            if path == "/api/evals":
                from ..matching import backtest
                return self._json(state.cached(
                    "evals", lambda: backtest(state.ds, ctx=self._ctx(state))))
            return self._error(404, "not found")
        except Exception as exc:  # never leak a traceback to the browser
            sys.stderr.write("error on %s: %s: %s\n" % (path.split("/")[1:3], type(exc).__name__, exc))
            return self._error(500, "internal error: %s" % type(exc).__name__)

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
        return self._json(company_data(state.ds, cid, ctx=self._ctx(state)))

    def _static(self, name):
        name = os.path.normpath(name).lstrip("/\\")
        full = os.path.join(STATIC, name)
        if not full.startswith(STATIC + os.sep) or not os.path.isfile(full):
            return self._error(404, "not found")
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        with open(full, "rb") as f:
            return self._send(200, f.read(), ctype)

    def do_POST(self):
        if not self._authorized():
            return self._deny()
        if urlparse(self.path).path != "/api/upload":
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
            return self._error(422, str(exc))
        except Exception as exc:
            sys.stderr.write("upload failed: %s\n" % type(exc).__name__)
            return self._error(500, "could not process the upload: %s" % type(exc).__name__)


def serve(data_folder, host="127.0.0.1", port=8000):
    started = time.time()
    ds = load_folder(data_folder)
    REGISTRY.put("default", State(ds, "packet: %s" % os.path.basename(os.path.abspath(data_folder))))
    for w in ds.warnings:
        sys.stderr.write("warning: %s\n" % w)
    auth = "on" if os.environ.get("APP_USER") and os.environ.get("APP_PASS") else "OFF (local)"
    sys.stderr.write("loaded %s in %.1fs; basic-auth %s; serving http://%s:%d\n"
                     % (data_folder, time.time() - started, auth, host, port))
    httpd = ThreadingHTTPServer((host, port), Handler)
    httpd.daemon_threads = True
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
