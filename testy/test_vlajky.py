"""Testy vlajek zemí u našeptávání adres: API kód země, SVG vlajky, přístupnost, vypnutí, tmavý režim a 390 px."""
from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import data
import test_slovensko

import hledani
import server

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

KOREN = Path(__file__).resolve().parent.parent


class TestVlajkyApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.slozka = tempfile.TemporaryDirectory()
        cls.orig_cz = server.DB_CESTA
        cls.orig_sk = server.DB_SK_CESTA
        server.DB_CESTA = data.postav(cls.slozka.name)
        server.DB_SK_CESTA = test_slovensko.postav_sk(cls.slozka.name)
        if hasattr(server, "zavri_db"):
            server.zavri_db()
        else:
            if server._hledac is not None:
                server._hledac.close()
                server._hledac = None
            if server._hledac_sk is not None:
                server._hledac_sk.close()
                server._hledac_sk = None
        server.LIMIT = server.Limit(10_000)
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), server.Obsluha)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        if hasattr(server, "zavri_db"):
            server.zavri_db()
        else:
            if server._hledac is not None:
                server._hledac.close()
                server._hledac = None
            if server._hledac_sk is not None:
                server._hledac_sk.close()
                server._hledac_sk = None
        server.DB_CESTA = cls.orig_cz
        server.DB_SK_CESTA = cls.orig_sk
        cls.slozka.cleanup()

    def get(self, cesta: str, **q):
        u = self.url + cesta + ("?" + urllib.parse.urlencode(q) if q else "")
        with urllib.request.urlopen(u, timeout=5) as r:
            return r.status, json.loads(r.read())

    def test_api_adresy_vzdy_vraci_kod_zeme_a_zachova_stara_pole(self):
        # Výchozí český dotaz bez parametru zeme
        kod, cz = self.get("/api/adresy", q="Vodickova 36")
        self.assertEqual(kod, 200)
        self.assertTrue(cz["adresy"])
        for a in cz["adresy"]:
            self.assertEqual(a.get("zeme"), "CZ")
            for klic in ("kod", "radek", "castObce", "obec", "psc", "ulice", "castPlna", "cp", "co", "text"):
                self.assertIn(klic, a)

        # Slovenský dotaz
        kod, sk = self.get("/api/adresy", q="Hodzovo namestie 1", zeme="SK")
        self.assertEqual(kod, 200)
        self.assertTrue(sk["adresy"])
        self.assertTrue(all(a.get("zeme") == "SK" for a in sk["adresy"]))

        # Kombinace CZ + SK
        kod, oba_cz = self.get("/api/adresy", q="Vaclavske nam", zeme="CZ,SK")
        self.assertEqual(kod, 200)
        self.assertTrue(oba_cz["adresy"])
        self.assertTrue(all(a.get("zeme") == "CZ" for a in oba_cz["adresy"]))

        kod, oba_sk = self.get("/api/adresy", q="Pribinova 2", zeme="CZ,SK")
        self.assertEqual(kod, 200)
        self.assertTrue(oba_sk["adresy"])
        self.assertTrue(all(a.get("zeme") == "SK" for a in oba_sk["adresy"]))

    def test_hledani_vzdy_zeme_parametr_zpetne_kompatibilni(self):
        with tempfile.TemporaryDirectory() as td, hledani.Hledac(data.postav(td)) as h:
            mapa = {"CZ": h}
            stary = hledani.hledej_vice(mapa, "Vaclavske nam", ("CZ",))
            novy = hledani.hledej_vice(mapa, "Vaclavske nam", ("CZ",), vzdy_zeme=True)
            self.assertTrue(stary and "zeme" not in stary[0])
            self.assertTrue(novy and novy[0]["zeme"] == "CZ")


