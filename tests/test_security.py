"""Prod hardening: a public server never serves data without good credentials, failed
sign-ins are throttled, text is gzipped on request and HTTPS gets HSTS."""
import base64
import gzip
import http.client
import os
import threading
import unittest
from unittest import mock

from billpay.io import load_folder
from billpay.web import server

from tests.needs_data import DATA, HAVE_DATA


def _packet():
    """The case packet if present; otherwise a tiny synthetic one (security does not need real numbers)."""
    if HAVE_DATA:
        return DATA
    from tests import fixtures as fx
    rows = [fx.lapsed_base("S%d" % i) for i in range(3)]
    return fx.write_packet(**fx.merge(*rows))
GOOD = "a-long-test-passphrase"


def basic(user, pw):
    return {"Authorization": "Basic " + base64.b64encode(("%s:%s" % (user, pw)).encode()).decode()}


class SecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.REGISTRY.put("default", server.State(load_folder(_packet()), "packet: data"))
        cls.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.httpd.daemon_threads = True
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def setUp(self):
        server.FAILED_LOGINS = server.FailedLogins()
        self.public = mock.patch.object(server, "PUBLIC_BIND", True)
        self.public.start()

    def tearDown(self):
        self.public.stop()

    def get(self, path, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        conn.request("GET", path, headers=headers or {})
        res = conn.getresponse()
        body = res.read()
        conn.close()
        return res, body

    def env(self, **kw):
        base = {"APP_USER": "", "APP_PASS": "", "ALLOW_PUBLIC_NO_AUTH": ""}
        base.update(kw)
        return mock.patch.dict(os.environ, base)

    def test_public_without_credentials_is_locked(self):
        with self.env():
            self.assertEqual(server.auth_mode(), "locked_missing")
            res, body = self.get("/api/summary")
            self.assertEqual(res.status, 503)
            self.assertNotIn(b"companies", body)
            self.assertEqual(self.get("/")[0].status, 503)
            self.assertEqual(self.get("/healthz")[0].status, 200)   # the platform health check still passes

    def test_gate_pages_for_browsers(self):
        html = {"Accept": "text/html,application/xhtml+xml"}
        with self.env():
            res, body = self.get("/", html)
            self.assertEqual(res.status, 503)
            self.assertIn(b"Acceso cerrado", body)
            self.assertNotIn(b"540", body)
            self.assertEqual(self.get("/static/gate.css")[0].status, 200)       # the gate's own look
            self.assertEqual(self.get("/static/clara-logo.svg")[0].status, 200)
            self.assertEqual(self.get("/static/app.js")[0].status, 503)         # nothing else
            res, _ = self.get("/api/summary", html)
            self.assertIn("application/json", res.getheader("Content-Type"))     # APIs stay JSON
        with self.env(APP_USER="clara", APP_PASS=GOOD):
            res, body = self.get("/", html)
            self.assertEqual(res.status, 401)
            self.assertIn(b'id="login"', body)                        # the sign-in screen
            self.assertNotIn(b"540", body)
            self.assertIsNone(res.getheader("WWW-Authenticate"))
            self.assertEqual(self.get("/static/login.js")[0].status, 200)

    def post(self, path, payload, headers=None):
        import json
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        h = {"Content-Type": "application/json"}
        h.update(headers or {})
        conn.request("POST", path, body=json.dumps(payload).encode(), headers=h)
        res = conn.getresponse()
        body = res.read()
        conn.close()
        return res, json.loads(body or b"{}")

    def test_sign_in_flow(self):
        with self.env(APP_USER="clara", APP_PASS=GOOD):
            res, body = self.post("/auth/login", {"user": "clara", "password": "nope"})
            self.assertEqual(res.status, 401)
            self.assertEqual(body["left"], 9)
            self.assertIsNone(res.getheader("Set-Cookie"))
            res, _ = self.post("/auth/login", {"user": "clara", "password": GOOD},
                               {"Origin": "https://evil.example", "Host": "127.0.0.1"})
            self.assertEqual(res.status, 403)                         # cross-site sign-in refused
            res, _ = self.post("/auth/login", {"user": "clara", "password": GOOD}, {"X-Forwarded-Proto": "https"})
            self.assertEqual(res.status, 200)
            cookie = res.getheader("Set-Cookie")
            for flag in ("HttpOnly", "SameSite=Strict", "Secure", "Max-Age=43200"):
                self.assertIn(flag, cookie)
            token = cookie.split(";")[0]
            self.assertEqual(self.get("/api/summary", {"Cookie": token})[0].status, 200)
            self.assertEqual(self.get("/api/session", {"Cookie": token})[1].count(b'"session": true'), 1)
            self.post("/auth/logout", {}, {"Cookie": token})
            self.assertEqual(self.get("/api/summary", {"Cookie": token})[0].status, 401)   # logged out
            self.assertEqual(self.get("/api/summary", {"Cookie": "bp_session=forged"})[0].status, 401)

    def test_sign_in_throttled_and_locked(self):
        with self.env(APP_USER="clara", APP_PASS=GOOD):
            codes = [self.post("/auth/login", {"user": "x", "password": "y"})[0].status for _ in range(10)]
            self.assertEqual(codes, [401] * 9 + [429])
            res, body = self.post("/auth/login", {"user": "clara", "password": GOOD})
            self.assertEqual(res.status, 429)
            self.assertEqual(body["retry_after"], 900)
        with self.env():
            self.assertEqual(self.post("/auth/login", {"user": "a", "password": "b"})[0].status, 503)

    def test_weak_password_is_locked(self):
        with self.env(APP_USER="clara", APP_PASS="short"):
            self.assertEqual(server.auth_mode(), "locked_weak")
            self.assertEqual(self.get("/api/summary", basic("clara", "short"))[0].status, 503)

    def test_local_without_credentials_is_open(self):
        with self.env(), mock.patch.object(server, "PUBLIC_BIND", False):
            self.assertEqual(server.auth_mode(), "off")
            self.assertEqual(self.get("/api/summary")[0].status, 200)

    def test_good_credentials(self):
        with self.env(APP_USER="clara", APP_PASS=GOOD):
            res, _ = self.get("/api/summary")
            self.assertEqual(res.status, 401)
            self.assertIsNone(res.getheader("WWW-Authenticate"))   # no native browser popup
            self.assertEqual(self.get("/api/summary", basic("clara", "wrong-password-x"))[0].status, 401)
            self.assertEqual(self.get("/api/summary", basic("clara", GOOD))[0].status, 200)

    def test_failed_sign_ins_are_throttled(self):
        with self.env(APP_USER="clara", APP_PASS=GOOD):
            codes = [self.get("/api/summary", basic("clara", "guess"))[0].status for _ in range(10)]
            self.assertEqual(codes, [401] * 9 + [429])                   # the 10th failure locks
            res, _ = self.get("/api/summary", basic("clara", GOOD))   # even the right password waits
            self.assertEqual(res.status, 429)
            self.assertTrue(res.getheader("Retry-After"))

    def test_gzip_and_hsts(self):
        with self.env(APP_USER="clara", APP_PASS=GOOD):
            h = dict(basic("clara", GOOD), **{"Accept-Encoding": "gzip", "X-Forwarded-Proto": "https"})
            res, body = self.get("/static/vendor/echarts.min.js", h)
            self.assertEqual(res.getheader("Content-Encoding"), "gzip")
            self.assertGreater(len(gzip.decompress(body)), len(body) * 2)
            self.assertIn("max-age", res.getheader("Strict-Transport-Security"))
            self.assertIn("max-age=86400", res.getheader("Cache-Control"))
            res, _ = self.get("/api/summary", basic("clara", GOOD))
            self.assertIsNone(res.getheader("Content-Encoding"))      # no gzip unless asked
            self.assertEqual(res.getheader("Cache-Control"), "no-store")


if __name__ == "__main__":
    unittest.main()
