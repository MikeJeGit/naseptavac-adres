import unittest
from unittest import mock

import data  # noqa: F401  přidá kořen repa do cesty

import dic


class TestDic(unittest.TestCase):
    def test_prazdny_vstup(self):
        self.assertEqual(dic.kontrola_dic_tvar(""), {"ok": True})
        self.assertEqual(dic.kontrola_dic("", overit_vies=True), {"ok": True})

    def test_platne_tvary(self):
        for vstup, ceka in [
            ("cz 270 82 440", "CZ27082440"),
            ("CZ00006947", "CZ00006947"),
            ("CZ991231999", "CZ991231999"),       # 9 číslic (neověřuje RČ)
            ("CZ9999999999", "CZ9999999999"),     # 10 číslic (neověřuje datum ani RČ)
            ("SK2020273893", "SK2020273893"),     # dělitelné 11
            ("DE123456789", "DE123456789"),
            ("ATU12345678", "ATU12345678"),
            ("PL1234567890", "PL1234567890"),
            ("GR123456789", "EL123456789"),       # GR se převede na VIES kód EL
        ]:
            with self.subTest(vstup):
                r = dic.kontrola_dic_tvar(vstup)
                self.assertTrue(r["ok"], r)
                self.assertEqual(r["dic"], ceka)

    def test_chybne_tvary(self):
        for zly in [
            "27082440",        # chybí kód země
            "CZ27082441",      # špatný mod 11 u 8místného IČO
            "CZ1234567",       # krátké
            "SK2020270841",    # není dělitelné 11
            "AT12345678",      # chybí U
            "XX12345678",      # neznámý stát
        ]:
            with self.subTest(zly):
                self.assertFalse(dic.kontrola_dic_tvar(zly)["ok"])

    def test_vies_platne_neplatne_a_vypadek(self):
        klient = dic.Vies()
        with mock.patch.object(klient, "_posli", return_value={
            "valid": True, "name": "Ministerstvo financí", "address": "Letenská 525/15\nPraha 1"
        }) as posli:
            r1 = dic.kontrola_dic("CZ00006947", overit_vies=True, klient=klient)
            r2 = dic.kontrola_dic("cz 0000 6947", overit_vies=True, klient=klient)
            self.assertTrue(r1["ok"] and r1["vies"] and r1["platce_dph"])
            self.assertEqual(r1["nazev"], "Ministerstvo financí")
            self.assertEqual(r2["nazev"], "Ministerstvo financí")
            self.assertEqual(posli.call_count, 1)  # podruhé z paměti

        klient2 = dic.Vies()
        with mock.patch.object(klient2, "_posli", return_value={"valid": False, "name": "---", "address": "---"}):
            r_ne = dic.kontrola_dic("CZ27082440", overit_vies=True, klient=klient2)
            self.assertFalse(r_ne["ok"])
            self.assertIs(r_ne["vies"], False)

        # Výpadek VIES nesmí zablokovat formulář
        klient3 = dic.Vies()
        with mock.patch.object(klient3, "_posli", return_value=None):
            r_vypadek = dic.kontrola_dic("CZ27082440", overit_vies=True, klient=klient3)
            self.assertTrue(r_vypadek["ok"])
            self.assertIsNone(r_vypadek["vies"])
            self.assertIn("varovani", r_vypadek)

        # Chybný tvar vůbec nevolá VIES
        klient4 = dic.Vies()
        with mock.patch.object(klient4, "_posli") as posli4:
            self.assertFalse(dic.kontrola_dic("CZ27082441", overit_vies=True, klient=klient4)["ok"])
            posli4.assert_not_called()


if __name__ == "__main__":
    unittest.main()
