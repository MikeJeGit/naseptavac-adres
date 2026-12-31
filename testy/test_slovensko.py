"""Testy slovenské podpory: adresy (Register adries MV SR), firmy (RPO), telefony +421,
SK NACE, elektronické schránky OVM, slovenská jména, země, hlášky, API a přepínač ve widgetu.
"""
from __future__ import annotations

import csv
import json
import os
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock

import data

import datovky
import dic
import emaily
import firmy
import hlasky
import hledani
import iban
import jmena
import kontroly
import nace
import server
import sk_adresy_import
import zeme

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


SK_HLAVICKA = [
    "IDENTIFIKATOR", "KRAJ", "OKRES", "OBEC", "CAST_OBCE",
    "ULICA", "SUPISNE_CISLO", "ORIENTACNE_CISLO_CELE", "PSC", "ADRBOD_X", "ADRBOD_Y",
]

SK_DOMY = [
    ("599763A", "Bratislavský", "Bratislava I", "Bratislava-Staré Mesto", "", "Hodžovo námestie", "2978", "1", "81106"),
    ("5110004834", "Bratislavský", "Bratislava I", "Bratislava-Staré Mesto", "", "Námestie slobody", "2899", "1", "81106"),
    ("5110002315", "Bratislavský", "Bratislava I", "Bratislava-Staré Mesto", "", "Pribinova", "32", "2", "81272"),
    ("5110009999", "Bratislavský", "Bratislava II", "Bratislava-Ružinov", "", "Bajkalská", "1924", "28", "81762"),
    ("5403006180", "Košický", "Košice I", "Košice-Staré Mesto", "", "Hlavná", "68", "59", "04001"),
    ("5403006191", "Košický", "Košice I", "Košice-Staré Mesto", "", "Námestie Maratónu mieru", "1", "1", "04001"),
    ("4350203", "Banskobystrický", "Banská Bystrica", "Banská Bystrica", "Banská Bystrica", "Námestie SNP", "1", "1", "97401"),
    ("4350204", "Banskobystrický", "Banská Bystrica", "Banská Bystrica", "Banská Bystrica", "Československej armády", "26", "26", "97401"),
    ("4320536", "Banskobystrický", "Banská Bystrica", "Badín", "", "", "149", "", "97632"),
    ("4320537", "Žilinský", "Žilina", "Žilina", "Žilina", "Mariánske námestie", "10", "5", "01001"),
    ("4320538", "Žilinský", "Ružomberok", "Ružomberok", "Ružomberok", "Nám. A. Hlinku", "1098", "1", "03401"),
    ("4320539", "Prešovský", "Poprad", "Poprad", "Poprad", "Nábrežie Jána Pavla II.", "2802", "3", "05801"),
    ("4320540", "Prešovský", "Stará Ľubovňa", "Stará Ľubovňa", "Stará Ľubovňa", "Námestie sv. Mikuláša", "12", "4A", "06401"),
    ("4320541", "Nitriansky", "Nitra", "Nitra", "Nitra", "Štefánikova trieda", "60", "60", "94901"),
    ("4320542", "Nitriansky", "Nitra", "Nitra", "Nitra", "Svätoplukovo námestie", "1", "1", "94901"),
    ("4320543", "Trnavský", "Trnava", "Trnava", "Trnava", "Trojičné námestie", "1", "1", "91701"),
    ("4320544", "Trenčiansky", "Trenčín", "Trenčín", "Trenčín", "Mierové námestie", "2", "2", "91101"),
    ("4320545", "Žilinský", "Kráľova Lehota", "Kráľova Lehota", "", "Kŕčová", "88", "", ""),  # chybějící PSČ + ŕ, ľ
]

RPO_TELEKOM = {
    "id": 1013242,
    "identifiers": [{"value": "35763469", "validFrom": "1999-04-01"}],
    "fullNames": [
        {"value": "Slovak Telecom, a.s.", "validFrom": "2004-01-15", "validTo": "2006-03-07"},
        {"value": "Slovak Telekom, a.s.", "validFrom": "2006-03-08"},
    ],
    "addresses": [{
        "validFrom": "2013-07-01", "street": "Bajkalská", "regNumber": 0, "buildingNumber": "28",
        "postalCodes": ["81762"], "municipality": {"value": "Bratislava"},
    }],
}


