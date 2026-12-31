"""Slovensko nesmí měnit české výsledky, tahat do repozitáře jména lidí ani stahovat odjinud než z úředních serverů."""
from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
import urllib.request
from email.message import Message
from pathlib import Path
from unittest import mock

import data
import test_slovensko

import firmy
import hledani
import jmena
import nace
import ovm_sk_import
import sk_adresy_import
import stazeni
import texty
import zeme

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

KOREN = Path(__file__).resolve().parent.parent
URL = "https://data.slovensko.sk/download?id="
HLAVICKA = ";".join(test_slovensko.SK_HLAVICKA).encode() + b"\r\n"


class TestCeskaCastBezeZmeny(unittest.TestCase):
    def test_zkratky_se_lisi_podle_zeme(self):
        self.assertEqual(texty.slova_se_zkratkami("nám. Míru"), ["nam", "miru", "namesti"])
        self.assertEqual(texty.slova_se_zkratkami("čsl. náměstí"), ["csl", "namesti"])
        self.assertEqual(texty.slova_se_zkratkami("nám. slobody", "SK"), ["nam", "slobody", "namesti", "namestie"])

    def test_zeme_cesky_nejdriv_ceske_nazvy(self):
        self.assertEqual(zeme.hledej_zemi("ta")[0]["nazev"], "Tanzanie")
        self.assertEqual(zeme.hledej_zemi("Taliansko"), [])
        self.assertNotIn("kod", zeme.kontrola_zeme("Taliansko"))
        self.assertEqual(zeme.hledej_zemi("Taliansko", i_slovensky=True)[0]["nazev"], "Itálie")
        self.assertEqual(zeme.hledej_zemi("ta", jazyk="sk")[0]["nazev"], "Taliansko")
        self.assertNotIn("nazev_sk", zeme.hledej_zemi("Německo")[0])

    def test_nova_slovenska_jmena_jen_ve_slovenskem_rezimu(self):
        with (KOREN / "jmena.tsv").open(encoding="utf-8") as f:
            # Ženské tvary (Vargová) si česká část odvozuje z mužských sama, ty se sem nepočítají.
            jen_sk = [r.split("\t") for r in f if r.rstrip("\n").endswith("\tjen-sk") and not r.split("\t")[0].endswith("á")]
        self.assertGreater(len(jen_sk), 50)
        for jmeno, typ, *_ in jen_sk:
            self.assertNotIn(jmeno, [x["text"] for x in jmena.hledej_jmena(jmeno, typ)])
            self.assertIn(jmeno, [x["text"] for x in jmena.hledej_jmena(jmeno, typ, zeme="SK")])

    def test_zeme_u_adresy_i_kdyz_jedna_databaze_chybi(self):
        with tempfile.TemporaryDirectory() as slozka, hledani.Hledac(data.postav(slozka)) as h:
            mapa = {"CZ": h, "SK": None}
            self.assertEqual(hledani.hledej_vice(mapa, "Vaclavske nam", ("CZ", "SK"))[0]["zeme"], "CZ")
            self.assertNotIn("zeme", hledani.hledej_vice(mapa, "Vaclavske nam", ("CZ",))[0])


