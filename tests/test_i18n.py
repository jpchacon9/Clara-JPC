import unittest

from billpay.i18n import translate


class FindingsTranslationTests(unittest.TestCase):
    def test_sentences_after_semicolon_are_still_translated(self):
        text = (
            "135 of the 240 LAPSED came with the offer; one-person finance teams in the offer "
            "lapse 67%. Contribution MXN -603k during the offer months, MXN 1.58M after. "
            "Finance's figures reproduce: 2,398 free payments, MXN 158.35M financed."
        )
        translated = translate(text)
        self.assertIn("Contribución de MXN -603k", translated)
        self.assertIn("Las cifras de Finanzas se reproducen", translated)
        self.assertNotIn("Contribution", translated)
        self.assertNotIn("Finance's figures", translated)

    def test_mixed_finding_details_do_not_leave_english_phrases(self):
        text = (
            "Mid companies (finance team >= 3) lapse 37% vs 8% for small. Those whose first "
            "30 days are mostly SINGLE payments lapse 91%; those on bulk files 4%. 25 of 82 "
            "mid companies activated this year are single-led today."
        )
        translated = translate(text)
        self.assertIn("compañías medianas", translated)
        self.assertIn("pagan principalmente uno por uno", translated)
        self.assertNotIn("Mid companies", translated)
        self.assertNotIn("Those whose", translated)


if __name__ == "__main__":
    unittest.main()