def postav_sk(slozka: str) -> str:
    csv_cesta = os.path.join(slozka, "ra_sk_08_2026.csv")
    radky = [SK_HLAVICKA]
    for r in SK_DOMY:
        radky.append([*r, "17,1", "48,1"])
    # Duplicitní identifikátor (reálný okrajový případ v exportu MV SR)
    radky.append([*SK_DOMY[0], "17,1", "48,1"])
    # Výplň kvůli váze měst (Bratislava > Košice > Žilina)
    for i in range(120):
        radky.append([f"BA{i}", "Bratislavský", "Bratislava III", "Bratislava-Nové Mesto", "", "Výplňová", str(1000 + i), "", "83101", "", ""])
    for i in range(60):
        radky.append([f"KE{i}", "Košický", "Košice II", "Košice-Západ", "", "Výplňová", str(1000 + i), "", "04011", "", ""])
    with open(csv_cesta, "w", encoding="utf-8", newline="") as f:
        csv.writer(f, delimiter=";").writerows(radky)
    db = os.path.join(slozka, "ra_sk.sqlite")
    sk_adresy_import.postav(db, csv_cesta, min_adres=50, stav="2026-08-20")
    return db


class TestSlovenskeAdresy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.slozka = tempfile.TemporaryDirectory()
        cls.h_cz = hledani.Hledac(data.postav(cls.slozka.name))
        cls.h_sk = hledani.Hledac(postav_sk(cls.slozka.name))
        cls.mapa = {"CZ": cls.h_cz, "SK": cls.h_sk}

    @classmethod
    def tearDownClass(cls):
        cls.h_cz.close()
        cls.h_sk.close()
        cls.slozka.cleanup()

    def test_import_meta_a_tvar_odpovedi(self):
        self.assertEqual(self.h_sk.meta["zeme"], "SK")
        self.assertEqual(self.h_sk.meta["stav"], "2026-08-20")
        self.assertIn("CC0", self.h_sk.meta["zdroj"])
        r = self.h_sk.hledej("Hodzovo namestie 1 Bratislava")
        self.assertTrue(r)
        self.assertEqual(r[0]["kod"], "599763A")
        self.assertEqual(r[0]["zeme"], "SK")
        self.assertEqual(r[0]["psc"], "81106")
        self.assertEqual(r[0]["cp"], "2978")
        self.assertEqual(r[0]["co"], "1")
        self.assertIn("811 06 Bratislava-Staré Mesto", r[0]["text"])

    def test_slovenska_diakritika_zkratky_a_preklepy(self):
        pripady = [
            ("Hodzvoo namestie 1 Bratislava", "Hodžovo námestie"),
            ("nam. slobody 1 Bratislava 1", "Námestie slobody"),
            ("ulica Pribinvoa 2 Bratislava", "Pribinova"),
            ("Stara Lubovna nam. sv. Mikulasa 4a", "Stará Ľubovňa"),
            ("Kralova Lehota Krcova 88", "Kráľova Lehota"),
            ("Stefanikova tr. 60 Nitra", "Štefánikova trieda"),
            ("Svatoplukvoo namestie Nitra", "Svätoplukovo námestie"),
            ("Csl. arm. 26 Banska Bystrica", "Československej armády"),
            ("nabr. Jana Pavla Popard", "Poprad"),
            ("Hlavna 59 Koscie", "Košice-Staré Mesto"),
            ("Badin 149", "Badín 149, 976 32 Badín"),
            ("Hodzovo namestie s. c. 2978", "Hodžovo námestie 2978/1"),
        ]
        for dotaz, ceka in pripady:
            with self.subTest(dotaz):
                r = self.h_sk.hledej(dotaz)
                self.assertTrue(r, f"{dotaz}: nic")
                self.assertIn(ceka, r[0]["text"])

    def test_chybejici_psc_bez_uvodni_mezery(self):
        r = self.h_sk.hledej("Kralova Lehota 88")
        self.assertTrue(r)
        self.assertEqual(r[0]["psc"], "")
        self.assertEqual(r[0]["text"], "Kŕčová 88, Kráľova Lehota")

    def test_spolecne_hledani_cz_sk_a_oboji(self):
        cz = hledani.hledej_vice(self.mapa, "Vaclavske nam", ("CZ",))
        self.assertTrue(cz and "zeme" not in cz[0])
        self.assertEqual(hledani.hledej_vice(self.mapa, "Hodzovo namestie", ("CZ",)), [])

        sk = hledani.hledej_vice(self.mapa, "Hodzovo namestie", ("SK",))
        self.assertTrue(sk and sk[0]["zeme"] == "SK")
        self.assertEqual(hledani.hledej_vice(self.mapa, "Vaclavske nam", ("SK",)), [])

        oba_cz = hledani.hledej_vice(self.mapa, "Vaclavske nam", ("CZ", "SK"))
        self.assertTrue(oba_cz and oba_cz[0]["zeme"] == "CZ")
        oba_sk = hledani.hledej_vice(self.mapa, "Hodzovo namestie", ("CZ", "SK"))
        self.assertTrue(oba_sk and oba_sk[0]["zeme"] == "SK")

    def test_parsuj_zeme(self):
        self.assertEqual(hledani.parsuj_zeme(""), ("CZ",))
        self.assertEqual(hledani.parsuj_zeme("sk"), ("SK",))
        self.assertEqual(hledani.parsuj_zeme("CZ,SK"), ("CZ", "SK"))
        self.assertEqual(hledani.parsuj_zeme("all"), ("CZ", "SK"))
        self.assertEqual(hledani.parsuj_zeme("neznama"), ("CZ",))


