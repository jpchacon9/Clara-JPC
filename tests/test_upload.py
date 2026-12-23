"""The "Cargar datos" button end to end: a ZIP made the way Finder makes it (files inside a
folder, plus __MACOSX junk) is accepted, every view switches to it, and the downloaded CSV
equals the graded command on the same folder. Bad ZIPs get a clear 422 that never shows a
server path. Also: every element the page script looks up exists, so a redesign cannot
silently break a button again (the upload once failed on a removed download link)."""
import http.client
import io
import json
import os
import re
import tempfile
import threading
import unittest
import zipfile
from unittest import mock

from billpay.io import load_folder
from billpay.review import review, write_csv
from billpay.web import server

from tests import fixtures as fx

STATIC = os.path.join(os.path.dirname(server.__file__), "static")


def _packet():
    rows = [fx.lapsed_base("U%d" % i) for i in range(4)]
    return fx.write_packet(**fx.merge(*rows))


def _zip(folder, skip=()):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(os.listdir(folder)):
            if name in skip:
                continue
            z.write(os.path.join(folder, name), "mis datos/" + name)
            z.writestr("__MACOSX/mis datos/._" + name, b"\x00\x05\x16\x07")
    return buf.getvalue()


class UploadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = _packet()
        server.REGISTRY.put("default", server.State(load_folder(cls.folder), "packet: test"))
        cls.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.httpd.daemon_threads = True
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def setUp(self):
        env = {k: v for k, v in os.environ.items() if k not in ("APP_USER", "APP_PASS")}
        self.patches = [mock.patch.dict(os.environ, env, clear=True),
                        mock.patch.object(server, "PUBLIC_BIND", False)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def request(self, method, path, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=120)
        conn.request(method, path, body=body, headers={"Content-Type": "application/zip"} if body else {})
        res = conn.getresponse()
        data = res.read()
        conn.close()
        return res.status, data

    def upload(self, raw):
        status, data = self.request("POST", "/api/upload", raw)
        return status, json.loads(data.decode("utf-8"))

    def test_finder_style_zip_is_accepted_and_matches_the_command(self):
        status, body = self.upload(_zip(self.folder))
        self.assertEqual(status, 200, body)
        self.assertEqual(len(body["files_found"]), 8)
        ds = body["ds"]
        expected = os.path.join(tempfile.mkdtemp(), "company_review.csv")
        rows = review(load_folder(self.folder))
        write_csv(rows, expected)
        self.assertEqual(body["companies"], len(rows))
        status, csv_bytes = self.request("GET", "/api/review.csv?ds=" + ds)
        self.assertEqual(status, 200)
        with open(expected, "rb") as f:
            want = f.read().decode("utf-8-sig").replace("\r\n", "\n").strip()
        got = csv_bytes.decode("utf-8-sig").replace("\r\n", "\n").strip()
        self.assertEqual(got, want)
        for view in ("summary", "highlights", "review", "risk", "alerts", "atrisk", "decision",
                     "tripwires", "evals", "experiment/retention", "incident/examples"):
            status, _ = self.request("GET", "/api/%s?ds=%s" % (view, ds))
            self.assertEqual(status, 200, view)

    def test_missing_file_is_a_clear_422_without_server_paths(self):
        status, body = self.upload(_zip(self.folder, skip=("obligations.csv",)))
        self.assertEqual(status, 422)
        self.assertIn("obligations.csv", body["error"])
        self.assertNotIn(tempfile.gettempdir(), body["error"])
        self.assertNotIn("billpay-", body["error"])

    def test_not_a_zip_is_a_clear_422(self):
        status, body = self.upload(b"hola, no soy un zip")
        self.assertEqual(status, 422)
        self.assertIn("ZIP", body["error"])


class PageElementsTests(unittest.TestCase):
    def test_every_element_the_script_uses_exists(self):
        js = open(os.path.join(STATIC, "app.js"), encoding="utf-8").read()
        html = open(os.path.join(STATIC, "index.html"), encoding="utf-8").read()
        used = set(re.findall(r'\$\("#([\w-]+)"\)', js)) | set(re.findall(r'getElementById\("([\w-]+)"\)', js))
        present = set(re.findall(r'id="([\w-]+)"', html)) | set(re.findall(r'id="([\w-]+)', js)) \
            | set(re.findall(r'id=\\"([\w-]+)', js))
        self.assertEqual(sorted(used - present), [])


if __name__ == "__main__":
    unittest.main()
