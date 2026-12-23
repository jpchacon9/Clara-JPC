"""The web server, in-process on a free port: language switch, both copilots without keys,
rate limits, bounded experiment cache, and that the browser never receives secrets."""
import http.client
import json
import os
import threading
import unittest
from unittest import mock

from billpay.io import load_folder
from tests.needs_data import module_requires_data

module_requires_data()
from billpay.web import server

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(HERE, "data")


class WebServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.REGISTRY.put("default", server.State(load_folder(DATA), "packet: data"))
        cls.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.httpd.daemon_threads = True
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def setUp(self):
        server.COPILOT_LIMIT = None   # a fresh limiter per test
        self.env = mock.patch.dict(os.environ, {"APP_USER": "", "APP_PASS": "", "OPENAI_API_KEY": "",
                                                "ANTHROPIC_API_KEY": "", "ANTHROPIC_AUTH_TOKEN": ""})
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def request(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        data = json.dumps(body).encode("utf-8") if body is not None else None
        h = {"Content-Type": "application/json"} if data else {}
        h.update(headers or {})
        conn.request(method, path, body=data, headers=h)
        res = conn.getresponse()
        raw = res.read().decode("utf-8")
        conn.close()
        return res.status, raw

    def ask(self, payload, path="/api/copilot/ask"):
        status, raw = self.request("POST", path, payload)
        events = [json.loads(x) for x in raw.splitlines() if x.strip()] if status == 200 else raw
        return status, events

    # ---------------------------------------------------------------- language

    def test_spanish_is_default_and_english_on_request(self):
        _, es = self.request("GET", "/api/company/CMP-10088")
        _, en = self.request("GET", "/api/company/CMP-10088?lang=en")
        es, en = json.loads(es), json.loads(en)
        self.assertTrue(es["story"][0].startswith("Se dio de alta"))
        self.assertTrue(en["story"][0].startswith("Joined"))
        # Translation never touches the graded columns.
        for k in ("retention_state", "billpay_share_3m", "not_auto_matched_share_3m", "contribution_3m_mxn"):
            self.assertEqual(es["review"][k], en["review"][k])

    # ---------------------------------------------------------------- copilots

    def test_status_reports_both_copilots_and_never_a_key(self):
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "sk-secret-openai", "ANTHROPIC_API_KEY": "sk-ant-secret"}):
            status, raw = self.request("GET", "/api/copilot/status")
        self.assertEqual(status, 200)
        body = json.loads(raw)
        self.assertIn("portfolio", body)
        self.assertNotIn("secret", raw)

    def test_portfolio_copilot_without_key_answers_deterministically(self):
        status, events = self.ask({"question": "¿A quién llamo esta semana?", "mode": "chat", "lang": "es", "history": []})
        self.assertEqual(status, 200)
        self.assertEqual(events[-1], {"done": True, "source": "deterministic"})
        text = "".join(e.get("t", "") for e in events)
        self.assertIn("Alertas antes del cierre", text)
        self.assertIn("304", text)   # the corrected lapse count from the key findings (2-payment rule)

    def test_company_explanation_without_key_uses_the_company_story(self):
        status, events = self.ask({"question": "", "mode": "explain_company", "company_id": "CMP-10088",
                                   "lang": "en", "history": []})
        self.assertEqual(status, 200)
        text = "".join(e.get("t", "") for e in events)
        self.assertIn("CMP-10088", text)
        self.assertIn("Joined", text)
        self.assertNotIn("PAY-", text)   # no payment identifiers leave the server

    def test_portfolio_copilot_validates_input(self):
        status, raw = self.ask({"question": "x" * 900, "mode": "chat", "lang": "es", "history": []})
        self.assertEqual(status, 400)
        status, raw = self.ask({"question": "hola", "mode": "drop_tables", "lang": "es", "history": []})
        self.assertEqual(status, 400)

    def test_unknown_company_falls_back_to_portfolio(self):
        status, events = self.ask({"question": "hola", "mode": "chat", "company_id": "CMP-99999",
                                   "lang": "es", "history": []})
        self.assertEqual(status, 200)
        self.assertEqual(events[-1]["source"], "deterministic")

    def test_copilots_share_a_rate_limit(self):
        payload = {"question": "hola", "mode": "chat", "lang": "es", "history": []}
        codes = [self.ask(payload)[0] for _ in range(10)]
        self.assertEqual(codes, [200] * 10)
        self.assertEqual(self.ask(payload)[0], 429)
        status, _ = self.request("POST", "/api/copilot/explain", {"company_id": "CMP-10088", "question": ""})
        self.assertEqual(status, 429)

    def test_forwarded_header_cannot_dodge_the_limit_per_proxy_hop(self):
        # Only the last X-Forwarded-For entry (written by the proxy) counts.
        payload = {"question": "hola", "mode": "chat", "lang": "es", "history": []}
        for i in range(10):
            s, _ = self.request("POST", "/api/copilot/ask", payload, {"X-Forwarded-For": "1.1.1.%d, 9.9.9.9" % i})
            self.assertEqual(s, 200)
        s, _ = self.request("POST", "/api/copilot/ask", payload, {"X-Forwarded-For": "2.2.2.2, 9.9.9.9"})
        self.assertEqual(s, 429)

    # ---------------------------------------------------------------- experiment

    def test_only_the_default_experiment_seed_is_cached(self):
        state = server.REGISTRY.get("default")
        for seed in ("a", "b", "c"):
            status, raw = self.request("GET", "/api/experiment/retention?seed=" + seed)
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(raw)["seed"], seed)
        self.assertFalse([k for k in state.cache if k in ("experiment:a", "experiment:b", "experiment:c")])

    def test_risk_alerts_and_simulator_endpoints(self):
        s, raw = self.request("GET", "/api/risk/CMP-10088")
        self.assertEqual(s, 200)
        self.assertIn("probability", json.loads(raw))
        s, raw = self.request("GET", "/api/alerts?lang=en")
        body = json.loads(raw)
        self.assertEqual(s, 200)
        self.assertTrue(body["digest"].startswith("Alerts before"))
        s, raw = self.request("GET", "/api/simulate?a_lapse_cut=0.2&junk=1")
        self.assertEqual(s, 200)
        self.assertEqual(json.loads(raw)["levers"]["a_lapse_cut"], 0.2)
        s, _ = self.request("GET", "/api/risk/CMP-99999")
        self.assertEqual(s, 404)

    def test_fonts_are_served_as_woff2(self):
        import http.client
        for name in ("geist.woff2", "source-serif-4.woff2"):
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            conn.request("GET", "/static/vendor/fonts/" + name, headers=getattr(self, "auth_headers", {}) or {})
            res = conn.getresponse()
            body = res.read()
            self.assertEqual(res.status, 200, name)
            self.assertEqual(res.getheader("Content-Type"), "font/woff2")
            self.assertEqual(body[:4], b"wOF2")
            conn.close()

    def test_session_tool_endpoints(self):
        for path in ("/api/tripwires", "/api/incident/examples", "/api/incident?q=PROV_A%202026-06-26",
                     "/api/whatif/cuts", "/api/whatif?active_from=2026-06-01", "/static/vendor/echarts.min.js",
                     "/static/charts.js", "/api/highlights?segment=mid", "/api/highlights?segment=bogus",
                     "/api/version", "/static/brand.css", "/static/clara-logo.svg", "/static/favicon.svg"):
            s, _ = self.request("GET", path)
            self.assertEqual(s, 200, path)
        s, raw = self.request("GET", "/api/whatif?active_from=nonsense")
        self.assertEqual(s, 400)
        s, raw = self.request("GET", "/api/synth?seed=2")
        body = json.loads(raw)
        self.assertEqual(s, 200)
        self.assertTrue(body["check"]["identical"])
        s, _ = self.request("GET", "/api/summary?ds=" + body["ds"])
        self.assertEqual(s, 200)

    def test_experiment_reports_prospective_power(self):
        _, raw = self.request("GET", "/api/experiment/retention")
        pr = json.loads(raw)["prospective"]
        self.assertEqual(pr["baseline_lapse_mid"], 0.366)   # same baseline as the memo
        self.assertEqual(pr["enrolled_per_quarter"], 40)
        self.assertGreater(pr["min_detectable_pp"], 30)


if __name__ == "__main__":
    unittest.main()
