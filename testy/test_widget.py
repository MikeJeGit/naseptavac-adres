"""Widget ve skutečném prohlížeči. Přeskočí se, když chybí Playwright (pip install playwright && playwright install chromium)."""
import os
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

from data import postav

import emaily
import server
from test_kontroly import SUBJEKT

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


@unittest.skipUnless(sync_playwright, "chybí playwright")
class Widget(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.slozka = tempfile.TemporaryDirectory()
        server.DB_CESTA, server._hledac = postav(cls.slozka.name), None
        server.LIMIT = server.Limit(10_000)
        mock.patch.object(emaily, "prijima_postu", return_value=None).start()
        server.ARES = server.firmy.Ares()
        cls.ares = mock.patch.object(server.ARES, "_posli", side_effect=lambda c, t: {"ekonomickeSubjekty": [SUBJEKT]} if t else SUBJEKT).start()
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), server.Obsluha)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.p = sync_playwright().start()
        cls.b = cls.p.chromium.launch(executable_path=os.environ.get("CHROMIUM") or None)

    @classmethod
    def tearDownClass(cls):
        cls.b.close()
        cls.p.stop()
        cls.srv.shutdown()
        cls.srv.server_close()
        mock.patch.stopall()
        cls.slozka.cleanup()

    def setUp(self):
        self.s = self.b.new_page()
        self.s.set_default_timeout(4000)
        self.chyby = []
        self.s.on("pageerror", lambda e: self.chyby.append(str(e)))
        self.s.goto(f"http://127.0.0.1:{self.srv.server_port}/")

    def tearDown(self):
        self.assertEqual(self.chyby, [])
        self.s.close()

    def napis(self, sel, text, odejdi=True):
        self.s.click(sel)
        self.s.keyboard.type(text)
        if odejdi:
            self.s.keyboard.press("Tab")

    def hodnota(self, sel, ceka):
        self.s.wait_for_function("([s, v]) => document.querySelector(s).value === v", arg=[sel, ceka])

    def test_adresa_klavesnici(self):
        self.s.evaluate("document.addEventListener('naseptavac:adresa', e => window.udalost = e.detail)")
        self.napis("#adresa", "Vodickvoa 36", odejdi=False)
        self.s.wait_for_selector("[role=option]")
        self.assertEqual(self.s.get_attribute("#adresa", "aria-expanded"), "true")
        self.s.keyboard.press("ArrowDown")
        self.assertEqual(self.s.get_attribute("#adresa", "aria-activedescendant"), "naseptavac-0")
        self.s.keyboard.press("Enter")
        self.hodnota("#adresa", "Vodičkova 704/36, Nové Město, 110 00 Praha 1")
        self.assertEqual(self.s.evaluate("udalost.psc"), "11000")
        self.assertEqual(self.s.input_value("#psc"), "110 00")
        self.assertEqual(self.s.locator("[role=listbox]").count(), 0)

    def test_adresa_mysi_a_escape(self):
        self.napis("#adresa", "vaclavske nam", odejdi=False)
        self.s.click("[role=option] >> nth=0")
        self.hodnota("#adresa", "Václavské náměstí 846/1, Nové Město, 110 00 Praha 1")
        self.s.fill("#adresa", "")
        self.napis("#adresa", "vodickova", odejdi=False)
        self.s.wait_for_selector("[role=option]")
        self.s.keyboard.press("Escape")
        self.assertEqual(self.s.locator("[role=listbox]").count(), 0)

    def test_email(self):
        self.napis("#email", "jan@gamil.cz")
        self.s.click("text=jan@gmail.com")
        self.hodnota("#email", "jan@gmail.com")
        self.s.wait_for_function("!document.querySelector('.naseptavac-hlaska')")
        self.s.fill("#email", "")
        self.napis("#email", "jan@mailinator.com")
        self.s.wait_for_selector("text=jednorázová schránka")

    def test_jmeno(self):
        self.napis("#jmeno", "ing. tomas dvorak")
        self.hodnota("#jmeno", "Ing. Tomas Dvorak")  # sám háčky nepřepíše, jen nabídne
        self.s.click("text=Ing. Tomáš Dvořák")
        self.hodnota("#jmeno", "Ing. Tomáš Dvořák")

    def test_telefon(self):
        self.napis("input[autocomplete=tel-national]", "777123456")
        self.hodnota("#tel", "+420 777 123 456")
        self.s.fill("input[autocomplete=tel-national]", "")
        self.napis("input[autocomplete=tel-national]", "00421 905123456")
        self.hodnota("#tel", "+421 905 123 456")

    def test_cizi_cislo_zustane(self):
        self.s.evaluate("""() => { const f = document.createElement('form');
            f.innerHTML = '<input id="cizi" type="tel" value="+44 7911 123456"><input id="dalsi">'; document.body.append(f); }""")
        self.s.click("#cizi")
        self.s.keyboard.press("Tab")
        self.s.wait_for_timeout(200)
        self.assertEqual(self.s.input_value("#cizi"), "+44 7911 123456")

    def test_firma(self):
        self.napis("#ico", "00006947")
        self.hodnota("#firma", "Ministerstvo financí")
        self.assertEqual([self.s.input_value(x) for x in ("#dic", "#ulice", "#mesto", "#psc")],
                         ["CZ00006947", "Letenská 525/15", "Praha 1", "118 00"])
        self.s.fill("#firma", "")
        self.napis("#firma", "ministerstvo", odejdi=False)
        self.s.click("[role=option] >> nth=0")
        self.hodnota("#firma", "Ministerstvo financí")

    def test_ucet_a_vypnuti(self):
        self.napis("#ucet", "19-2000145399/0800")
        self.s.wait_for_selector("text=Česká spořitelna, a.s.")
        self.s.evaluate("document.querySelector('#jmeno').dataset.naseptavac = 'off'")
        self.napis("#jmeno", "jan novák")
        self.s.wait_for_timeout(200)
        self.assertEqual(self.s.input_value("#jmeno"), "jan novák")


if __name__ == "__main__":
    unittest.main()
