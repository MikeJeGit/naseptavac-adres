"""Integrační testy spojených dat, ochrany rodného čísla v DIČ, aliasů zemí a poznámek ke spojení."""
from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock

import data  # noqa: F401  přidá kořen repa do cesty

import dic
import emaily
import jmena
import server
import zeme

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


class PoznamkyKeSpojeni(unittest.TestCase):
    def test_jmena_vietnamske_van_hus_a_jose_garcia(self):
        # Nguyen Van Thanh: zachovat velké Van i u celomalého/celovelkého vstupu
        self.assertEqual(jmena.kontrola_jmena("Nguyen Van Thanh"), {"ok": True, "format": "Nguyen Van Thanh"})
        self.assertEqual(jmena.kontrola_jmena("nguyen van thanh"), {"ok": True, "format": "Nguyen Van Thanh"})
        self.assertEqual(jmena.kontrola_jmena("NGUYEN VAN THANH"), {"ok": True, "format": "Nguyen Van Thanh"})
        self.assertEqual(jmena.kontrola_jmena("Nguyen Van An"), {"ok": True, "format": "Nguyen Van An"})
        # Uživatel napsal malé van: respektovat; nevietnamský celomalý vstup nechá malé van
        self.assertEqual(jmena.kontrola_jmena("Ludwig van Beethoven"), {"ok": True, "format": "Ludwig van Beethoven"})
        self.assertEqual(jmena.kontrola_jmena("ludvig van beethoven"), {"ok": True, "format": "Ludvig van Beethoven"})
        # Jan Hus nesmí být přebit slovenským Hús
        self.assertEqual(jmena.kontrola_jmena("Jan Hus"), {"ok": True, "format": "Jan Hus"})
        # Jose Garcia nesmí nabízet částečnou diakritiku jen na jednom slově
        self.assertEqual(jmena.kontrola_jmena("Jose Garcia"), {"ok": True, "format": "Jose Garcia"})

    def test_zeme_bezne_nazvy_a_neblokujici_neznama(self):
        for vstup, kod in [
            ("Holandsko", "NL"),
            ("Anglie", "GB"),
            ("Velká Británie", "GB"),
            ("Kosovo", "XK"),
            ("Amerika", "US"),
            ("USA", "US"),
        ]:
            with self.subTest(vstup):
                r = zeme.kontrola_zeme(vstup)
                self.assertTrue(r["ok"], r)
                self.assertEqual(r["kod"], kod)
                r_api = zeme.kontrola_zeme_api(vstup)
                self.assertTrue(r_api["ok"], r_api)
                self.assertEqual(r_api["kod"], kod)
        # Neznámá země je v API jen neblokující upozornění
        nezn = zeme.kontrola_zeme_api("Atlantida")
        self.assertTrue(nezn["ok"])
        self.assertIs(nezn["znama"], False)
        self.assertIn("varovani", nezn)

    def test_dic_rodne_cislo_nejde_do_vies_ani_do_pameti(self):
        klient = dic.Vies()
        with mock.patch.object(klient, "_posli") as posli:
            for vstup in ("CZ8501011234", "CZ530101123", "cz 850101 1234"):
                with self.subTest(vstup):
                    self.assertTrue(dic.je_cz_rc_dic(vstup))
                    r = dic.kontrola_dic(vstup, overit_vies=True, klient=klient)
                    self.assertTrue(r["ok"])
                    self.assertIsNone(r["vies"])
                    self.assertTrue(r.get("fyzicka_osoba"))
            posli.assert_not_called()
            self.assertEqual(len(klient._pamet), 0)

    def test_email_kontrola_vs_api_vrstva(self):
        with mock.patch.object(emaily, "stav_domeny_mail", return_value="neovereno"):
            self.assertEqual(emaily.kontrola_emailu("jan@gmail.con"), {"ok": True, "navrh": "jan@gmail.com"})
            api_r = emaily.kontrola_emailu_api("jan@gmail.con")
            self.assertEqual(api_r["oprava"], "jan@gmail.com")
            self.assertEqual(api_r["oprava_z"], ".con")
            self.assertEqual(api_r["oprava_na"], ".com")

    def test_dockerfile_obsahuje_vsechny_datove_soubory(self):
        koren = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(koren, "Dockerfile"), encoding="utf-8") as f:
            df = f.read()
        for soubor in (
            "*.py", "VERSION", "banky.json", "banky_czsk.json", "datovky_ovm.json",
            "dic_staty.json", "jednorazove.txt", "jmena.tsv", "nace.json",
            "postovni_servery.json", "tld.txt", "zeme.json",
        ):
            with self.subTest(soubor):
                self.assertIn(soubor, df)