@unittest.skipUnless(sync_playwright, "chybí playwright")
class TestVlajkyWidget(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.slozka = tempfile.TemporaryDirectory()
        cls.orig_cz = server.DB_CESTA
        cls.orig_sk = server.DB_SK_CESTA
        server.DB_CESTA = data.postav(cls.slozka.name)
        server.DB_SK_CESTA = test_slovensko.postav_sk(cls.slozka.name)
        if hasattr(server, "zavri_db"):
            server.zavri_db()
        else:
            if server._hledac is not None:
                server._hledac.close()
                server._hledac = None
            if server._hledac_sk is not None:
                server._hledac_sk.close()
                server._hledac_sk = None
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
        if hasattr(server, "zavri_db"):
            server.zavri_db()
        else:
            if server._hledac is not None:
                server._hledac.close()
                server._hledac = None
            if server._hledac_sk is not None:
                server._hledac_sk.close()
                server._hledac_sk = None
        server.DB_CESTA = cls.orig_cz
        server.DB_SK_CESTA = cls.orig_sk
        cls.slozka.cleanup()

    def test_vlajky_cz_sk_svg_pristupnost_a_zadne_cizi_obrazky(self):
        ctx = self.b.new_context(viewport={"width": 1280, "height": 900}, color_scheme="light")
        s = ctx.new_page()
        s.set_default_timeout(5000)
        chyby, cizi_req = [], []
        s.on("pageerror", lambda e: chyby.append(str(e)))
        s.on("request", lambda r: cizi_req.append(r.url) if not r.url.startswith(self.url) else None)
        try:
            s.goto(self.url + "/")
            s.evaluate("document.addEventListener('naseptavac:adresa', e => window.vybrana = e.detail)")
            s.click("#adresa")
            s.keyboard.type("Vaclavske nam")
            s.wait_for_selector("[role=option] .naseptavac-vlajka svg")

            info = s.evaluate("""() => {
                const lb = document.querySelector('[role=listbox]');
                const opt = lb.querySelector('[role=option]');
                const vl = opt.querySelector('.naseptavac-vlajka');
                const svg = vl && vl.querySelector('svg');
                const hl = opt.querySelector('.naseptavac-adresa-hlavni');
                const ob = opt.querySelector('.naseptavac-adresa-obec');
                const kod = opt.querySelector('.naseptavac-zeme-kod');
                const sr = opt.querySelector('.naseptavac-sr');
                return {
                    imgs: lb.querySelectorAll('img').length,
                    maEmoji: /[\\u{1F1E6}-\\u{1F1FF}]/u.test(lb.textContent),
                    vlHidden: vl.getAttribute('aria-hidden'),
                    vlTitle: vl.getAttribute('title'),
                    vlRadius: getComputedStyle(vl).borderRadius,
                    svgTag: svg && svg.tagName.toLowerCase(),
                    hlWeight: parseInt(getComputedStyle(hl).fontWeight, 10),
                    hlText: hl.textContent,
                    obText: ob.textContent,
                    kodText: kod.textContent,
                    srText: sr.textContent,
                };
            }""")
            self.assertEqual(info["imgs"], 0)
            self.assertFalse(info["maEmoji"])
            self.assertEqual(info["vlHidden"], "true")
            self.assertEqual(info["vlTitle"], "Česká republika")
            self.assertEqual(info["vlRadius"], "50%")
            self.assertEqual(info["svgTag"], "svg")
            self.assertGreaterEqual(info["hlWeight"], 600)
            self.assertIn("Václavské náměstí", info["hlText"])
            self.assertIn("Praha 1", info["obText"])
            self.assertEqual(info["kodText"], "CZ")
            self.assertIn("Česká republika", info["srText"])

            # Výběr klávesnicí přenese i zeme v události naseptavac:adresa
            s.keyboard.press("ArrowDown")
            s.keyboard.press("Enter")
            self.assertEqual(s.evaluate("window.vybrana && window.vybrana.zeme"), "CZ")

            # Slovenský režim: vlajka SK + text Slovensko pro čtečku
            s.click('button[data-zeme="SK"]')
            s.fill("#adresa", "")
            s.click("#adresa")
            s.keyboard.type("Hodzovo namestie 1")
            s.wait_for_selector("[role=option] .naseptavac-vlajka svg")
            sk_info = s.evaluate("""() => {
                const opt = document.querySelector('[role=option]');
                return {
                    title: opt.querySelector('.naseptavac-vlajka').getAttribute('title'),
                    kod: opt.querySelector('.naseptavac-zeme-kod').textContent,
                    sr: opt.querySelector('.naseptavac-sr').textContent,
                    svgPaths: opt.querySelectorAll('.naseptavac-vlajka svg path').length,
                };
            }""")
            self.assertEqual(sk_info["title"], "Slovensko")
            self.assertEqual(sk_info["kod"], "SK")
            self.assertIn("Slovensko", sk_info["sr"])
            self.assertGreaterEqual(sk_info["svgPaths"], 3)
            self.assertEqual(cizi_req, [])
            self.assertEqual(chyby, [])
        finally:
            ctx.close()

    def test_neznama_a_chybejici_zeme_bez_vlajky_a_bez_chyby(self):
        ctx = self.b.new_context(viewport={"width": 1280, "height": 800})
        s = ctx.new_page()
        s.set_default_timeout(5000)
        chyby = []
        s.on("pageerror", lambda e: chyby.append(str(e)))
        try:
            s.route("**/api/adresy**", lambda r: r.fulfill(json={"adresy": [
                {"kod": 1, "radek": "Hauptstraße 10", "castObce": "", "obec": "Wien", "psc": "1010", "text": "Hauptstraße 10, 1010 Wien", "zeme": "AT"},
                {"kod": 2, "radek": "Bez země 5", "castObce": "", "obec": "Brno", "psc": "60200", "text": "Bez země 5, 602 00 Brno"},
                {"kod": 3, "radek": "Prototyp 1", "castObce": "", "obec": "Test", "psc": "10000", "text": "Prototyp 1, 100 00 Test", "zeme": "toString"},
                {"kod": 4, "radek": "Vodičkova 704/36", "castObce": "Nové Město", "obec": "Praha 1", "psc": "11000", "text": "Vodičkova 704/36, Nové Město, 110 00 Praha 1", "zeme": "CZ"},
            ]}))
            s.goto(self.url + "/")
            s.click("#adresa")
            s.keyboard.type("test adresa")
            s.wait_for_selector("[role=option]")
            stav = s.evaluate("""() => Array.from(document.querySelectorAll('[role=option]')).map(o => ({
                vlajky: o.querySelectorAll('.naseptavac-vlajka').length,
                svgs: o.querySelectorAll('svg').length,
                kody: o.querySelectorAll('.naseptavac-zeme-kod').length,
                hlavni: o.querySelector('.naseptavac-adresa-hlavni').textContent,
            }))""")
            self.assertEqual(len(stav), 4)
            # Neznámá země (AT), chybějící země i "toString" -> 0 vlajek, 0 chyb
            for i in (0, 1, 2):
                self.assertEqual(stav[i]["vlajky"], 0)
                self.assertEqual(stav[i]["svgs"], 0)
                self.assertEqual(stav[i]["kody"], 0)
            # Známá CZ -> 1 vlajka + kód CZ
            self.assertEqual(stav[3]["vlajky"], 1)
            self.assertEqual(stav[3]["svgs"], 1)
            self.assertEqual(stav[3]["kody"], 1)
            self.assertEqual(chyby, [])
        finally:
            ctx.close()

    def test_vypnuti_vlajek_atributem_na_poli_formu_i_skriptu(self):
        ctx = self.b.new_context(viewport={"width": 1280, "height": 800})
        s = ctx.new_page()
        s.set_default_timeout(5000)
        chyby = []
        s.on("pageerror", lambda e: chyby.append(str(e)))
        try:
            # 1) Na poli i formuláři + přebití na dítěti
            s.goto(self.url + "/")
            s.evaluate("document.querySelector('#adresa').setAttribute('data-naseptavac-vlajky', 'off')")
            s.click("#adresa")
            s.keyboard.type("Vaclavske nam")
            s.wait_for_selector("[role=option]")
            self.assertEqual(s.locator("[role=listbox] .naseptavac-vlajka").count(), 0)
            self.assertEqual(s.locator("[role=listbox] svg").count(), 0)

            s.evaluate("""() => {
                document.querySelector('#formular').setAttribute('data-naseptavac-vlajky', 'off');
                document.querySelector('#adresa').setAttribute('data-naseptavac-vlajky', 'on');
            }""")
            s.fill("#adresa", "")
            s.click("#adresa")
            s.keyboard.type("Vodickova 36")
            s.wait_for_selector("[role=option] .naseptavac-vlajka svg")
            self.assertGreater(s.locator("[role=listbox] .naseptavac-vlajka svg").count(), 0)

            # 2) Globálně na tagu <script data-naseptavac-vlajky="off">
            js_kod = (KOREN / "static" / "naseptavac.js").read_text(encoding="utf-8")
            s.route("https://test.local/bez-vlajek", lambda r: r.fulfill(
                content_type="text/html",
                body='<form><input id="a" name="adresa"></form><script src="https://test.local/naseptavac.js" data-naseptavac-vlajky="off"></script>',
            ))
            s.route("https://test.local/naseptavac.js", lambda r: r.fulfill(content_type="application/javascript", body=js_kod))
            s.route("https://test.local/api/adresy**", lambda r: r.fulfill(json={"adresy": [
                {"kod": 1, "radek": "Vodičkova 704/36", "castObce": "Nové Město", "obec": "Praha 1", "psc": "11000",
                 "text": "Vodičkova 704/36, Nové Město, 110 00 Praha 1", "zeme": "CZ"}
            ]}))
            s.goto("https://test.local/bez-vlajek")
            s.click("#a")
            s.keyboard.type("Vodickova")
            s.wait_for_selector("[role=option]")
            self.assertEqual(s.locator("[role=listbox] .naseptavac-vlajka").count(), 0)
            self.assertEqual(chyby, [])
        finally:
            ctx.close()

    def test_tmavy_rezim_sirka_390_a_dlouhe_nazvy_obci(self):
        # 1) Tmavý režim na 390 px s velmi dlouhými názvy ulic a obcí
        ctx = self.b.new_context(viewport={"width": 390, "height": 844}, color_scheme="dark")
        s = ctx.new_page()
        s.set_default_timeout(5000)
        chyby = []
        s.on("pageerror", lambda e: chyby.append(str(e)))
        try:
            s.route("**/api/adresy**", lambda r: r.fulfill(json={"adresy": [
                {
                    "kod": 101,
                    "radek": "Náměstí Československých legionářů 1482/24a",
                    "castObce": "Brandýs nad Labem",
                    "obec": "Brandýs nad Labem-Stará Boleslav",
                    "psc": "25001",
                    "text": "Náměstí Československých legionářů 1482/24a, Brandýs nad Labem, 250 01 Brandýs nad Labem-Stará Boleslav",
                    "zeme": "CZ",
                },
                {
                    "kod": 102,
                    "radek": "Nábrežie armádneho generála Ludvíka Svobodu 42/10",
                    "castObce": "",
                    "obec": "Bratislava-mestská časť Staré Mesto",
                    "psc": "81102",
                    "text": "Nábrežie armádneho generála Ludvíka Svobodu 42/10, 811 02 Bratislava-mestská časť Staré Mesto",
                    "zeme": "SK",
                },
                {
                    "kod": 103,
                    "radek": "Křižovatka u starého mlýna 88",
                    "castObce": "",
                    "obec": "Nová Ves u Nového Města na Moravě",
                    "psc": "59231",
                    "text": "Křižovatka u starého mlýna 88, 592 31 Nová Ves u Nového Města na Moravě",
                    "zeme": "CZ",
                },
            ]}))
            s.goto(self.url + "/")
            s.click("#adresa")
            s.keyboard.type("namesti ceskoslov")
            s.wait_for_selector("[role=option] .naseptavac-vlajka svg")
            mereni = s.evaluate("""() => {
                const lb = document.querySelector('[role=listbox]');
                const r = lb.getBoundingClientRect();
                const cs = getComputedStyle(lb);
                return {
                    jeTmavy: lb.classList.contains('naseptavac-tmavy'),
                    bg: cs.backgroundColor,
                    color: cs.color,
                    left: r.left,
                    right: r.right,
                    overflowX: lb.scrollWidth - lb.clientWidth,
                    docOverflowX: document.documentElement.scrollWidth - window.innerWidth,
                    vlajky: lb.querySelectorAll('.naseptavac-vlajka svg').length,
                };
            }""")
            self.assertTrue(mereni["jeTmavy"], mereni)
            self.assertGreaterEqual(mereni["left"], 0)
            self.assertLessEqual(mereni["right"], 390.5)
            self.assertLessEqual(mereni["overflowX"], 1)
            self.assertLessEqual(mereni["docOverflowX"], 1)
            self.assertEqual(mereni["vlajky"], 3)
            self.assertEqual(chyby, [])
        finally:
            ctx.close()

        # 2) Světlá stránka (bez tmavého režimu) zůstane světlá i při tmavém OS
        ctx_sv = self.b.new_context(viewport={"width": 390, "height": 844}, color_scheme="dark")
        s_sv = ctx_sv.new_page()
        s_sv.set_default_timeout(5000)
        try:
            js_kod = (KOREN / "static" / "naseptavac.js").read_text(encoding="utf-8")
            s_sv.route("https://svetly.local/", lambda r: r.fulfill(
                content_type="text/html",
                body=(
                    '<!doctype html><html><body style="background:#fff;color:#111;padding:16px">'
                    '<form><input id="a" name="adresa" style="background:#fff;color:#111;width:100%;height:40px"></form>'
                    '<script src="https://svetly.local/naseptavac.js"></script></body></html>'
                ),
            ))
            s_sv.route("https://svetly.local/naseptavac.js", lambda r: r.fulfill(content_type="application/javascript", body=js_kod))
            s_sv.route("https://svetly.local/api/adresy**", lambda r: r.fulfill(json={"adresy": [
                {"kod": 1, "radek": "Vodičkova 704/36", "castObce": "Nové Město", "obec": "Praha 1", "psc": "11000",
                 "text": "Vodičkova 704/36, Nové Město, 110 00 Praha 1", "zeme": "CZ"}
            ]}))
            s_sv.goto("https://svetly.local/")
            s_sv.click("#a")
            s_sv.keyboard.type("Vodickova")
            s_sv.wait_for_selector("[role=option] .naseptavac-vlajka svg")
            self.assertFalse(s_sv.evaluate("document.querySelector('[role=listbox]').classList.contains('naseptavac-tmavy')"))
        finally:
            ctx_sv.close()


if __name__ == "__main__":
    unittest.main()
