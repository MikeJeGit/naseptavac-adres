import unittest

import data  # noqa: F401  přidá kořen repa do cesty

import datovky
import datovky_import


class TestDatovky(unittest.TestCase):
    def test_prazdny_vstup(self):
        self.assertEqual(datovky.kontrola_id_ds(""), {"ok": True})
        self.assertEqual(datovky.hledej_datovku(""), [])

    def test_kontrola_id_ds_tvar_a_ovm(self):
        # Ministerstvo financí (xzeaauv, IČO 00006947)
        mf = datovky.kontrola_id_ds(" XZEAAUV ")
        self.assertTrue(mf["ok"] and mf["ovm"])
        self.assertEqual(mf["format"], "xzeaauv")
        self.assertEqual(mf["ico"], "00006947")
        self.assertIn("ministerstvo financí", mf["nazev"].lower())

        # Platný tvar schránky mimo OVM (např. soukromá firma)
        firma_ds = datovky.kontrola_id_ds("ab12cd3")
        self.assertTrue(firma_ds["ok"])
        self.assertIs(firma_ds["ovm"], False)

        # Neplatné tvary
        for zly in ["abc123", "abc12345", "áb12cd3", "ab-12cd"]:
            with self.subTest(zly):
                self.assertFalse(datovky.kontrola_id_ds(zly)["ok"])

    def test_hledani_podle_ico_a_nazvu(self):
        mf = datovky.najdi_datovku_podle_ico("00006947")
        self.assertTrue(any(x["id"] == "xzeaauv" for x in mf))

        soudy = datovky.hledej_datovku("okresni soud brno")
        self.assertTrue(soudy)
        self.assertTrue(any("soud" in x["nazev"].lower() and "brn" in x["nazev"].lower() for x in soudy))

        fu = datovky.hledej_datovku("financni urad praha")
        self.assertTrue(fu)
        self.assertTrue(any("finanční úřad" in x["nazev"].lower() for x in fu))

        id_hledani = datovky.hledej_datovku("xzeaauv")
        self.assertEqual(len(id_hledani), 1)
        self.assertEqual(id_hledani[0]["ico"], "00006947")

    def test_seznam_ovm_je_bez_lidi(self):
        for clovek in ["Mgr. Jan Vzorový, soudní exekutor", "Zástupce SE Mgr. Jany Vzorové (Vzorný Petr, JUDr. - soudní exekutor)",
                       "Petr Vzorný - Hostující insolvenční správce", "JUDr. Jana Vzorová"]:
            with self.subTest(clovek):
                self.assertTrue(datovky_import.je_osoba(clovek))
        for instituce in ["Exekutorská komora České republiky", "Notářská komora v Brně", "Vzorný - insolvenční správce a spol.",
                          "JUDr. Vzorný a spol.", "Základní škola Ing. J. Vzorného", "Okresní soud ve Vzorově"]:
            with self.subTest(instituce):
                self.assertFalse(datovky_import.je_osoba(instituce))
        lide = [z["nazev"] for z, *_ in datovky._nacti() if datovky_import.je_osoba(z["nazev"])]
        self.assertEqual(lide, [])


if __name__ == "__main__":
    unittest.main()
