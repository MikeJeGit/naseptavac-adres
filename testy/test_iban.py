import unittest

import data  # noqa: F401  přidá kořen repa do cesty

import iban


class TestIban(unittest.TestCase):
    def test_prazdny_vstup(self):
        self.assertEqual(iban.kontrola_iban(""), {"ok": True})
        self.assertEqual(iban.ucet_na_iban(""), {"ok": True})

    def test_platny_cz_iban(self):
        r = iban.kontrola_iban("cz65 0800 0000 1920 0014 5399")
        self.assertTrue(r["ok"])
        self.assertEqual(r["iban"], "CZ6508000000192000145399")
        self.assertEqual(r["format"], "CZ65 0800 0000 1920 0014 5399")
        self.assertEqual(r["ucet"], "19-2000145399/0800")
        self.assertEqual(r["kod_banky"], "0800")
        self.assertEqual(r["bic"], "GIBACZPX")
        self.assertIn("spořitelna", r["banka"].lower())

    def test_platny_sk_iban(self):
        # Slovenská sporiteľňa (0900), účet 19-2000145399/0900 (platné mod 11)
        prevod = iban.ucet_na_iban("19-2000145399/0900", zeme="SK")
        self.assertTrue(prevod["ok"])
        self.assertTrue(prevod["iban"].startswith("SK"))
        self.assertEqual(prevod["bic"], "GIBASKBX")
        self.assertIn("sporiteľňa", prevod["banka"].lower())

        kontrola = iban.kontrola_iban(prevod["format"])
        self.assertTrue(kontrola["ok"])
        self.assertEqual(kontrola["ucet"], "19-2000145399/0900")
        self.assertEqual(kontrola["bic"], "GIBASKBX")

    def test_ukazkove_ibany_z_hlasek_a_ukazky_projdou(self):
        # Příklad, který hláška nebo ukázkový formulář radí zkusit, musí kontrolou projít.
        import re
        from pathlib import Path

        import hlasky

        priklady = {hlasky.text_hlasky("iban_tvar", "cs").split("např. ")[1].rstrip("."),
                    hlasky.text_hlasky("iban_tvar", "sk").split("napr. ")[1].rstrip(".")}
        ukazka = (Path(__file__).resolve().parent.parent / "static" / "ukazka.html").read_text(encoding="utf-8")
        priklady |= set(re.findall(r"\b(?:CZ|SK)\d{2}(?: \d{4}){5}\b", ukazka))
        self.assertGreaterEqual(len(priklady), 2)
        for priklad in sorted(priklady):
            with self.subTest(priklad):
                self.assertTrue(iban.kontrola_iban(priklad)["ok"], iban.kontrola_iban(priklad))

    def test_zahranicni_iban(self):
        r = iban.kontrola_iban("DE89 3704 0044 0532 0130 00")
        self.assertTrue(r["ok"])
        self.assertEqual(r["zeme"], "DE")
        self.assertEqual(r["format"], "DE89 3704 0044 0532 0130 00")

    def test_chybny_iban(self):
        for zly in [
            "CZ6408000000192000145399",  # špatný kontrolní součet mod 97
            "CZ650800000019200014539",   # krátká délka
            "DE89370400440532013001",    # špatné mod 97 DE
            "XX00123",                   # neplatný tvar
            "CZ5599990000192000145399",  # neexistující kód banky 9999
        ]:
            with self.subTest(zly):
                self.assertFalse(iban.kontrola_iban(zly)["ok"])

    def test_ucet_na_iban_roundtrip(self):
        r = iban.ucet_na_iban("19-2000145399/0800", zeme="CZ")
        self.assertTrue(r["ok"])
        self.assertEqual(r["iban"], "CZ6508000000192000145399")
        self.assertEqual(r["bic"], "GIBACZPX")
        self.assertFalse(iban.ucet_na_iban("123456789/0800")["ok"])
        self.assertFalse(iban.ucet_na_iban("19-2000145399/9999")["ok"])
        self.assertFalse(iban.ucet_na_iban("19-2000145399/0800", zeme="DE")["ok"])

    def test_najdi_banku(self):
        fio = iban.najdi_banku("2010")
        self.assertTrue(fio and fio[0]["kod"] == "2010" and fio[0]["bic"] == "FIOBCZPP")
        tatra = iban.najdi_banku("tatra", zeme="SK")
        self.assertTrue(tatra and tatra[0]["kod"] == "1100" and tatra[0]["bic"] == "TATRSKBX")
        podle_bic = iban.najdi_banku("KOMBCZPP")
        self.assertTrue(podle_bic and podle_bic[0]["kod"] == "0100")


if __name__ == "__main__":
    unittest.main()
