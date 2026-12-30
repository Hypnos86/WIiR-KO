from django.test import SimpleTestCase

from units.forms import normalize_unit_address, normalize_unit_text


class UnitTextNormalizationTests(SimpleTestCase):
    def test_address_prefixes_are_lowercase(self):
        examples = {
            "UL. PRZYKŁADOWA 1": "ul. Przykładowa 1",
            "OS . PRZYJAŹNI 2": "os. Przyjaźni 2",
            "PRZYKŁADOWA 3": "Przykładowa 3",
        }
        for entered, expected in examples.items():
            with self.subTest(entered=entered):
                self.assertEqual(normalize_unit_address(entered), expected)

    def test_city_and_manager_use_sentence_case(self):
        self.assertEqual(normalize_unit_text("  pOZNAŃ  "), "Poznań")
        self.assertEqual(normalize_unit_text("  TESTOWY   ADMINISTRATOR "), "Testowy administrator")
