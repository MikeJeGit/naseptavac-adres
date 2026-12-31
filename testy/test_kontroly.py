import unittest
from unittest import mock

import data  # noqa: F401  přidá kořen repa do cesty

import emaily
import firmy
import jmena
import kontroly


class Emaily(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(emaily, "prijima_postu", return_value=None)  # testy nechodí na síť
        self.dns = p.start()
        self.addCleanup(p.stop)

    def test_preklepy(self):
        for e, ceka in [("gmial.com", "gmail.com"), ("gamil.cz", "gmail.com"), ("gmai.com", "gmail.com"), ("gmail.con", "gmail.com"),
                        ("gmail.cz", "gmail.com"), ("seznam.com", "seznam.cz"), ("seznma.cz", "seznam.cz"), ("sezanm.cz", "seznam.cz"),
                        ("emial.cz", "email.cz"), ("hotmial.com", "hotmail.com"), ("centum.cz", "centrum.cz"), ("post.cy", "post.cz")]:
            with self.subTest(e):
                self.assertEqual(emaily.kontrola_emailu("Jan.Novak@" + e), {"ok": True, "navrh": "Jan.Novak@" + ceka})

    def test_skutecne_domeny_se_neopravuji(self):
        for e in emaily.DOMENY + ["mail.com", "gmx.de", "yahoo.co.uk", "firma.cz", "seznamka.cz", "me.cz", "live.cz", "cvut.cz", "post.at", "host.cz"]:
            with self.subTest(e):
                self.assertEqual(emaily.kontrola_emailu("jan@" + e), {"ok": True})

    def test_tvar(self):
        for e in ["jan@", "@email.cz", "jan.novak@email", "jan..novak@seznam.cz", "jan.@seznam.cz", ".jan@seznam.cz", "jan@seznam..cz",
                  "jan novak@seznam.cz", "jan@@seznam.cz", "jan@-firma.cz", "jan"]:
            with self.subTest(e):
                self.assertFalse(emaily.kontrola_emailu(e)["ok"])
        for e in ["", " jan@seznam.cz ", "jan+test@seznam.cz", "o'brien@seznam.cz", "jan@háčky.cz", "a@b.firma.cz"]:
            with self.subTest(e):
                self.assertTrue(emaily.kontrola_emailu(e)["ok"])

    def test_jednorazove(self):
        for d in ["mailinator.com", "neco.mailinator.com"]:
            r = emaily.kontrola_emailu("jan@" + d)
            self.assertTrue(r["ok"] and r["jednorazovy"] and r["varovani"])
        self.assertFalse([d for d in emaily.DOMENY + sorted(emaily.SKUTECNE) if emaily.je_jednorazova(d)])

    def test_dns(self):
        self.dns.return_value = False
        self.assertFalse(emaily.kontrola_emailu("jan@neexistujici-domena-xyz9876.cz")["ok"])
        self.assertTrue(emaily.kontrola_emailu("jan@seznam.cz")["ok"])  # známé domény se neověřují
        self.dns.return_value = None  # výpadek DNS nesmí nikoho zablokovat
        self.assertTrue(emaily.kontrola_emailu("jan@neexistujici-domena-xyz9876.cz")["ok"])


class Telefony(unittest.TestCase):
    def test_zakladni(self):
        k = kontroly.kontrola_telefonu
        self.assertEqual(k("777123456")["format"], "+420 777 123 456")
        self.assertEqual(k("00420 777 123 456")["format"], "+420 777 123 456")
        self.assertEqual(k("00421 905 123 456")["format"], "+421 905 123 456")
        self.assertEqual(k("77712345"), {"ok": False, "chyba": "Telefonní číslo má 9 číslic (bez předvolby)."})
        self.assertEqual(k(""), {"ok": True})

    @unittest.skipUnless(kontroly.phonenumbers, "chybí phonenumberslite")
    def test_cislovaci_plan(self):
        k = kontroly.kontrola_telefonu
        self.assertEqual(k("777123456")["typ"], "mobil")
        self.assertEqual(k("+420 222 333 444")["typ"], "pevná linka")
        self.assertTrue(k("+421 905 123 456")["mobil"])
        self.assertEqual(k("+44 7911 123456")["format"], "+44 7911 123456")
        for cislo in ["+420 123 456 789", "+420 999 999 999", "+420 900 123 456", "+420 800 123 456", "+421 123 456 789", "+44 7700 900123"]:
            with self.subTest(cislo):
                self.assertFalse(k(cislo)["ok"])


class Ucty(unittest.TestCase):
    def test_ucty(self):
        k = kontroly.kontrola_uctu
        self.assertEqual(k("19-2000145399/0800"), {"ok": True, "banka": "Česká spořitelna, a.s."})
        for u in ["123456789/0800", "124/0800", "2000145399/9999", "abc", "18-2000145399/0800"]:
            with self.subTest(u):
                self.assertFalse(k(u)["ok"])


class Jmena(unittest.TestCase):
    def test_uprava(self):
        for j, ceka in [
            ("jan novák-dvořák", "Jan Novák-Dvořák"), ("  JAN   NOVÁK ", "Jan Novák"), ("McDonald", "McDonald"),
            ("ludvig van beethoven", "Ludvig van Beethoven"), ("ing. jan novák ph.d.", "Ing. Jan Novák, Ph.D."),
            ("mudr. eva malá, csc.", "MUDr. Eva Malá, CSc."), ("Doc", "Doc"), ("o'brien", "O'Brien"),
        ]:
            with self.subTest(j):
                self.assertEqual(jmena.kontrola_jmena(j), {"ok": True, "format": ceka})

    def test_navrh_diakritiky(self):
        for j, ceka in [("Tomas Dvorak", "Tomáš Dvořák"), ("Eva Prochazkova", "Eva Procházková"), ("zdenek cerny", "Zdeněk Černý"),
                        ("Dvorak Tomas", "Dvořák Tomáš"), ("ing. jiri nemec", "Ing. Jiří Němec")]:
            with self.subTest(j):
                self.assertEqual(jmena.kontrola_jmena(j)["navrh"], ceka)
        for j in ["Tomáš Dvořák", "John Smith", "Jan Marek", "Nguyen Van An", "Jana Svobodová"]:
            with self.subTest(j):
                self.assertNotIn("navrh", jmena.kontrola_jmena(j))


SUBJEKT = {"ico": "00006947", "obchodniJmeno": "Ministerstvo  financí", "dic": "CZ00006947", "sidlo": {
    "nazevObce": "Praha", "nazevMestskehoObvodu": "Praha 1", "nazevUlice": "Letenská", "cisloDomovni": 525, "cisloOrientacni": 15,
    "nazevCastiObce": "Malá Strana", "kodAdresnihoMista": 21700184, "psc": 11800}}


class Firmy(unittest.TestCase):
    def setUp(self):
        self.a = firmy.Ares()
        self.posli = mock.patch.object(self.a, "_posli", return_value=SUBJEKT).start()
        self.addCleanup(mock.patch.stopall)

    def test_ico(self):
        self.assertTrue(firmy.platne_ico("27082440"))
        self.assertFalse(firmy.platne_ico("27082441"))
        for q in ("00006947", "6947".zfill(6), "000 06 947"):
            f = self.a.hledej(q)[0]
            self.assertEqual((f["nazev"], f["dic"], f["aktivni"]), ("Ministerstvo financí", "CZ00006947", True))
            self.assertEqual(f["adresa"]["text"], "Letenská 525/15, Malá Strana, 118 00 Praha 1")
        self.assertEqual(self.posli.call_count, 1)  # podruhé už z paměti

    def test_chybne_dotazy_nejdou_ven(self):
        for q in ("27082441", "12", "", "00000000"):
            self.assertEqual(self.a.hledej(q), [])
        self.posli.assert_not_called()

    def test_nazev(self):
        zanikla = {**SUBJEKT, "ico": "27082440", "obchodniJmeno": "Mini", "datumZaniku": "2020-01-01"}
        self.posli.return_value = {"ekonomickeSubjekty": [zanikla, {"obchodniJmeno": "závod bez IČO"}, SUBJEKT]}
        self.assertEqual([f["aktivni"] for f in self.a.hledej("mini")], [True, False])
        self.posli.return_value = None  # moc obecný název, ARES vrací 400
        self.assertEqual(self.a.hledej("praha"), [])

    def test_vlastni_limit(self):
        mock.patch.stopall()
        a = firmy.Ares()
        with mock.patch.object(firmy, "ZA_MINUTU", 2), mock.patch("urllib.request.urlopen", side_effect=OSError) as sit:
            for q in ("prvni", "druha", "treti"):
                with self.assertRaises(firmy.Nedostupne):
                    a.hledej(q)
        self.assertEqual(sit.call_count, 2)


if __name__ == "__main__":
    unittest.main()