class NoveEndpointyServeru(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.slozka = tempfile.TemporaryDirectory()
        server.DB_CESTA, server._hledac = data.postav(cls.slozka.name), None
        server.LIMIT = server.Limit(10_000)
        server.DNS_LIMIT = server.Limit(10_000)
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), server.Obsluha)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.slozka.cleanup()

    def get(self, cesta: str, **q):
        u = self.url + cesta + ("?" + urllib.parse.urlencode(q) if q else "")
        with urllib.request.urlopen(u, timeout=5) as r:
            return r.status, json.loads(r.read())

    def test_vsechny_nove_endpointy(self):
        kod, d = self.get("/api/banky", q="FIOBCZPP")
        self.assertEqual(kod, 200)
        self.assertEqual(d["banky"][0]["kod"], "2010")

        kod, d = self.get("/api/iban", ucet="19-2000145399/0800", zeme="CZ")
        self.assertEqual(kod, 200)
        self.assertEqual(d["iban"], "CZ6508000000192000145399")

        kod, d = self.get("/api/zeme", q="holandsko")
        self.assertEqual(kod, 200)
        self.assertEqual(d["zeme"][0]["kod"], "NL")

        kod, d = self.get("/api/datovky", q="okresni soud brno")
        self.assertEqual(kod, 200)
        self.assertTrue(any(x["id"] == "w7wabin" for x in d["datovky"]))

        kod, d = self.get("/api/nace", q="programovani")
        self.assertEqual(kod, 200)
        self.assertTrue(any(x["kod"].startswith("62.10") for x in d["nace"]))

        kod, d = self.get(
            "/api/kontrola",
            iban="CZ65 0800 0000 1920 0014 5399",
            zeme="Kosovo",
            dic="CZ00006947",
            datovka="xzeaauv",
            nace="62.10.9",
        )
        self.assertEqual(kod, 200)
        self.assertTrue(d["iban"]["ok"] and d["iban"]["bic"] == "GIBACZPX")
        self.assertTrue(d["zeme"]["ok"] and d["zeme"]["kod"] == "XK")
        self.assertTrue(d["dic"]["ok"] and d["dic"]["dic"] == "CZ00006947")
        self.assertTrue(d["datovka"]["ok"] and d["datovka"]["ovm"])
        self.assertTrue(d["nace"]["ok"] and d["nace"]["kod"] == "62.10.9")


@unittest.skipUnless(sync_playwright, "chybí playwright")
class WidgetNoveModulyAOchranaRC(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.slozka = tempfile.TemporaryDirectory()
        server.DB_CESTA, server._hledac = data.postav(cls.slozka.name), None
        server.LIMIT = server.Limit(10_000)
        server.DNS_LIMIT = server.Limit(10_000)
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
        cls.slozka.cleanup()

    def test_dic_rodne_cislo_neopusti_prohlizec(self):
        s = self.b.new_page(viewport={"width": 1280, "height": 800})
        s.set_default_timeout(4000)
        pozadavky = []
        s.on("request", lambda req: pozadavky.append(req.url))
        try:
            s.goto(self.url + "/")
            pozadavky.clear()
            s.click("#dic")
            s.keyboard.type("CZ8501011234")
            s.keyboard.press("Tab")
            s.wait_for_selector("text=ověřeno jen v prohlížeči")
            s.wait_for_timeout(300)
            self.assertEqual([u for u in pozadavky if "/api/" in u], [])
        finally:
            s.close()

    def test_iban_zeme_datovka_nace_ve_widgetu(self):
        s = self.b.new_page(viewport={"width": 1280, "height": 800})
        s.set_default_timeout(4000)
        chyby = []
        s.on("pageerror", lambda e: chyby.append(str(e)))
        try:
            s.goto(self.url + "/")
            # IBAN
            s.click("#iban")
            s.keyboard.type("cz6508000000192000145399")
            s.keyboard.press("Tab")
            s.wait_for_selector("text=GIBACZPX")
            self.assertEqual(s.input_value("#iban"), "CZ65 0800 0000 1920 0014 5399")
            # Země (Holandsko -> Nizozemské království)
            s.click("#zeme")
            s.keyboard.type("Holandsko")
            s.keyboard.press("Tab")
            s.wait_for_function("() => document.querySelector('#zeme').value === 'Nizozemské království'")
            # Datová schránka našeptávání
            s.click("#datovka")
            s.keyboard.type("okresni soud brno")
            s.wait_for_selector("[role=option]")
            s.click("[role=option] >> nth=0")
            self.assertEqual(len(s.input_value("#datovka")), 7)
            # NACE našeptávání
            s.click("#nace")
            s.keyboard.type("programovani")
            s.wait_for_selector("[role=option]")
            s.click("[role=option] >> nth=0")
            self.assertTrue(s.input_value("#nace").startswith("62.10"))
            self.assertEqual(chyby, [])
        finally:
            s.close()


if __name__ == "__main__":
    unittest.main()
