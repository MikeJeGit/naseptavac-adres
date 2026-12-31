import os
import tempfile
import unittest

from data import postav

from hledani import Hledac, podobna_slova, povolene_chyby


class Hledani(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.slozka = tempfile.TemporaryDirectory()
        cls.h = Hledac(postav(cls.slozka.name))

    @classmethod
    def tearDownClass(cls):
        cls.h._db().close()
        cls.slozka.cleanup()

    def prvni(self, dotaz, zacatek):
        r = self.h.hledej(dotaz)
        self.assertTrue(r, f"{dotaz}: nic")
        self.assertTrue(r[0]["text"].startswith(zacatek), f"{dotaz}: {[a['text'] for a in r]}")

    def test_poradi_podle_velikosti_obce(self):
        for dotaz, ceka in [
            ("Vaclavske nam", "Václavské náměstí 846/1, Nové Město, 110 00 Praha 1"),
            ("Vaclavske namesti 1", "Václavské náměstí 846/1, Nové Město"),
            ("Masarykova 1", "Masarykova 444/1, Brno-město"),
            ("Namesti Republiky 1", "náměstí Republiky 1078/1, Staré Město"),
            ("nam. Premysla Otakara", "nám. Přemysla Otakara II. 1/1, České Budějovice 1"),
            ("Dlouhá 5", "Dlouhá 11/5, Brno-město"),  # v Praze je jen 5a, přesné číslo vyhraje
        ]:
            with self.subTest(dotaz):
                self.prvni(dotaz, ceka)

    def test_bez_cisla_nabidne_ruzna_mesta(self):
        mesta = [a["obec"] for a in self.h.hledej("Vaclavske nam")]
        self.assertEqual(mesta[:5], ["Praha 1", "Kladno", "Písek", "Beroun", "Letohrad"])

    def test_zkratky_a_zbytecna_slova(self):
        for dotaz, ceka in [
            ("Vaclavske nam. 1", "Václavské náměstí 846/1"),
            ("nam. Miru 1", "náměstí Míru 820/1, Vinohrady"),
            ("ceske budejovice namesti premysla otakar", "nám. Přemysla Otakara II. 1/1"),
            ("ul. Vodickova 10", "Vodičkova 677/10"),
            ("ulice Vodickova 10", "Vodičkova 677/10"),
            ("Kaprova c.p. 42", "Kaprova 42/14"),
            ("Kaprova č. p. 42", "Kaprova 42/14"),
            ("Kaprova č.o. 14", "Kaprova 42/14"),
        ]:
            with self.subTest(dotaz):
                self.prvni(dotaz, ceka)
        tr = [a["text"] for a in self.h.hledej("tr. Miru 60")]
        self.assertEqual({t.split(",")[0] for t in tr[:2]}, {"třída Míru 60", "tř. Míru 95/60"})

    def test_evidencni_cislo(self):
        r = self.h.hledej("c. ev. 10 Praha")
        self.assertEqual([a["radek"] for a in r], ["Dubeč č. ev. 10"])
        self.assertEqual(r[0]["cp"], "E10")
        self.assertEqual(self.h.hledej("Dubeč 10")[0]["cp"], "10")  # dům před chatou

    def test_preklepy(self):
        for dotaz, ceka in [
            ("Vaclvske namesti", "Václavské náměstí 846/1"),
            ("Jindriska 14", "Jindřišská 901/14"),
            ("Vodickvoa 10", "Vodičkova 677/10"),
            ("Prhaa 1 Vodickova", "Vodičkova 677/10"),
            ("Nardoni 10", "Národní 58/10"),
            ("vaclavks", "Václavské náměstí"),  # překlep v nedopsaném slově
        ]:
            with self.subTest(dotaz):
                self.prvni(dotaz, ceka)

    def test_cisla(self):
        for dotaz, ceka in [
            ("Dlouhá 705/16", "Dlouhá 705/16"), ("dlouha 16", "Dlouhá 705/16"), ("dlouha 705 16", "Dlouhá 705/16"),
            ("dlouha 5a", "Dlouhá 923/5a"), ("Dlouha16", "Dlouhá 705/16"), ("Praha 1 Vodickova 36", "Vodičkova 704/36"),
            ("Vodickova 10, Praha", "Vodičkova 677/10"), ("28. rijna 5 Ostrava", "28. října 297/5"),
            ("Praha 5 nadrazni 7", "Nádražní 32/7"), ("110 00 Vodickova 36", "Vodičkova 704/36"),
            ("11000 Vodickova 36", "Vodičkova 704/36"), ("Vodickova 36, 110 00 Praha 1", "Vodičkova 704/36"),
            ("Horni Lhota 1", "Horní Lhota 1, 763 23 Horní Lhota"),
        ]:
            with self.subTest(dotaz):
                self.prvni(dotaz, ceka)

    def test_tvar_odpovedi(self):
        self.assertEqual({k: v for k, v in self.h.hledej("Vodickova 36")[0].items() if k != "kod"}, {
            "radek": "Vodičkova 704/36", "castObce": "Nové Město", "obec": "Praha 1", "psc": "11000", "ulice": "Vodičkova",
            "castPlna": "Nové Město", "cp": "704", "co": "36", "text": "Vodičkova 704/36, Nové Město, 110 00 Praha 1"})

    def test_nesmysly(self):
        for dotaz in ["", "ab", "   ", "xqzwvvk", '"', "* OR *", "Bratislava Hlavna", "1 2 3 4 5 6 7 8", "%%%", "ž" * 120, "9" * 120]:
            with self.subTest(dotaz):
                self.assertEqual(self.h.hledej(dotaz), [])
        self.h.hledej('NEAR("praha" AND')  # operátory fulltextu se berou jako obyčejná slova
        self.assertLessEqual(len(self.h.hledej("vyplnova")), 7)

    def test_podobna_slova_jako_hruba_sila(self):
        """Zrychlené hledání musí dát totéž jako porovnání s každým slovem zvlášť."""
        from emaily import vzdalenost
        slovnik = sorted({"praha", "prah", "pracha", "parha", "plana", "brno", "berno", "namesti", "namestek", "miru", "mir", "a", "vodickova"})
        for slovo in ["prhaa", "praha", "brn", "namseti", "vodickvoa", "miur", "xyz"]:
            for chyb in (1, 2):
                nalez = {(s, d) for s, d, zacatek in podobna_slova(slovo, slovnik, chyb) if not zacatek}
                self.assertEqual(nalez, {(s, vzdalenost(slovo, s)) for s in slovnik if vzdalenost(slovo, s) <= chyb}, slovo)
        self.assertEqual(povolene_chyby("nam"), 0)

    def test_stara_databaze_se_odmitne(self):
        import sqlite3
        cesta = os.path.join(self.slozka.name, "stara.sqlite")
        d = sqlite3.connect(cesta)
        d.executescript("CREATE TABLE meta (klic, hodnota); INSERT INTO meta VALUES ('schema', '1');")
        d.close()
        with self.assertRaises(ValueError):
            Hledac(cesta)


if __name__ == "__main__":
    unittest.main()