class TestSlovenskeFirmyRpo(unittest.TestCase):
    def setUp(self):
        self.rpo = firmy.Rpo()
        self.ares = firmy.Ares()

    def test_rpo_ico_nazev_a_razeni(self):
        zanikla = {
            "id": 999,
            "identifiers": [{"value": "31322832"}],
            "fullNames": [{"value": "Slovak Telekom Old s.r.o."}],
            "addresses": [{"street": "Hlavná", "regNumber": 10, "postalCodes": ["04001"], "municipality": {"value": "Košice"}}],
            "termination": "2020-01-01",
        }
        with mock.patch.object(self.rpo, "_posli", return_value={"results": [zanikla, RPO_TELEKOM]}) as posli:
            f = self.rpo.hledej("35763469")
            self.assertEqual(f[0]["nazev"], "Slovak Telekom, a.s.")
            self.assertEqual(f[0]["zeme"], "SK")
            self.assertTrue(f[0]["aktivni"])
            self.assertEqual(f[0]["adresa"]["text"], "Bajkalská 28, 817 62 Bratislava")
            # Podruhé z paměti
            self.rpo.hledej("357 63 469")
            self.assertEqual(posli.call_count, 1)

            # Podle názvu: aktivní před zaniklou
            seznam = self.rpo.hledej("Slovak Telekom")
            self.assertEqual([x["aktivni"] for x in seznam], [True, False])

    def test_rpo_chybne_ico_nejde_ven(self):
        with mock.patch.object(self.rpo, "_posli") as posli:
            self.assertEqual(self.rpo.hledej("35763460"), [])
            posli.assert_not_called()

    def test_spolecne_firmy_preziji_vypadek_jednoho_registru(self):
        with mock.patch.object(self.ares, "hledej", side_effect=firmy.Nedostupne), mock.patch.object(
            self.rpo, "_posli", return_value={"results": [RPO_TELEKOM]}
        ):
            r = firmy.hledej_firmy("35763469", zeme=("CZ", "SK"), ares=self.ares, rpo=self.rpo)
            self.assertEqual(len(r), 1)
            self.assertEqual(r[0]["zeme"], "SK")