class TestSchrankyBezLidi(unittest.TestCase):
    def test_pozna_cloveka_a_necha_instituci(self):
        krestni = {"jana", "martin"}
        for nazev in ("JUDr. Jana Vzorová, notár", "Mgr. Jana Vzorová (OVM)", "Správca - Vzorová Jana, JUDr.",
                      "Jan Vzor, súdny exekútor", "Notársky úrad Vzorová", "Jana Vzorová"):
            self.assertTrue(ovm_sk_import.je_osoba(nazev, krestni), nazev)
        for nazev in ("Mesto Martin", "Základná škola Dr. Ivana Dérera, Jelenia 16, Bratislava", "Okresný súd Žilina",
                      "Základná škola, Ing. O. Kožucha 11, Spišská Nová Ves", "Ministerstvo vnútra Slovenskej republiky"):
            self.assertFalse(ovm_sk_import.je_osoba(nazev, krestni), nazev)

    def test_testovaci_a_technicke_schranky_se_vyradi(self):
        for nazev in ("ITOOL TEST 17", "Test IVS 21052601", "OJ_TEST_mar", "OJ_testMF_2913", "OVM_testDVA", "TestOVM311218",
                      "OJ_nováTest", "Úrad vlády Slovenskej republiky TEST", "CÚET - Obec VzorovoNEDORUČOVAŤ)",
                      "Technická schránka (nezasielať podania !) - Vzorový úrad", "PTEST úrad", "Obec Vzorovo (NEDORUČOVAŤ)"):
            self.assertTrue(ovm_sk_import.je_vyloucena(nazev), nazev)
        for nazev in ("RETEST, centrum pre deti a rodiny s resocializačným programom", "Atestačné centrum Vzorovo",
                      "Mesto Martin", "Okresný súd Žilina", "Protestantská základná škola Vzorovo"):
            self.assertFalse(ovm_sk_import.je_vyloucena(nazev), nazev)
        seznam = json.loads((KOREN / "ovm_sk.json").read_text(encoding="utf-8"))
        self.assertEqual([x[2] for x in seznam if ovm_sk_import.je_vyloucena(x[2])], [])

    def test_dodana_data_jsou_bez_lidi(self):
        krestni = ovm_sk_import._krestni_jmena()
        seznam = json.loads((KOREN / "ovm_sk.json").read_text(encoding="utf-8"))
        self.assertGreater(len(seznam), 10_000)
        self.assertEqual([x[2] for x in seznam if ovm_sk_import.je_osoba(x[2], krestni)], [])


class TestObeZeme(unittest.TestCase):
    def test_jmena_a_obory_z_obou_zemi(self):
        self.assertIn("Ľubomír", [x["text"] for x in jmena.hledej_jmena("lubo", "krestni", zeme=("CZ", "SK"))])
        navrhy = jmena.kontrola_jmena("lubomir kovac", zeme=("CZ", "SK"))["navrhy"]
        self.assertIn("Ľubomír Kováč", navrhy)
        self.assertEqual(navrhy[0], jmena.kontrola_jmena("lubomir kovac")["navrh"])
        self.assertEqual({x["zeme"] for x in nace.hledej_nace("62.10", zeme=("CZ", "SK"))}, {"CZ", "SK"})

    def test_rejstrik_nesmi_presmerovat(self):
        with mock.patch.object(firmy._BezPresmerovani, "redirect_request", wraps=firmy._BezPresmerovani().redirect_request) as p:
            self.assertIsNone(p(None, None, 302, "Found", Message(), "http://127.0.0.1/"))


class Odpoved(io.BytesIO):
    def __init__(self, telo: bytes, delka: int | None = None):
        super().__init__(telo)
        self.headers = {"Content-Length": str(len(telo) if delka is None else delka)}


