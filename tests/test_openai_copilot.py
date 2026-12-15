import json
import os
import unittest
from unittest import mock

from billpay.openai_copilot import CopilotError, explain, status


from tests.needs_data import requires_data

class FakeResponse:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps({"output_text": "Que vemos: cuenta activa.\nQue revisar: el siguiente cierre."}).encode("utf-8")


def sample_company():
    return {
        "known": True,
        "company_id": "CMP-12345",
        "profile": {"company_name": "Nombre privado", "industry": "RETAIL",
                    "finance_team_size": 4},
        "review": {"retention_state": "ACTIVE", "reasons": ["rule 2"],
                   "billpay_share_3m": 0.75},
        "story": ["Hecho agregado."],
        "last_settled_payment": {"payment_id": "PAY-SECRET", "created_at": "2026-06-01",
                                 "amount_mxn": 1500, "provider": "PROV_A"},
        "months": [{"month": "2026-06", "settled": 4, "payment_id": "PAY-SECRET"}],
        "coverage": [{"source": "SAT_SYNC", "period_start": "2025-02-13",
                      "period_end": "2026-07-05", "status": "COMPLETE", "reason": ""}],
    }


class OpenAICopilotTests(unittest.TestCase):
    def test_status_only_reports_configuration(self):
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": ""}, clear=False):
            self.assertFalse(status()["enabled"])

    def test_request_uses_minimized_context_and_never_sends_identifiers(self):
        captured = {}

        def fake_urlopen(request, timeout):
            captured["headers"] = dict(request.header_items())
            captured["body"] = json.loads(request.data.decode("utf-8"))
            captured["timeout"] = timeout
            return FakeResponse()

        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}, clear=False), \
                mock.patch("billpay.openai_copilot.urllib.request.urlopen", side_effect=fake_urlopen):
            result = explain(sample_company(), "¿Qué reviso?")

        payload_text = captured["body"]["input"]
        self.assertEqual(result["answer"].splitlines()[0], "Que vemos: cuenta activa.")
        self.assertFalse(captured["body"]["store"])
        self.assertNotIn("CMP-12345", payload_text)
        self.assertNotIn("PAY-SECRET", payload_text)
        self.assertNotIn("Nombre privado", payload_text)
        self.assertEqual(captured["body"]["model"], "gpt-6-luna")
        # Fields are read with the names company_data really uses (not sent as null).
        self.assertIn('"amount_mxn":1500', payload_text)
        self.assertIn('"period_start":"2025-02-13"', payload_text)

    @requires_data
    def test_real_company_payload_has_no_empty_fields(self):
        from billpay.company import company_data
        from billpay.io import load_folder
        from billpay import openai_copilot
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        company = company_data(load_folder(os.path.join(here, "data")), "CMP-10088")
        captured = {}

        def fake_urlopen(request, timeout):
            captured["body"] = json.loads(request.data.decode("utf-8"))
            return FakeResponse()

        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}, clear=False), \
                mock.patch("billpay.openai_copilot.urllib.request.urlopen", side_effect=fake_urlopen):
            openai_copilot.explain(company)
        ficha = json.loads(captured["body"]["input"].split("\n", 1)[1])
        self.assertIsNotNone(ficha["last_settled_payment"]["amount_mxn"])
        self.assertTrue(all(row["period_start"] for row in ficha["coverage"]))
        self.assertNotIn("PAY-", captured["body"]["input"])

    def test_missing_key_returns_safe_configuration_message(self):
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": ""}, clear=False):
            with self.assertRaises(CopilotError) as err:
                explain(sample_company())
        self.assertIn("OPENAI_API_KEY", str(err.exception))


if __name__ == "__main__":
    unittest.main()
