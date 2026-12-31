"""Testy pro rozšířenou kontrolu e-mailů, koncovek (IANA), poštovních serverů, existence domény a našeptávání."""
from __future__ import annotations

import json
import os
import pathlib
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock

import data  # noqa: F401  přidá kořen repa do cesty
import mereni_emaily

import emaily
import server

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

KOREN = pathlib.Path(__file__).resolve().parent.parent


class DatoveSoubory(unittest.TestCase):
    def test_postovni_servery_rozsah_a_konzistence(self):
        soubor = json.loads((KOREN / "postovni_servery.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(soubor["poskytovatele"]), 50)
        self.assertTrue(soubor.get("overeno_dns"))
        self.assertTrue(soubor.get("poznamka_poradi"))
        # Všechny klíčové světové i regionální domény jsou v aktivním seznamu
        for domena in [
            "gmail.com", "seznam.cz", "email.cz", "centrum.cz", "outlook.com", "hotmail.com",
            "yahoo.com", "yahoo.co.uk", "hotmail.fr", "live.nl", "icloud.com", "qq.com", "163.com",
            "126.com", "naver.com", "daum.net", "gmx.de", "gmx.net", "web.de", "t-online.de",
            "orange.fr", "libero.it", "mail.ru", "yandex.ru", "uol.com.br", "rediffmail.com",
            "proton.me", "aol.com", "zoho.com", "comcast.net", "azet.sk", "zoznam.sk", "pobox.sk",
            "mail.com", "email.com", "ymail.com", "live.com", "me.com",
        ]:
            with self.subTest(domena):
                self.assertIn(domena, emaily.VSECHNY_ZNAME)
        # Žádná aktivní doména nesmí být na seznamu jednorázových
        self.assertEqual([d for d in emaily.VSECHNY_PORADI if emaily.je_jednorazova(d)], [])

    def test_iana_tld_a_zadna_kolize_s_opravami(self):
        tld = emaily._tld()
        self.assertGreater(len(tld), 1000)
        for t in ("cz", "sk", "com", "net", "org", "eu", "kz", "co", "cm", "om", "cy", "cx", "cv", "ne"):
            self.assertIn(t, tld)
        # Žádná existující IANA koncovka nesmí být v automatických opravách
        self.assertEqual(set(emaily.OPRAVY_TLD) & tld, set())
        self.assertNotIn("kz", emaily.OPRAVY_TLD)


class KontrolniSada300(unittest.TestCase):
    def test_presnost_a_nula_falesnych_oprav(self):
        self.assertGreaterEqual(len(mereni_emaily.PREKLEPY), 150)
        self.assertGreaterEqual(len(mereni_emaily.SKUTECNE_DOMENY), 150)
        v = mereni_emaily.zmer(emaily)
        self.assertEqual(v["falesne_opravy"], [], f"Falešné opravy: {v['falesne_opravy']}")
        self.assertEqual(v["preklepy_ok"], v["preklepy_celkem"], f"Neopravené: {v['preklepy_chyby']}")


class KoncovkyAZapis(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(emaily, "stav_domeny_mail", return_value="neovereno")
        self.dns = p.start()
        self.addCleanup(p.stop)

    def test_3a_jednoznacne_opravy_neexistujicich_koncovek(self):
        pripady = [
            ("jan@gmail.con", "jan@gmail.com", ".con", ".com"),
            ("jan@firma.con", "jan@firma.com", ".con", ".com"),
            ("jan@firma.cmo", "jan@firma.com", ".cmo", ".com"),
            ("jan@firma.ocm", "jan@firma.com", ".ocm", ".com"),
            ("jan@firma.vom", "jan@firma.com", ".vom", ".com"),
            ("jan@firma.xom", "jan@firma.com", ".xom", ".com"),
            ("jan@firma.comm", "jan@firma.com", ".comm", ".com"),
            ("jan@firma.c0m", "jan@firma.com", ".c0m", ".com"),
            ("jan@firma.czz", "jan@firma.cz", ".czz", ".cz"),
            ("jan@firma.cz.", "jan@firma.cz", ".cz.", ".cz"),
            ("jan@firma.cz,", "jan@firma.cz", ".cz,", ".cz"),
            ("jan@firma.ner", "jan@firma.net", ".ner", ".net"),
            ("jan@firma.nte", "jan@firma.net", ".nte", ".net"),
            ("jan@firma.rog", "jan@firma.org", ".rog", ".org"),
        ]
        for vstup, ceka, z_t, na_t in pripady:
            with self.subTest(vstup):
                # Základní kontrola_emailu() zachovává zpětně kompatibilní tvar bez polí oprava*
                r_zaklad = emaily.kontrola_emailu(vstup)
                self.assertEqual(r_zaklad, {"ok": True, "navrh": ceka})
                # Vrstva API (kontrola_emailu_api / oprava_koncovky) doplní automatickou opravu
                r = emaily.kontrola_emailu_api(vstup)
                self.assertTrue(r["ok"])
                self.assertEqual(r["oprava"], ceka)
                self.assertEqual(r["oprava_z"], z_t)
                self.assertEqual(r["oprava_na"], na_t)
                self.assertEqual(emaily.oprava_koncovky(vstup), {"oprava": ceka, "oprava_z": z_t, "oprava_na": na_t})

    def test_kz_se_nikdy_neopravuje(self):
        for e in ("jan@firma.kz", "jan@post.kz", "jan@seznam.kz", "jan@yandex.kz"):
            with self.subTest(e):
                r = emaily.kontrola_emailu(e)
                self.assertTrue(r["ok"])
                self.assertNotIn("oprava", r)
                self.assertNotIn("navrh", r)

    def test_3b_existujici_podobne_koncovky(self):
        # U známé schránky nabídne návrh ke kliknutí, ale NIKDY nepřepíše sama (bez pole oprava)
        for vstup, ceka in [
            ("jan@gmail.co", "jan@gmail.com"),
            ("jan@gmail.cm", "jan@gmail.com"),
            ("jan@gmail.om", "jan@gmail.com"),
            ("jan@seznam.cx", "jan@seznam.cz"),
            ("jan@seznam.cy", "jan@seznam.cz"),
            ("jan@seznam.cv", "jan@seznam.cz"),
            ("jan@post.cy", "jan@post.cz"),
            ("jan@comcast.ne", "jan@comcast.net"),
        ]:
            with self.subTest(vstup):
                r = emaily.kontrola_emailu(vstup)
                self.assertEqual(r, {"ok": True, "navrh": ceka})
                self.assertNotIn("oprava", r)
        # U běžné domény se vůbec nenabízí ani nepřepisuje
        for tld in ("co", "cm", "om", "cy", "cx", "cv", "ne"):
            with self.subTest(tld):
                self.assertEqual(emaily.kontrola_emailu(f"jan@firma.{tld}"), {"ok": True})

    def test_3c_neexistujici_koncovka_bez_opravy(self):
        r = emaily.kontrola_emailu("jan@firma.xyzz")
        self.assertEqual(r, {"ok": False, "chyba": "Koncovka .xyzz neexistuje."})

    def test_3d_zapisove_chyby_a_idn(self):
        self.assertEqual(emaily.kontrola_emailu("jan@seznam,cz")["navrh"], "jan@seznam.cz")
        self.assertFalse(emaily.kontrola_emailu("jan@seznam,cz")["ok"])
        self.assertEqual(emaily.kontrola_emailu("jan@seznam..cz")["navrh"], "jan@seznam.cz")
        self.assertEqual(emaily.kontrola_emailu("jan@gmailcom")["navrh"], "jan@gmail.com")
        self.assertEqual(emaily.kontrola_emailu("jan@seznamcz")["navrh"], "jan@seznam.cz")
        self.assertEqual(emaily.kontrola_emailu("jan@@seznam.cz")["navrh"], "jan@seznam.cz")
        self.assertEqual(emaily.kontrola_emailu("jan @seznam.cz")["navrh"], "jan@seznam.cz")
        self.assertEqual(emaily.kontrola_emailu("jan@volný.cz"), {"ok": True, "navrh": "jan@volny.cz"})
        self.assertEqual(emaily.kontrola_emailu("jan@www.seznam.cz"), {"ok": True, "navrh": "jan@seznam.cz"})
        self.assertEqual(emaily.kontrola_emailu("mailto:jan@seznam.cz"), {"ok": True, "navrh": "jan@seznam.cz"})
        self.assertEqual(emaily.kontrola_emailu_api("mailto:jan@seznam.cz")["oprava"], "jan@seznam.cz")
        # IDN domény nesmí spadnout a projdou jako platné
        for e in ("jan@háčky.cz", "jan@münchen.de", "jan@žluťoučký-kůň.cz"):
            with self.subTest(e):
                self.assertEqual(emaily.kontrola_emailu(e), {"ok": True})

    def test_zrusena_sluzba_dostane_varovani(self):
        for dom in ("upcmail.cz", "vodafonemail.cz", "chello.cz"):
            with self.subTest(dom):
                r = emaily.kontrola_emailu("jan@" + dom)
                self.assertTrue(r["ok"])
                self.assertTrue(r["zrusena"])
                self.assertIn("zrušena", r["varovani"])


class DnsADomena(unittest.TestCase):
    def setUp(self):
        emaily._DNS_PAMET.vymaz()

    def tearDown(self):
        emaily._DNS_PAMET.vymaz()

    def test_verejna_domena_filtruje_vnitrni_a_ip(self):
        for spatna in [
            "localhost", "sub.localhost", "tiskarna.local", "intranet.internal", "router.lan",
            "nas.home.arpa", "127.0.0.1", "192.168.1.1", "::1", "[::1]", "server", "firma.xyzz", "",
        ]:
            with self.subTest(spatna):
                self.assertFalse(emaily.je_verejna_domena(spatna))
        for dobra in ["firma.cz", "www.firma.cz", "háčky.cz", "example.cz"]:
            with self.subTest(dobra):
                self.assertTrue(emaily.je_verejna_domena(dobra))

    def test_rozliseni_nxdomain_bez_posty_a_vypadek(self):
        with mock.patch.object(emaily, "_dns_over_mail", return_value=("neexistuje", 120)):
            r = emaily.kontrola_emailu("jan@neexistuje-nikde-123.cz")
            self.assertFalse(r["ok"])
            self.assertEqual(r["stav_domeny"], "neexistuje")
            self.assertIn("není v provozu", r["chyba"])

        emaily._DNS_PAMET.vymaz()
        with mock.patch.object(emaily, "_dns_over_mail", return_value=("bez_posty", 300)):
            r = emaily.kontrola_emailu("jan@jen-web-bez-posty.cz")
            self.assertFalse(r["ok"])
            self.assertEqual(r["stav_domeny"], "bez_posty")
            self.assertIn("existuje, ale nepřijímá", r["chyba"])

        emaily._DNS_PAMET.vymaz()
        with mock.patch.object(emaily, "_dns_over_mail", return_value=("neovereno", None)):
            r = emaily.kontrola_emailu("jan@timeout-domena.cz")
            self.assertEqual(r, {"ok": True})

    def test_pamet_ttl_kladne_a_zaporne(self):
        with mock.patch.object(emaily, "_dns_over_mail", return_value=("prijima", 999999)) as dns_fn:
            self.assertEqual(emaily.stav_domeny_mail("platna-firma.cz"), "prijima")
            self.assertEqual(emaily.stav_domeny_mail("platna-firma.cz"), "prijima")
            self.assertEqual(dns_fn.call_count, 1)
            # Kladná platnost je zastropovaná nejvýš na 1 den (86400 s)
            _, vyprsi = emaily._DNS_PAMET._data[("mail", "platna-firma.cz")]
            self.assertLessEqual(vyprsi - time.monotonic(), 86401)

        with mock.patch.object(emaily, "_dns_over_mail", return_value=("neexistuje", 999999)) as dns_fn:
            self.assertEqual(emaily.stav_domeny_mail("neni-firma.cz"), "neexistuje")
            self.assertEqual(emaily.stav_domeny_mail("neni-firma.cz"), "neexistuje")
            self.assertEqual(dns_fn.call_count, 1)
            # Záporná platnost je krátká (nejvýš 300 s)
            _, vyprsi = emaily._DNS_PAMET._data[("mail", "neni-firma.cz")]
            self.assertLessEqual(vyprsi - time.monotonic(), 301)

    def test_kontrola_domeny_url_i_vnitrni(self):
        with mock.patch.object(emaily, "_dns_over_existenci", return_value=("existuje", 600)) as dns_fn:
            r = emaily.kontrola_domeny("https://www.firma.cz/stranka?k=1#top")
            self.assertTrue(r["ok"])
            self.assertEqual(r["domena"], "www.firma.cz")
            self.assertTrue(r["existuje"])
            dns_fn.assert_called_once_with("www.firma.cz")  # cesta ven nešla

        emaily._DNS_PAMET.vymaz()
        with mock.patch.object(emaily, "_dns_over_existenci", return_value=("neexistuje", 120)):
            r = emaily.kontrola_domeny("https://neexistujici-web-xyz.cz/kontakt")
            self.assertFalse(r["ok"])
            self.assertFalse(r["existuje"])
            self.assertIn("není v provozu", r["chyba"])

        # Vnitřní adresy a IP se do DNS nikdy neposílají
        with mock.patch.object(emaily, "_dns_over_existenci") as dns_fn:
            for vstup in ("http://localhost:3000/test", "http://127.0.0.1/x", "http://tiskarna.local", "https://[::1]/"):
                r = emaily.kontrola_domeny(vstup)
                self.assertFalse(r["ok"])
            dns_fn.assert_not_called()

        # Oprava .con i u webové adresy a odmítnutí neexistující koncovky
        self.assertEqual(emaily.kontrola_domeny("https://firma.con/o-nas")["oprava"], "firma.com")
        self.assertEqual(emaily.kontrola_domeny("firma.xyzz")["chyba"], "Koncovka .xyzz neexistuje.")


class ServerApiEmailyDomeny(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), server.Obsluha)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        server.LIMIT = server.Limit(1000)
        server.DNS_LIMIT = server.Limit(1000)
        emaily._DNS_PAMET.vymaz()

    def get(self, cesta, **q):
        url = self.url + cesta + ("?" + urllib.parse.urlencode(q) if q else "")
        try:
            with urllib.request.urlopen(url, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            with e:
                return e.code, json.loads(e.read())

    def test_api_emaily_ceske_poradi(self):
        kod, d = self.get("/api/emaily")
        self.assertEqual(kod, 200)
        self.assertGreaterEqual(len(d["domeny"]), 300)
        self.assertEqual(d["domeny"][:3], ["gmail.com", "seznam.cz", "email.cz"])

    def test_api_kontrola_domena_a_limit_dns(self):
        with mock.patch.object(emaily, "_dns_over_existenci", return_value=("existuje", 600)):
            kod, d = self.get("/api/kontrola", domena="https://www.firma.cz/cesta")
            self.assertEqual(kod, 200)
            self.assertTrue(d["domena"]["ok"])
            self.assertTrue(d["domena"]["existuje"])

        # Limit DNS dotazů na IP (nekešované dotazy narazí na 429)
        server.DNS_LIMIT = server.Limit(2)
        with mock.patch.object(emaily, "_dns_over_existenci", return_value=("existuje", 600)):
            kody = [self.get("/api/kontrola", domena=f"domena-{i}.cz")[0] for i in range(3)]
            self.assertEqual(kody, [200, 200, 429])
            # Už kešovaná domena-0.cz ale DNS limit nečerpá
            self.assertEqual(self.get("/api/kontrola", domena="domena-0.cz")[0], 200)


@unittest.skipUnless(sync_playwright, "chybí playwright")
class WidgetEmailyADomeny(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.slozka = tempfile.TemporaryDirectory()
        server.DB_CESTA, server._hledac = data.postav(cls.slozka.name), None
        server.LIMIT = server.Limit(10_000)
        server.DNS_LIMIT = server.Limit(10_000)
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
        cls.slozka.cleanup()

    def setUp(self):
        emaily._DNS_PAMET.vymaz()
        self.chyby = []

    def _stranka(self, sirka=1280, vyska=800):
        s = self.b.new_page(viewport={"width": sirka, "height": vyska})
        s.set_default_timeout(4000)
        s.on("pageerror", lambda e: self.chyby.append(str(e)))
        s.goto(f"http://127.0.0.1:{self.srv.server_port}/")
        self.addCleanup(s.close)
        return s

    def test_prepis_con_na_com_a_vratit_uz_neprepise(self):
        s = self._stranka()
        s.click("#email")
        s.keyboard.type("jan@firma.con")
        s.keyboard.press("Tab")
        s.wait_for_function("() => document.querySelector('#email').value === 'jan@firma.com'")
        s.wait_for_selector("text=Opravili jsme .con na .com.")
        s.click("text=Vrátit")
        s.wait_for_function("() => document.querySelector('#email').value === 'jan@firma.con'")
        # Druhé opuštění políčka už nepřepíše
        s.keyboard.press("Tab")
        s.wait_for_timeout(250)
        self.assertEqual(s.input_value("#email"), "jan@firma.con")
        self.assertEqual(self.chyby, [])

    # Napodobí kalendář (LiveView, phx-debounce="blur"): hodnotu bere jen při blur, a když odpověď dorazí,
    # vrátí políčku svou poslední hodnotu a cizí prvky vedle něj vyhodí.
    LIVEVIEW = """() => {
      const el = document.querySelector('#email'), rodic = el.parentNode;
      el.addEventListener('blur', () => {
        const poslano = el.value;
        setTimeout(() => {
          if (document.activeElement !== el) el.value = poslano;
          rodic.querySelectorAll('.naseptavac-hlaska').forEach(h => h.remove());
        }, 120);
      });
    }"""

    def test_oprava_i_hlasky_preziji_prekresleni_formulare(self):
        s = self._stranka()
        s.evaluate(self.LIVEVIEW)
        for napsano, hodnota, hlaska in (
            ("jan@firma.con", "jan@firma.com", "Opravili jsme .con na .com."),
            ("jan@gmial.com", "jan@gmial.com", "Nemysleli jste jan@gmail.com?"),
            ("petr@firma.con", "petr@firma.com", "Opravili jsme .con na .com."),
        ):
            s.fill("#email", "")
            s.click("#email")
            s.keyboard.type(napsano)
            s.keyboard.press("Tab")
            s.wait_for_timeout(700)
            self.assertEqual(s.input_value("#email"), hodnota)
            hlasky = s.eval_on_selector_all(".naseptavac-hlaska", "e => e.map(x => x.innerText)")
            self.assertEqual(len(hlasky), 1, hlasky)
            self.assertIn(hlaska, hlasky[0])
        s.click("text=Vrátit")
        s.wait_for_timeout(1800)
        self.assertEqual(s.input_value("#email"), "petr@firma.con")
        self.assertEqual(s.locator(".naseptavac-hlaska").count(), 0)
        self.assertEqual(self.chyby, [])

    def test_existujici_podobna_koncovka_se_sama_neprepise(self):
        s = self._stranka()
        s.click("#email")
        s.keyboard.type("jan@gmail.co")
        s.keyboard.press("Tab")
        s.wait_for_selector("text=Nemysleli jste jan@gmail.com?")
        self.assertEqual(s.input_value("#email"), "jan@gmail.co")
        self.assertEqual(self.chyby, [])

    def test_neexistujici_domena_a_koncovka(self):
        s = self._stranka()
        with mock.patch.object(emaily, "_dns_over_mail", return_value=("neexistuje", 120)):
            s.click("#email")
            s.keyboard.type("jan@neexistujici-domena-xyz.cz")
            s.keyboard.press("Tab")
            s.wait_for_selector("text=není v provozu (neexistuje)")
        s.fill("#email", "")
        s.click("#email")
        s.keyboard.type("jan@firma.xyzz")
        s.keyboard.press("Tab")
        s.wait_for_selector("text=Koncovka .xyzz neexistuje.")
        self.assertEqual(self.chyby, [])

    def test_naseptavani_pri_psani_desktop_i_mobil_390(self):
        for sirka, vyska in ((1280, 800), (390, 844)):
            with self.subTest(sirka=sirka):
                s = self._stranka(sirka, vyska)
                s.click("#email")
                s.keyboard.type("jan@s")
                s.wait_for_selector("[role=listbox] [role=option]")
                polozky = s.locator("[role=option]").all_text_contents()
                self.assertGreaterEqual(len(polozky), 1)
                self.assertLessEqual(len(polozky), 5)
                self.assertEqual(polozky[0], "jan@seznam.cz")
                self.assertEqual(s.get_attribute("#email", "role"), "combobox")
                self.assertEqual(s.get_attribute("#email", "aria-expanded"), "true")
                # Výběr klávesnicí na desktopu, klepnutím na mobilu
                if sirka >= 800:
                    s.keyboard.press("ArrowDown")
                    self.assertEqual(s.get_attribute("#email", "aria-activedescendant"), "naseptavac-0")
                    s.keyboard.press("Enter")
                else:
                    box = s.locator("[role=listbox]").bounding_box()
                    self.assertLessEqual(box["x"] + box["width"], sirka)
                    s.click("[role=option] >> nth=0")
                self.assertEqual(s.input_value("#email"), "jan@seznam.cz")
                self.assertEqual(s.locator("[role=listbox]").count(), 0)
        self.assertEqual(self.chyby, [])

    def test_naseptavani_vypnuti_atributem(self):
        s = self._stranka()
        s.evaluate("document.querySelector('#email').setAttribute('data-naseptavac-naseptavani', 'off')")
        s.click("#email")
        s.keyboard.type("jan@s")
        s.wait_for_timeout(150)
        self.assertEqual(s.locator("[role=listbox]").count(), 0)
        self.assertEqual(self.chyby, [])


if __name__ == "__main__":
    unittest.main()