class TestBezpecneStazeni(unittest.TestCase):
    def test_jen_uredni_server_pres_https(self):
        for url in ("http://data.slovensko.sk/x", "https://example.com/x", "file:///etc/passwd", "https://data.slovensko.sk.example.com/x",
                    "https://data.slovensko.sk@example.com/x", "https://data.slovensko.sk:8443/x"):
            with self.subTest(url), self.assertRaises(SystemExit):
                stazeni.otevri(urllib.request.Request(url), sk_adresy_import.POVOLENE_SERVERY, 1)
        self.assertEqual(stazeni.over_url(URL + "1", sk_adresy_import.POVOLENE_SERVERY), URL + "1")

    def test_presmerovani_jinam_se_odmitne(self):
        p = stazeni.HlidanePresmerovani(sk_adresy_import.POVOLENE_SERVERY)
        with self.assertRaises(SystemExit):
            p.redirect_request(urllib.request.Request(URL + "1"), None, 302, "Found", Message(), "https://example.com/data.csv")

    def stahni(self, *odpovedi: Odpoved) -> bytes:
        with tempfile.TemporaryDirectory() as slozka:
            cil = os.path.join(slozka, "x.csv")
            odkazy = [URL + str(i) for i in range(len(odpovedi))]
            with mock.patch.object(sk_adresy_import, "najdi_zdroj", return_value=(odkazy, "")), \
                    mock.patch.object(stazeni, "otevri", side_effect=odpovedi), mock.patch("builtins.print"):
                try:
                    sk_adresy_import.stahni(cil)
                except SystemExit:
                    self.assertEqual(os.listdir(slozka), [])
                    raise
            return Path(cil).read_bytes()

    def test_kraje_se_neslepi_a_hlavicka_je_jednou(self):
        self.assertEqual(self.stahni(Odpoved(HLAVICKA + b"1;a"), Odpoved(b"\xef\xbb\xbf" + HLAVICKA + b"2;b\r\n")), HLAVICKA + b"1;a\n2;b\r\n")

    def test_useknuty_jiny_a_prilis_velky_soubor(self):
        with self.assertRaises(SystemExit):
            self.stahni(Odpoved(HLAVICKA + b"1;a\n", delka=10_000))
        with self.assertRaises(SystemExit):
            self.stahni(Odpoved(HLAVICKA + b"1;a\n"), Odpoved(b"<html>\n"))
        with mock.patch.object(sk_adresy_import, "MAX_CSV", 3), self.assertRaises(SystemExit):
            self.stahni(Odpoved(HLAVICKA + b"1;a\n"))

    def test_chybejici_kraj_v_souboru(self):
        with tempfile.TemporaryDirectory() as slozka:
            csv_cesta = os.path.join(slozka, "a.csv")
            Path(csv_cesta).write_bytes(HLAVICKA + b"1;Kosicky;Kosice I;Kosice;;Hlavna;1;1;04001;;\r\n")
            with self.assertRaises(SystemExit):
                sk_adresy_import.postav(os.path.join(slozka, "b.sqlite"), csv_cesta, min_adres=1)
            self.assertEqual(os.listdir(slozka), ["a.csv"])

    def test_preruseny_zapis_necha_puvodni_soubor(self):
        with tempfile.TemporaryDirectory() as slozka:
            cil = Path(slozka) / "x.json"
            cil.write_text("puvodni", encoding="utf-8")
            with mock.patch("os.replace", side_effect=OSError), self.assertRaises(OSError):
                stazeni.zapis(cil, "nove")
            self.assertEqual(cil.read_text(encoding="utf-8"), "puvodni")
            self.assertEqual(os.listdir(slozka), ["x.json"])

    def test_chybejici_kraj_v_katalogu(self):
        katalog = {"items": [{"distributions": [{"title": "Adresy", "downloadUrl": URL + str(i)} for i in range(7)]}]}
        with mock.patch.object(stazeni, "otevri", return_value=Odpoved(json.dumps(katalog).encode())), self.assertRaises(SystemExit):
            sk_adresy_import.najdi_zdroj()


@unittest.skipUnless(sync_playwright, "chybí playwright")
class TestWidget(unittest.TestCase):
    def test_slovensky_jazyk_u_ceskych_poli_a_slovenske_nazvy_poli(self):
        with sync_playwright() as p:
            b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM") or None)
            try:
                s = b.new_page()
                s.set_default_timeout(5000)
                dotazy: list[str] = []
                s.route("**/api/**", lambda r: (dotazy.append(r.request.url), r.fulfill(json={}))[-1])
                s.route("https://web.test/", lambda r: r.fulfill(content_type="text/html", body=(
                    '<form data-naseptavac-jazyk="sk"><input name="ucet" data-naseptavac="ucet"><input name="meno"></form>'
                    '<script src="https://web.test/naseptavac.js"></script>')))
                s.route("https://web.test/naseptavac.js", lambda r: r.fulfill(
                    content_type="application/javascript", body=(KOREN / "static" / "naseptavac.js").read_text(encoding="utf-8")))
                s.goto("https://web.test/")
                s.fill("[name=ucet]", "19-2000145399/0800")
                s.press("[name=ucet]", "Tab")
                s.fill("[name=meno]", "jana vzorova")
                s.press("[name=meno]", "Tab")
                s.wait_for_function("() => document.querySelector('[name=meno]').value === 'Jana Vzorova'")
                s.wait_for_timeout(200)
                self.assertTrue(any("ucet=" in d and "krajina=CZ" in d and "jazyk=sk" in d for d in dotazy), dotazy)
                self.assertTrue(any("jmeno=" in d for d in dotazy), dotazy)
            finally:
                b.close()


if __name__ == "__main__":
    unittest.main()