class TestSlovenskeModulyAHlasky(unittest.TestCase):
    def test_telefony_sk_a_hlasky(self):
        r = kontroly.kontrola_telefonu("0905 123 456", zeme="SK", jazyk="sk")
        self.assertTrue(r["ok"])
        self.assertEqual(r["format"], "+421 905 123 456")

        r2 = kontroly.kontrola_telefonu("905123456", zeme="SK", jazyk="sk")
        self.assertTrue(r2["ok"])
        self.assertEqual(r2["format"], "+421 905 123 456")

        r_oba = kontroly.kontrola_telefonu("0905 123 456", zeme=("CZ", "SK"))
        self.assertTrue(r_oba["ok"])
        self.assertEqual(r_oba["format"], "+421 905 123 456")

        chyba = kontroly.kontrola_telefonu("12345", zeme="SK", jazyk="sk")
        self.assertFalse(chyba["ok"])
        self.assertIn("Telefónne číslo", chyba["chyba"])

        if kontroly.phonenumbers:
            pevna = kontroly.kontrola_telefonu("02 5555 1234", zeme="SK", jazyk="sk")
            self.assertTrue(pevna["ok"])
            self.assertEqual(pevna["typ"], "pevná linka")
            placena = kontroly.kontrola_telefonu("+421 900 123 456", zeme="SK", jazyk="sk")
            self.assertFalse(placena["ok"])
            self.assertIn("platená linka", placena["chyba"])

    def test_ucty_sk_a_czsk(self):
        # 0900 = Slovenská sporiteľňa (NBS)
        r_sk = kontroly.kontrola_uctu("19-2000145399/0900", zeme="SK", jazyk="sk")
        self.assertTrue(r_sk["ok"])
        self.assertEqual(r_sk["zeme"], "SK")
        self.assertIn("Slovenská sporiteľňa", r_sk["banka"])

        self.assertFalse(kontroly.kontrola_uctu("19-2000145399/0900", zeme="CZ")["ok"])
        self.assertTrue(kontroly.kontrola_uctu("19-2000145399/0900", zeme=("CZ", "SK"))["ok"])
        chyba_sk = kontroly.kontrola_uctu("19-2000145399/9999", zeme="SK", jazyk="sk")
        self.assertIn("na Slovensku neexistuje", chyba_sk["chyba"])

    def test_jmena_slovenska_diakritika_a_naseptavani(self):
        self.assertEqual(jmena.kontrola_jmena("ing. lubomir kovac, artd.", zeme="SK", jazyk="sk")["format"], "Ing. Lubomir Kovac, ArtD.")
        navrh = jmena.kontrola_jmena("lubomir kovac", zeme="SK", jazyk="sk").get("navrh")
        self.assertEqual(navrh, "Ľubomír Kováč")
        self.assertEqual(jmena.kontrola_jmena("Zuzana Kovacova", zeme="SK", jazyk="sk").get("navrh"), "Zuzana Kováčová")
        self.assertIn("Ľubomír", [x["text"] for x in jmena.hledej_jmena("lubo", "krestni", zeme="SK")])
        self.assertIn("Kováč", [x["text"] for x in jmena.hledej_jmena("kovac", "prijmeni", zeme="SK")])
        self.assertIn("Meno nevyzerá", jmena.kontrola_jmena("Jan123", zeme="SK", jazyk="sk")["chyba"])

    def test_sk_nace(self):
        self.assertGreaterEqual(len(nace.NACE_SK), 1000)
        k = nace.kontrola_nace("62.10", zeme="SK", jazyk="sk")
        self.assertTrue(k["ok"])
        self.assertIn("Počítačové programovanie", k["nazev"])
        it = nace.hledej_nace("programovanie", zeme="SK", jazyk="sk")
        self.assertTrue(any(x["kod"] == "62.10" for x in it))
        chyba = nace.kontrola_nace("99.99", zeme="SK", jazyk="sk")
        self.assertFalse(chyba["ok"])
        self.assertIn("SK NACE", chyba["chyba"])

    def test_ovm_sk_schranky(self):
        mv = datovky.kontrola_id_ds("ico://sk/00151866", zeme="SK", jazyk="sk")
        self.assertTrue(mv["ok"] and mv["ovm"])
        self.assertEqual(mv["zeme"], "SK")
        self.assertIn("vnútra", mv["nazev"].lower())

        mv_ico = datovky.kontrola_id_ds("00151866", zeme="SK", jazyk="sk")
        self.assertTrue(mv_ico["ok"] and mv_ico["ovm"])
        self.assertEqual(mv_ico["format"], "ico://sk/00151866")

        ebox = datovky.kontrola_id_ds("E0005593011", zeme="SK", jazyk="sk")
        self.assertTrue(ebox["ok"] and ebox["format"] == "E0005593011")

        nalezy = datovky.hledej_datovku("ministerstvo vnutra", zeme="SK")
        self.assertTrue(any(x["ico"] == "00151866" for x in nalezy))

        chyba = datovky.kontrola_id_ds("neplatne", zeme="SK", jazyk="sk")
        self.assertFalse(chyba["ok"])
        self.assertIn("elektronickej schránky", chyba["chyba"])

    def test_zeme_emaily_iban_dic_slovensky(self):
        it = zeme.hledej_zemi("Taliansko", jazyk="sk")
        self.assertTrue(it and it[0]["kod"] == "IT" and it[0]["nazev"] == "Taliansko")
        at = zeme.kontrola_zeme("Rakúsko", jazyk="sk")
        self.assertTrue(at["ok"] and at["kod"] == "AT" and at["format"] == "Rakúsko")

        domeny_sk = emaily.naseptavac_domeny("SK")
        self.assertLess(domeny_sk.index("azet.sk"), domeny_sk.index("seznam.cz"))
        self.assertIn("zadajte v tvare", emaily.kontrola_emailu("spatny", jazyk="sk")["chyba"])
        self.assertIn("Kontrolný súčet IBAN", iban.kontrola_iban("SK0012000000198742637541", jazyk="sk")["chyba"])
        self.assertIn("IČ DPH", dic.kontrola_dic_tvar("SK2020273894", jazyk="sk")["chyba"])
        self.assertEqual(hlasky.norm_jazyk("", ("SK",)), "sk")
        self.assertEqual(hlasky.norm_jazyk("", ("CZ", "SK")), "cs")

    def test_dockerfile_obsahuje_slovenske_datove_soubory(self):
        koren = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(koren, "Dockerfile"), encoding="utf-8") as f:
            df = f.read()
        self.assertIn("nace_sk.json", df)
        self.assertIn("ovm_sk.json", df)


