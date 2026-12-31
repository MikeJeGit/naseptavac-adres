import unittest

import data  # noqa: F401  přidá kořen repa do cesty

import zeme


class TestZeme(unittest.TestCase):
    def test_prazdny_vstup(self):
        self.assertEqual(zeme.kontrola_zeme(""), {"ok": True})
        self.assertEqual(zeme.hledej_zemi(""), [])

    def test_najdi_zemi_kody(self):
        cz = zeme.najdi_zemi("cz")
        self.assertIsNotNone(cz)
        self.assertEqual((cz["kod"], cz["kod3"], cz["cislo"], cz["predvolba"], cz["eu"]), ("CZ", "CZE", "203", "+420", True))
        self.assertEqual(zeme.najdi_zemi("SVK")["kod"], "SK")
        self.assertEqual(zeme.najdi_zemi("703")["predvolba"], "+421")
        self.assertIsNone(zeme.najdi_zemi("XX"))

    def test_hledej_zemi_nazev_a_predvolba(self):
        v = zeme.hledej_zemi("cesk")
        self.assertTrue(v and v[0]["kod"] == "CZ")
        v_sk = zeme.hledej_zemi("+421")
        self.assertTrue(v_sk and v_sk[0]["kod"] == "SK")
        v_de = zeme.hledej_zemi("nemecko")
        self.assertTrue(v_de and v_de[0]["kod"] == "DE" and v_de[0]["predvolba"] == "+49")
        v_ch = zeme.hledej_zemi("svycarsko")
        self.assertTrue(v_ch and v_ch[0]["kod"] == "CH" and not v_ch[0]["eu"])

    def test_kontrola_zeme(self):
        r = zeme.kontrola_zeme("Slovensko")
        self.assertTrue(r["ok"])
        self.assertEqual((r["kod"], r["predvolba"], r["eu"]), ("SK", "+421", True))
        r2 = zeme.kontrola_zeme("CZE")
        self.assertTrue(r2["ok"] and r2["kod"] == "CZ")
        bad = zeme.kontrola_zeme("Narnia")
        self.assertFalse(bad["ok"])
        castecna = zeme.kontrola_zeme("Rakousk")
        self.assertFalse(castecna["ok"])
        self.assertEqual(castecna.get("navrh"), "Rakousko")


if __name__ == "__main__":
    unittest.main()
