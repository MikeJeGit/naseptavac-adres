"""Testy velké databáze jmen, návrhů diakritiky, překlepů, nepřechýlených příjmení, cizích jmen, /api/jmena a widgetu."""
from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import threading
import time
import tracemalloc
import unittest
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import data  # noqa: F401  přidá kořen repa do cesty

import jmena
import jmena_import
import server

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


class DatabazeJmen(unittest.TestCase):
    def test_databaze_nactena_a_velka(self):
        db = jmena._db()
        self.assertGreaterEqual(len(db.krestni_radky), 3000)
        self.assertGreaterEqual(len(db.prijmeni_radky), 17000)

    def test_chybejici_tsv_neshodi_kontrolu(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.object(jmena, "ZDE", Path(td)):
            jmena._db.cache_clear()
            try:
                self.assertEqual(jmena.kontrola_jmena("jan novák"), {"ok": True, "format": "Jan Novák"})
                self.assertEqual(jmena.hledej_jmena("nov", "prijmeni"), [])
            finally:
                jmena._db.cache_clear()

    def test_import_z_csv_a_sqlite(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            csv_cesta = p / "korpus.csv"
            csv_cesta.write_text(
                "jmeno,typ,pohlavi,obourodne,zdroj,cetnost_csu,poradi_csu,cetnost_wd\n"
                "Žofie,krestni,F,0,ČSÚ,159,25,12\n"
                "Novák,prijmeni,M,0,Wikidata,0,,362\n",
                encoding="utf-8",
            )
            cizi = {
                "collected": {"uk_prijmeni": [["Q1", 72]]},
                "entities": {"Q1": {"labels": {"en": "Shevchenko"}, "P31": ["Q101352"]}},
            }
            vystup_csv = p / "out1.tsv"
            stat1 = jmena_import.sestav(csv_cesta, vystup_csv, cizi)
            self.assertEqual(stat1["celkem"], 3)
            self.assertEqual(stat1["pridano_cizich"], 1)

            sql_cesta = p / "korpus.sqlite"
            conn = sqlite3.connect(str(sql_cesta))
            conn.execute(
                "CREATE TABLE jmena (jmeno TEXT, typ TEXT, pohlavi TEXT, obourodne INTEGER, "
                "cetnost_csu INTEGER, poradi_csu INTEGER, cetnost_wd INTEGER)"
            )
            conn.execute("INSERT INTO jmena VALUES ('Žofie','krestni','F',0,159,25,12)")
            conn.execute("INSERT INTO jmena VALUES ('Novák','prijmeni','M',0,0,NULL,362)")
            conn.commit()
            conn.close()
            vystup_sql = p / "out2.tsv"
            stat2 = jmena_import.sestav(sql_cesta, vystup_sql, cizi)
            self.assertEqual(stat2["celkem"], 3)
            self.assertEqual(vystup_csv.read_text(encoding="utf-8"), vystup_sql.read_text(encoding="utf-8"))


class DiakritikaAPreklepy(unittest.TestCase):
    def test_diakritika_z_cele_databaze(self):
        for vstup, ceka in [
            ("novak", "Novák"),
            ("zofie", "Žofie"),
            ("Vaclav Krizek", "Václav Křížek"),
            ("Dalibor Dvoracek", "Dalibor Dvořáček"),
            ("Vlasta Kratochvilova", "Vlasta Kratochvílová"),
            ("Milena Taborska", "Milena Táborská"),
            ("Radim Bezdek", "Radim Bezděk"),
            ("Sona Sykorova", "Soňa Sýkorová"),
            ("Bozena Kratka", "Božena Krátká"),
            ("Lubos Zeleny", "Luboš Zelený"),
            ("Lubomir Havlicek", "Lubomír Havlíček"),
            ("Klara Petrasova", "Klára Petrášová"),
        ]:
            with self.subTest(vstup):
                r = jmena.kontrola_jmena(vstup)
                self.assertTrue(r["ok"])
                self.assertEqual(r.get("navrh"), ceka)
                # Nikdy samočinně nepřepisuje diakritiku do `format`
                self.assertNotEqual(r["format"], ceka)

    def test_nejednoznacne_tvary_jen_nabizi_a_castejsi_prvni(self):
        for vstup, ceka in [("Vitek", "Vítek"), ("Zak", "Žák"), ("Cerny", "Černý"), ("Kolar", "Kolář")]:
            with self.subTest(vstup):
                r = jmena.kontrola_jmena(vstup)
                self.assertEqual(r["format"], vstup)
                self.assertEqual(r["navrh"], ceka)
        # U Koláře existuje i varianta Kolár, častější Kolář musí být první
        r_kolar = jmena.kontrola_jmena("Kolar")
        self.assertEqual(r_kolar["navrh"], "Kolář")
        if "navrhy" in r_kolar:
            self.assertEqual(r_kolar["navrhy"][0], "Kolář")

    def test_platna_jmena_bez_hacku_bez_falesneho_navrhu(self):
        for vstup in [
            "Jan Marek", "Robert Holub", "Zdenka Nováková", "Marian Kopecký",
            "Florian Novák", "Magdalena Dvořáková", "Valerie Nováková", "Tobias Novák",
        ]:
            with self.subTest(vstup):
                r = jmena.kontrola_jmena(vstup)
                self.assertTrue(r["ok"])
                self.assertNotIn("navrh", r)

    def test_preklepy_vzdalenost_jedna_jen_navrh(self):
        for vstup, ceka in [
            ("Tomás", "Tomáš"),
            ("Jirí", "Jiří"),
            ("Vojtch", "Vojtěch"),
            ("Tomás Novak", "Tomáš Novák"),
            ("Jirí Dvorak", "Jiří Dvořák"),
            ("Vojtch Cerny", "Vojtěch Černý"),
        ]:
            with self.subTest(vstup):
                r = jmena.kontrola_jmena(vstup)
                self.assertTrue(r["ok"])
                self.assertEqual(r["navrh"], ceka)
                self.assertNotEqual(r["format"], ceka)

    def test_neprechylena_zenska_prijmeni_bez_chyby_i_bez_upravy(self):
        for vstup in [
            "Jana Novák", "Eva Novotný", "Tereza Veselý", "Petra Dvořák",
            "Anna Marek", "Eliška Černý", "Marie Procházka", "Kateřina Sedláček",
            "Barbora Beneš", "Lucie Havlíček",
        ]:
            with self.subTest(vstup):
                self.assertEqual(jmena.kontrola_jmena(vstup), {"ok": True, "format": vstup})
        # Ženské křestní + nepřechýlené příjmení bez háčků nabídne jen háčky, nepřechyluje
        self.assertEqual(jmena.kontrola_jmena("Jana Novak")["navrh"], "Jana Novák")
        self.assertEqual(jmena.kontrola_jmena("Eva Cerny")["navrh"], "Eva Černý")

    def test_cizi_jmena_bez_chyby_a_bez_falesnych_navrhu(self):
        cizi = [
            "Volodymyr Shevchenko", "Olena Kovalenko", "Taras Tkachenko", "Kateryna Kravchenko",
            "Nguyen Van An", "Tran Minh Tuan", "Pham Thi Linh", "Le Hoang Nam",
            "Piotr Kowalski", "Krzysztof Nowak", "Agnieszka Dąbrowska", "Zofia Mazur",
            "Hans Müller", "Klaus Schmidt", "Stefan Meyer", "Tobias Zimmermann",
            "Jozef Kováč", "Miroslav Tóth", "Ľubomír Molnár", "Zuzana Kováčová",
        ]
        for vstup in cizi:
            with self.subTest(vstup):
                r = jmena.kontrola_jmena(vstup)
                self.assertTrue(r["ok"])
                self.assertNotIn("chyba", r)
                self.assertNotIn("navrh", r)


class NaseptavaniAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.LIMIT = server.Limit(10_000)
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), server.Obsluha)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def get_json(self, cesta: str, **q) -> tuple[int, dict]:
        u = self.url + cesta + ("?" + urllib.parse.urlencode(q) if q else "")
        with urllib.request.urlopen(u, timeout=5) as r:
            return r.status, json.loads(r.read())

    def test_api_jmena_krestni_prijmeni_a_predpona(self):
        for cesta in ("/api/jmena", "/_naseptavac/api/jmena"):
            kod, d = self.get_json(cesta, q="nov", typ="prijmeni")
            self.assertEqual(kod, 200)
            self.assertLessEqual(len(d["jmena"]), 7)
            self.assertEqual(d["jmena"][0]["text"], "Novák")
            self.assertTrue(all(x["typ"] == "prijmeni" for x in d["jmena"]))

        kod, d = self.get_json("/api/jmena", q="zof", typ="krestni")
        self.assertEqual(kod, 200)
        self.assertEqual(d["jmena"][0]["text"], "Žofie")
        self.assertEqual(d["jmena"][0]["typ"], "krestni")

        # Dvořáková a cizí jména
        _, dv = self.get_json("/api/jmena", q="dvorak", typ="prijmeni")
        self.assertIn("Dvořáková", [x["text"] for x in dv["jmena"]])
        _, ua = self.get_json("/api/jmena", q="shev", typ="prijmeni")
        self.assertEqual(ua["jmena"][0]["text"], "Shevchenko")
        _, vn = self.get_json("/api/jmena", q="nguy", typ="prijmeni")
        self.assertEqual(vn["jmena"][0]["text"], "Nguyen")

        # Prázdný nebo neznámý typ
        self.assertEqual(self.get_json("/api/jmena", q="", typ="krestni")[1], {"jmena": []})
        self.assertEqual(self.get_json("/api/jmena", q="nov", typ="neznamy")[1], {"jmena": []})

    def test_rychlost_a_pamet(self):
        jmena._db.cache_clear()
        tracemalloc.start()
        jmena._db()
        aktualni, _ = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        self.assertLess(aktualni, 30 * 1024 * 1024)

        # Zahřátí a měření HTTP odpovědi do 20 ms
        self.get_json("/api/jmena", q="nov", typ="prijmeni")
        casy = []
        for q, typ in [("nov", "prijmeni"), ("tom", "krestni"), ("zof", "krestni"), ("dvorak", "prijmeni"), ("čern", "prijmeni")]:
            t0 = time.perf_counter()
            self.get_json("/api/jmena", q=q, typ=typ)
            casy.append((time.perf_counter() - t0) * 1000)
        self.assertLess(max(casy), 20.0)


