import unittest

import data  # noqa: F401  přidá kořen repa do cesty

import nace


class TestNace(unittest.TestCase):
    def test_prazdny_vstup(self):
        self.assertEqual(nace.kontrola_nace(""), {"ok": True})
        self.assertEqual(nace.hledej_nace(""), [])

    def test_najdi_a_kontrola_kodu(self):
        sekce = nace.kontrola_nace("a")
        self.assertTrue(sekce["ok"])
        self.assertEqual(sekce["kod"], "A")
        self.assertEqual(sekce["uroven"], 1)

        # Podpora tečkovaného i čistého kódu
        k1 = nace.kontrola_nace("62.10")
        k2 = nace.kontrola_nace("6210")
        self.assertTrue(k1["ok"] and k2["ok"])
        self.assertEqual(k1["kod"], "62.10")
        self.assertEqual(k1["nazev"], k2["nazev"])

        self.assertFalse(nace.kontrola_nace("99.99")["ok"])
        self.assertFalse(nace.kontrola_nace("XYZ")["ok"])

    def test_hledej_nace(self):
        it = nace.hledej_nace("programovani")
        self.assertTrue(it)
        self.assertTrue(any(x["kod_cisty"].startswith("62") for x in it))

        podle_kodu = nace.hledej_nace("62.1")
        self.assertTrue(podle_kodu)
        self.assertEqual(podle_kodu[0]["kod"], "62.1")

        rest = nace.hledej_nace("stravovani")
        self.assertTrue(rest)


if __name__ == "__main__":
    unittest.main()