class TestServerAWidgetSlovensko(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.slozka = tempfile.TemporaryDirectory()
        server.DB_CESTA = data.postav(cls.slozka.name)
        server.DB_SK_CESTA = postav_sk(cls.slozka.name)
        server._hledac = None
        server._hledac_sk = None
        server.LIMIT = server.Limit(10_000)
        server.DNS_LIMIT = server.Limit(10_000)
        server.ARES = firmy.Ares()
        server.RPO = firmy.Rpo()
        cls.p_rpo = mock.patch.object(server.RPO, "_posli", return_value={"results": [RPO_TELEKOM]}).start()
        cls.p_dns = mock.patch.object(emaily, "prijima_postu", return_value=None).start()
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), server.Obsluha)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        mock.patch.stopall()
        if server._hledac is not None:
            server._hledac.close()
            server._hledac = None
        if server._hledac_sk is not None:
            server._hledac_sk.close()
            server._hledac_sk = None
        cls.slozka.cleanup()

    def get(self, cesta: str, **q):
        u = self.url + cesta + ("?" + urllib.parse.urlencode(q) if q else "")
        with urllib.request.urlopen(u, timeout=5) as r:
            return r.status, json.loads(r.read())

    def test_api_slovensko_a_oboji(self):
        _, health = self.get("/health")
        self.assertTrue(health["ruian"] and health["ra_sk"])
        self.assertGreater(health["adres_sk"], 100)

        _, sk_adr = self.get("/api/adresy", q="Hodzvoo namestie 1", zeme="SK")
        self.assertEqual(sk_adr["adresy"][0]["zeme"], "SK")
        self.assertIn("Hodžovo námestie", sk_adr["adresy"][0]["text"])

        _, oba_adr = self.get("/api/adresy", q="Vaclavske nam", zeme="CZ,SK")
        self.assertEqual(oba_adr["adresy"][0]["zeme"], "CZ")
        _, oba_sk = self.get("/api/adresy", q="Pribinvoa 2", zeme="CZ,SK")
        self.assertEqual(oba_sk["adresy"][0]["zeme"], "SK")

        _, sk_firmy = self.get("/api/firmy", q="35763469", zeme="SK")
        self.assertEqual(sk_firmy["firmy"][0]["nazev"], "Slovak Telekom, a.s.")

        _, sk_nace = self.get("/api/nace", q="programovanie", zeme="SK")
        self.assertTrue(any(x["kod"] == "62.10" for x in sk_nace["nace"]))

        _, sk_ovm = self.get("/api/datovky", q="ministerstvo vnutra", zeme="SK")
        self.assertTrue(any(x["ico"] == "00151866" for x in sk_ovm["datovky"]))

        _, sk_kontrola = self.get(
            "/api/kontrola",
            tel="0905123456",
            ucet="19-2000145399/0900",
            jmeno="lubomir kovac",
            nace="99.99",
            krajina="SK",
            jazyk="sk",
        )
        self.assertEqual(sk_kontrola["tel"]["format"], "+421 905 123 456")
        self.assertTrue(sk_kontrola["ucet"]["ok"])
        self.assertEqual(sk_kontrola["jmeno"]["navrh"], "Ľubomír Kováč")
        self.assertIn("SK NACE", sk_kontrola["nace"]["chyba"])

    @unittest.skipUnless(sync_playwright, "chybí playwright")
    def test_prepinac_zeme_ve_widgetu(self):
        with sync_playwright() as p:
            b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM") or None)
            s = b.new_page(viewport={"width": 1280, "height": 900})
            s.set_default_timeout(5000)
            chyby = []
            s.on("pageerror", lambda e: chyby.append(str(e)))
            try:
                s.goto(self.url + "/")
                # Přepnutí na Slovensko (SK)
                s.click('button[data-zeme="SK"]')
                s.wait_for_function("() => document.querySelector('#formular').getAttribute('data-naseptavac-zeme') === 'SK'")
                self.assertEqual(s.locator('select[aria-label="Predvoľba"]').input_value(), "+421")

                # Slovenská adresa s překlepem
                s.click("#adresa")
                s.keyboard.type("Hodzvoo namestie 1")
                s.wait_for_selector("[role=option]")
                self.assertEqual(s.get_attribute("[role=listbox]", "aria-label"), "Návrhy adries")
                s.click("[role=option] >> nth=0")
                s.wait_for_function("() => document.querySelector('#adresa').value.includes('Hodžovo námestie')")
                self.assertEqual(s.input_value("#psc"), "811 06")

                # Slovenská firma (RPO)
                s.click("#ico")
                s.keyboard.type("35763469")
                s.keyboard.press("Tab")
                s.wait_for_function("() => document.querySelector('#firma').value === 'Slovak Telekom, a.s.'")

                # Slovenský telefon s úvodní nulou + slovenské hlášky u jména
                s.click("input[autocomplete=tel-national]")
                s.keyboard.type("0905123456")
                s.keyboard.press("Tab")
                s.wait_for_function("() => document.querySelector('#tel').value === '+421 905 123 456'")

                s.click("#jmeno")
                s.keyboard.type("lubomir kovac")
                s.keyboard.press("Tab")
                s.wait_for_selector("text=Nemysleli ste")
                s.click("text=Ľubomír Kováč")
                self.assertEqual(s.input_value("#jmeno"), "Ľubomír Kováč")

                # Přepnutí na CZ + SK (obojí)
                s.click('button[data-zeme="CZ,SK"]')
                s.fill("#adresa", "")
                s.click("#adresa")
                s.keyboard.type("Vaclavske nam")
                s.wait_for_selector("[role=option]")
                s.click("[role=option] >> nth=0")
                s.wait_for_function("() => document.querySelector('#adresa').value.includes('Václavské náměstí')")
                self.assertEqual(chyby, [])
            finally:
                s.close()
                b.close()


if __name__ == "__main__":
    unittest.main()