@unittest.skipUnless(sync_playwright, "chybí playwright")
class WidgetJmena(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.LIMIT = server.Limit(10_000)
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), server.Obsluha)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_port}"
        cls.p = sync_playwright().start()
        cls.b = cls.p.chromium.launch(executable_path=os.environ.get("CHROMIUM") or None)

    @classmethod
    def tearDownClass(cls):
        cls.b.close()
        cls.p.stop()
        cls.srv.shutdown()
        cls.srv.server_close()

    def otevri_formular(self, sirka: int = 1280, vyska: int = 800):
        s = self.b.new_page(viewport={"width": sirka, "height": vyska})
        s.set_default_timeout(4000)
        s.route(
            self.url + "/test-jmena",
            lambda r: r.fulfill(
                status=200,
                content_type="text/html; charset=utf-8",
                body=(
                    '<!doctype html><html lang="cs"><head><meta charset="utf-8">'
                    '<meta name="viewport" content="width=device-width,initial-scale=1">'
                    '<style>body{font:16px system-ui;padding:16px;margin:0}input{width:100%;height:44px;box-sizing:border-box;margin:6px 0 14px}</style>'
                    '</head><body><form onsubmit="return false">'
                    '<label for="kr">Křestní jméno</label><input id="kr" name="first_name" autocomplete="given-name">'
                    '<label for="pr">Příjmení</label><input id="pr" name="last_name" autocomplete="family-name">'
                    '<label for="ce">Celé jméno</label><input id="ce" name="full_name" autocomplete="name">'
                    '</form><script src="/naseptavac.js" defer></script></body></html>'
                ),
            ),
        )
        chyby = []
        s.on("pageerror", lambda e: chyby.append(str(e)))
        s.goto(self.url + "/test-jmena")
        s.wait_for_function("() => document.querySelector('#kr').getAttribute('role') === 'combobox'")
        return s, chyby

    def test_given_family_a_name_klavesnice_i_ctecka(self):
        s, chyby = self.otevri_formular(1280, 800)
        try:
            # given-name: klávesnice + ARIA
            s.click("#kr")
            s.keyboard.type("zof")
            s.wait_for_selector("[role=option]")
            self.assertEqual(s.get_attribute("#kr", "aria-expanded"), "true")
            self.assertEqual(s.get_attribute("[role=listbox]", "aria-label"), "Návrhy křestních jmen")
            s.keyboard.press("ArrowDown")
            self.assertEqual(s.get_attribute("#kr", "aria-activedescendant"), "naseptavac-0")
            self.assertEqual(s.get_attribute("#naseptavac-0", "aria-selected"), "true")
            s.keyboard.press("Enter")
            self.assertEqual(s.input_value("#kr"), "Žofie")
            self.assertEqual(s.get_attribute("#kr", "aria-expanded"), "false")

            # family-name: kliknutí myší
            s.click("#pr")
            s.keyboard.type("nov")
            s.wait_for_selector("[role=option]")
            self.assertEqual(s.get_attribute("[role=listbox]", "aria-label"), "Návrhy příjmení")
            s.click("[role=option] >> nth=0")
            self.assertEqual(s.input_value("#pr"), "Novák")

            # name: nejdřív křestní, pak příjmení, pak Escape
            s.click("#ce")
            s.keyboard.type("tom")
            s.wait_for_selector("[role=option]")
            s.keyboard.press("ArrowDown")
            s.keyboard.press("Enter")
            self.assertEqual(s.input_value("#ce"), "Tomáš ")
            s.keyboard.type("dvor")
            s.wait_for_selector("[role=option]")
            self.assertEqual(s.get_attribute("[role=listbox]", "aria-label"), "Návrhy příjmení")
            s.click("[role=option] >> nth=0")
            self.assertEqual(s.input_value("#ce"), "Tomáš Dvořák")

            # Překlep na blur (role=status, aria-live=polite), samočinně nepřepíše
            s.fill("#ce", "")
            s.click("#ce")
            s.keyboard.type("Vojtch Novak")
            s.keyboard.press("Tab")
            s.wait_for_selector("text=Vojtěch Novák")
            self.assertEqual(s.input_value("#ce"), "Vojtch Novak")
            self.assertEqual(s.get_attribute(".naseptavac-hlaska", "aria-live"), "polite")
            s.click("text=Vojtěch Novák")
            self.assertEqual(s.input_value("#ce"), "Vojtěch Novák")
            self.assertEqual(chyby, [])
        finally:
            s.close()

    def test_mobil_390px_bez_pretekani(self):
        s, chyby = self.otevri_formular(390, 844)
        try:
            s.click("#pr")
            s.keyboard.type("dvorak")
            s.wait_for_selector("[role=option]")
            box = s.locator("[role=listbox]").bounding_box()
            self.assertIsNotNone(box)
            self.assertGreaterEqual(box["x"], 0)
            self.assertLessEqual(box["x"] + box["width"], 390.5)
            s.click("[role=option] >> nth=1")
            self.assertEqual(s.input_value("#pr"), "Dvořáková")
            self.assertEqual(chyby, [])
        finally:
            s.close()


if __name__ == "__main__":
    unittest.main()
