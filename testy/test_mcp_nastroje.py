"""MCP nástroje navíc: jedna jistá adresa, hromadná kontrola, seznam bank, e-mailové domény a první stažení adres."""
from __future__ import annotations

import io
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import unittest
from pathlib import Path
from unittest import mock

import data
from data import postav
from test_mcp import KOREN, META, Zaklad

import dic
import emaily
import firmy
import hledani
import kontrola_verze
import mcp_server
import ruian_import
import server


class SDatabazi(Zaklad):
    @classmethod
    def setUpClass(cls):
        cls.slozka = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.slozka.cleanup)
        cls.h = hledani.Hledac(postav(cls.slozka.name))
        cls.addClassCleanup(cls.h.close)

    def setUp(self):
        super().setUp()
        for cil, hodnota in (("_hledac", self.h), ("_hledac_sk", None), ("DB_SK_CESTA", "/neni/ra_sk.sqlite")):
            p = mock.patch.object(server, cil, hodnota)
            p.start()
            self.addCleanup(p.stop)

    def adresa(self, dotaz, **navic):
        r = self.nastroj("najdi_adresu", dotaz=dotaz, **navic)
        self.assertFalse(r["isError"], r)
        return r["structuredContent"]


class JistaAdresa(SDatabazi):
    def test_jedna_presna(self):
        for dotaz, ceka in [
            ("Václavské náměstí 846/1, Praha", "Václavské náměstí 846/1"),
            ("vaclavske nam. 1 praha 1", "Václavské náměstí 846/1"),
            ("Dlouhá 16/705 Praha", "Dlouhá 705/16"),
            ("Dlouhá 5a, 110 00 Praha 1", "Dlouhá 923/5a"),
            ("28. října 5, Ostrava", "28. října 297/5"),
            ("Nádražní 7, Praha 5", "Nádražní 32/7"),
            ("Dlouhá č. o. 5 Brno", "Dlouhá 11/5"),
            ("Horní Lhota 1", "Horní Lhota 1"),
            ("Dubeč č. ev. 63", "Dubeč č. ev. 63"),
        ]:
            with self.subTest(dotaz):
                d = self.adresa(dotaz)
                self.assertEqual((d["jista"] or {}).get("radek"), ceka, d.get("upresneni"))
                self.assertEqual(d["adresy"][0], d["jista"])
                self.assertNotIn("upresneni", d)

    def test_nejista_rekne_co_doplnit(self):
        for dotaz, ceka in [
            ("Václavské náměstí, Praha", "číslo domu"),
            ("Masarykova 1", "obec nebo PSČ"),
            ("Dubeč 10", "popisné, nebo evidenční"),
            ("Dlouhá 9999 Praha", "takové číslo domu"),
            ("Vaclvske nam 846", "nejbližší"),       # opravený překlep není jistota
            ("Dlouhá č. p. 5 Praha", "nejbližší"),   # 5 je tam jen orientační
            ("Dlouhá 16 Brno", "takové číslo domu"),
            ("Xyzqw 12", "nenašlo"),
        ]:
            with self.subTest(dotaz):
                d = self.adresa(dotaz)
                self.assertIsNone(d["jista"])
                self.assertIn(ceka, d["upresneni"])

    def test_vic_presnych_jde_dopredu(self):
        d = self.adresa("Masarykova 1")
        self.assertEqual({a["obec"] for a in d["adresy"][:2]}, {"Brno", "Lukoveček"})
        self.assertLessEqual(len(d["adresy"]), 7)

    def test_opakovana_slova_server_nezablokuji(self):
        zacatek = time.monotonic()
        for dotaz in ("Brno " * 19 + "5", "Praha " * 17 + "5 5", "Dlouhá 5 " * 9):
            self.adresa(dotaz)
        self.assertLess(time.monotonic() - zacatek, 3)

    def test_stav_dat(self):
        self.assertEqual(self.adresa("Horní Lhota 1")["stav_dat"], {"CZ": "2026-11-30"})


class JistotaNeskociDoJineObce(Zaklad):
    """Část názvu obce nestačí: „Hustopeče“ nejsou Hustopeče nad Bečvou, i když jinde takové číslo není."""

    DOMY = [
        ("Albrechtice", "Albrechtice", "Stonavská", "388", "", "", "73543", "", ""),
        ("Město Albrechtice", "Město Albrechtice", "Hašlerova", "12", "", "", "79395", "", ""),
        ("Hustopeče", "Hustopeče", "Dlouhá", "7", "", "", "69301", "", ""),
        ("Hustopeče nad Bečvou", "Hustopeče nad Bečvou", "Dlouhá", "30", "", "", "75366", "", ""),
        ("Loděnice", "Loděnice", "Horní", "9", "", "", "67175", "", ""),
        ("Horní Loděnice", "Horní Loděnice", "", "1", "", "", "78305", "", ""),
        ("Lhotka", "Zálesí", "", "54", "", "", "11111", "", ""),
        ("Plzeň", "Bory", "Májová", "400", "3", "", "30100", "Plzeň 3", ""),
        ("Brno", "Veveří", "Veveří", "331", "95", "", "60200", "Brno-střed", ""),
        ("Kláštor", "Lazany", "Družstevná", "504", "6", "", "03843", "", ""),
        ("Lazany", "Lazany", "Hlavná", "2", "", "", "97211", "", ""),
    ]

    def test_dotazy(self):
        obce = {**data.OBCE, **{d[0]: (50 + i, 20) for i, d in enumerate(self.DOMY) if d[0] not in data.OBCE}}
        with tempfile.TemporaryDirectory() as slozka, mock.patch.multiple(data, DOMY=data.DOMY + self.DOMY, OBCE=obce):
            h = hledani.Hledac(postav(slozka))
            self.addCleanup(h.close)
            for dotaz, ceka in [
                ("Město Albrechtice 388", None), ("Hašlerova 12, Město Albrechtice", "Hašlerova 12"),
                ("Dlouhá 30, Hustopeče", None), ("Hustopeče 30", None),
                ("Dlouhá 30, Hustopeče nad Bečvou", "Dlouhá 30"), ("Dlouhá 30, 753 66 Hustopeče", "Dlouhá 30"),
                ("Horní 1, Loděnice", None), ("Horní Loděnice 1", "Horní Loděnice 1"), ("ul. Horní 9, Loděnice", "Horní 9"),
                ("Lhotka 54", None), ("Zálesí 54, Lhotka", "Zálesí 54"),  # č. p. platí jen ve své části obce
                ("Ostrava 5", None), ("Májová 3, Plzeň 3", "Májová 400/3"),
                ("Veveří 331/95, Brno-střed", "Veveří 331/95"), ("Veveří 331/95, obec Brno", "Veveří 331/95"),
                ("Družstevná 6, Lazany", None), ("Družstevná 6, Lazany, Kláštor", "Družstevná 504/6"),  # obec Lazany je jinde
                ("Dubeč č. p. 63", None), ("Dubeč 63", None),  # v registru je jen chata s číslem evidenčním
            ]:
                with self.subTest(dotaz), mock.patch.object(server, "_hledac", h):
                    d = self.nastroj("najdi_adresu", dotaz=dotaz)["structuredContent"]
                    self.assertEqual((d["jista"] or {}).get("radek"), ceka)
                    self.assertEqual("upresneni" in d, ceka is None)


class Hromadne(SDatabazi):
    def kontrola(self, **a):
        return self.nastroj("zkontroluj_udaje", **a)

    def test_radky(self):
        r = self.kontrola(radky=[
            {"email": "jan@gamil.cz", "telefon": "777123456"},
            {"ucet": "19-2000145399/0800", "jmeno": ""},
            {"dic": "7001011234", "adresa": "Horní Lhota 1"},
            {"adresa": "Masarykova 1", "iban": "CZ00"},
        ])
        self.assertFalse(r["isError"], r)
        d = r["structuredContent"]
        self.assertEqual([x["radek"] for x in d["radky"]], [1, 2, 3, 4])
        self.assertEqual(d["radky"][0]["email"]["navrh"], "jan@gmail.com")
        self.assertEqual(set(d["radky"][1]), {"radek", "ucet"})  # prázdná buňka se přeskočí
        self.assertFalse(d["radky"][2]["dic"]["ok"])
        self.assertNotIn("1234", json.dumps(d["radky"][2]["dic"]))
        self.assertEqual(d["radky"][2]["adresa"]["adresa"]["radek"], "Horní Lhota 1")
        self.assertIn("obec nebo PSČ", d["radky"][3]["adresa"]["chyba"])
        self.assertEqual(d["souhrn"], {"radku": 4, "s_chybou": [3, 4], "s_upozornenim": [1]})

    def test_meze(self):
        strop = mcp_server.NEJVIC_RADKU
        self.assertLessEqual(strop, 100)
        for a in (
            {"radky": []}, {"radky": "x"}, {"radky": ["x"]}, {"radky": [{"neni": "x"}]}, {"radky": [{"email": 5}]},
            {"radky": [{"email": "x" * 500}]}, {"radky": [{"email": "a@b.cz"}] * (strop + 1)}, {"radky": [{}]},
            {"radky": [{"email": "a@seznam.cz"}], "email": "a@seznam.cz"}, {"radky": [{"radky": []}]},
        ):
            with self.subTest(str(a)[:60]):
                self.assertTrue(self.kontrola(**a)["isError"])
        t = self.kontrola(radky=[{"email": "a@seznam.cz"}, {"email": "tajne" * 100}])["content"][0]["text"]
        self.assertIn("radky[2].email", t)
        self.assertNotIn("tajne", t)
        self.assertFalse(self.kontrola(radky=[{"email": "a@seznam.cz"}] * strop)["isError"])

    def test_sit_ma_casovy_strop_a_prizna_co_neoverila(self):
        radky = [{"email": "jan@firma-jedna.cz", "domena": "firma-dve.cz", "dic": "CZ00006947"}]
        with mock.patch.object(mcp_server, "SIT_NEJVYS", -1), mock.patch.object(emaily, "_dns_over_mail") as m, \
                mock.patch.object(emaily, "_dns_over_existenci") as w, mock.patch.object(dic.Vies, "_posli") as v:
            d = self.kontrola(radky=radky, overit_vies=True)["structuredContent"]["radky"][0]
            for k in (m, w, v):
                k.assert_not_called()
        for pole in ("email", "domena", "dic"):
            self.assertTrue(d[pole]["ok"])
            self.assertIn("varovani", d[pole], pole)

    def test_adresa_jednotlive(self):
        d = self.kontrola(adresa="Dlouhá 16/705, Praha")["structuredContent"]["adresa"]
        self.assertEqual((d["ok"], d["adresa"]["psc"]), (True, "11000"))
        d = self.kontrola(adresa="Masarykova 1")["structuredContent"]["adresa"]
        self.assertFalse(d["ok"])
        self.assertTrue(d["navrhy"])

    def test_chybejici_databaze_nezastavi_ostatni_udaje(self):
        for zeme in ("SK", "CZ,SK"):  # slovenská databáze chybí
            d = self.kontrola(zeme=zeme, adresa="Dlouhá 16/705, Praha", iban="CZ6508000000192000145399")["structuredContent"]
            self.assertTrue(d["iban"]["ok"])
            self.assertIsNone(d["adresa"]["ok"], zeme)
            self.assertIn("SK", d["adresa"]["varovani"])
        d = self.kontrola(zeme="SK", radky=[{"adresa": "Dlouhá 1"}])["structuredContent"]
        self.assertEqual(d["souhrn"], {"radku": 1, "s_chybou": [], "s_upozornenim": [1]})
        d = self.adresa("Dlouhá 16/705, Praha", zeme="CZ,SK")
        self.assertIsNone(d["jista"])
        self.assertEqual(d["adresy"][0]["radek"], "Dlouhá 705/16")
        self.assertIn("SK", d["varovani"])

    def test_schema_se_vejde_do_codexu(self):
        """Codex schéma nástroje nad 5 000 bajtů zkracuje a popisy polí by z něj zmizely."""
        for n in mcp_server.NASTROJE.values():
            self.assertLess(len(json.dumps(n["popis"]["inputSchema"], ensure_ascii=False).encode()), 5000)


class Ciselniky(Zaklad):
    def polozky(self, **a):
        r = self.nastroj("hledej_v_ciselniku", **a)
        self.assertFalse(r["isError"], r)
        return r["structuredContent"]["polozky"]

    def test_cely_seznam_bank(self):
        cz, sk = self.polozky(ciselnik="banky"), self.polozky(ciselnik="banky", zeme="SK")
        self.assertGreater(len(cz), 40)
        self.assertEqual({b["zeme"] for b in sk}, {"SK"})
        self.assertEqual(len(self.polozky(ciselnik="banky", zeme="CZ,SK")), len(cz) + len(sk))
        self.assertIn({"zeme": "CZ", "kod": "0800", "nazev": "Česká spořitelna, a.s.", "bic": "GIBACZPX"}, cz)
        r = self.nastroj("hledej_v_ciselniku", ciselnik="nace")
        self.assertTrue(r["isError"])
        self.assertIn("dotaz", r["content"][0]["text"])

    def test_emailove_domeny(self):
        self.assertEqual(self.polozky(ciselnik="emailove_domeny", dotaz="jan@sez")[0],
                         {"text": "jan@seznam.cz", "domena": "seznam.cz"})
        self.assertEqual(self.polozky(ciselnik="emailove_domeny", dotaz="Gma")[0]["text"], "gmail.com")
        cz, sk = ([x["domena"] for x in self.polozky(ciselnik="emailove_domeny", dotaz="jan@", zeme=z)] for z in ("CZ", "SK"))
        self.assertIn("azet.sk", sk)
        self.assertNotIn("azet.sk", cz)


class RodneCisloVenNejde(Zaklad):
    SKRYTA = ("Novak 7001011234", "700101/1234 Novák", "Novák 700101 123", "70 01 01/1234", "Jan 700101-1234 Praha",
              "700 101 1234", "700101–1234", "700101—1234", "700101\\1234", "700101_1234", "700101,1234", "700101:1234",
              "７００１０１１２３４", "700101\u200b1234", "Jan Novak 700 101 1234", "7001 011 234 Novak", "CZ7001011234",
              "755101 1234", "700101 / 1234", "700101, 1234", "700101 - / 1234")

    def test_ani_uvnitr_dotazu_na_firmu(self):
        for zeme in ("CZ", "SK", "CZ,SK"):
            for dotaz in self.SKRYTA:
                with self.subTest((zeme, dotaz)), mock.patch.object(server.ARES, "_posli") as a, \
                        mock.patch.object(server.RPO, "_posli") as r:
                    v = self.nastroj("najdi_firmu", dotaz=dotaz, zeme=zeme)
                    self.assertTrue(v["isError"])
                    self.assertNotIn("1234", json.dumps(v))
                    # stejná ochrana pro HTTP API
                    self.assertEqual(firmy.hledej_firmy(dotaz, hledani.parsuj_zeme(zeme), server.ARES, server.RPO), [])
                    a.assert_not_called()
                    r.assert_not_called()

    def test_bezny_dotaz_projde(self):
        for dotaz in ("27082440", "Alza 2000", "28. října 2024 s.r.o.", "27082440 Praha 11000", "ABC 12345678", "1. FC 1234567",
                      "SVJ 424 425 426", "270 82 440", "27082440 11", "Dům 12, 15, 2024", "SVJ č.p. 705, 706, 707",
                      "SVJ Lipová 1012, 110 00 Praha", "Společenství vlastníků domu 1105, 250 01 Brandýs", "Družstvo 1009-1011, 10"):
            with self.subTest(dotaz):
                self.assertFalse(firmy.obsahuje_rodne_cislo(dotaz))

    def test_slovenske_dic_bez_predpony(self):
        r = self.nastroj("zkontroluj_udaje", dic="2020273893", zeme="SK")
        self.assertTrue(r["isError"])
        self.assertIn("SK2020273893", r["content"][0]["text"])
        self.assertIn("kódem země", r["content"][0]["text"])
        self.assertTrue(self.nastroj("zkontroluj_udaje", dic="SK2020273893")["structuredContent"]["dic"]["ok"])


class PrvniStazeni(Zaklad):
    def setUp(self):
        super().setUp()
        slozka = tempfile.TemporaryDirectory()
        self.addCleanup(slozka.cleanup)
        self.cil = Path(slozka.name) / "adresy" / "ruian.sqlite"
        for cil, hodnota in (("_hledac", None), ("DB_CESTA", str(self.cil))):
            p = mock.patch.object(server, cil, hodnota)
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(lambda: server._hledac and server._hledac.close())
        self.stahovani = mcp_server.Stahovani(("CZ",))
        p = mock.patch.object(mcp_server, "STAHOVANI", self.stahovani)
        p.start()
        self.addCleanup(p.stop)

    def test_stahne_jednou_a_odpovi(self):
        def stahni(vystup):
            os.replace(postav(os.path.dirname(vystup)), vystup)

        with mock.patch.object(ruian_import, "main", side_effect=stahni) as m:
            for _ in range(2):
                r = self.nastroj("najdi_adresu", dotaz="Horní Lhota 1")
                self.assertEqual(r["structuredContent"]["jista"]["radek"], "Horní Lhota 1")
            m.assert_called_once()
        self.assertEqual([p.name for p in self.cil.parent.iterdir()], ["ruian.sqlite"])

    def test_dlouhe_stahovani_nezablokuje(self):
        pust = threading.Event()
        with mock.patch.object(ruian_import, "main", side_effect=lambda _: pust.wait(20)) as m, \
                mock.patch.object(mcp_server, "CEKANI", 0.05):
            for _ in range(2):
                r = self.nastroj("najdi_adresu", dotaz="Praha")
                self.assertTrue(r["isError"])
                self.assertIn("stahují", r["content"][0]["text"])
            m.assert_called_once()
            pust.set()
            self.stahovani.pockej("CZ", 20)

    def test_nepovedene_stazeni_rekne_co_dal_a_zkusi_to_znovu(self):
        with mock.patch.object(ruian_import, "main", side_effect=SystemExit("odkaz")) as m, \
                mock.patch("sys.stderr", io.StringIO()):
            for _ in range(2):
                r = self.nastroj("najdi_adresu", dotaz="Praha")
                self.assertTrue(r["isError"])
                self.assertIn("nepovedlo", r["content"][0]["text"])
            self.assertEqual(m.call_count, 2)
        self.assertEqual(list(self.cil.parent.iterdir()), [])

    def test_poskozena_databaze_rekne_ze_se_ma_smazat(self):
        self.cil.parent.mkdir(parents=True)
        self.cil.write_bytes(b"to neni databaze")
        with mock.patch.object(ruian_import, "main") as m, mock.patch("sys.stdout", io.StringIO()):
            t = self.nastroj("najdi_adresu", dotaz="Praha")["content"][0]["text"]
            m.assert_not_called()
        self.assertIn(str(self.cil), t)
        self.assertIn("smažte", t)
        self.assertNotIn("připojení", t)

    def test_bez_prepinace_se_nic_nestahuje(self):
        with mock.patch.object(mcp_server, "STAHOVANI", mcp_server.Stahovani(())), \
                mock.patch.object(ruian_import, "main") as m:
            self.assertTrue(self.nastroj("najdi_adresu", dotaz="Praha")["isError"])
            m.assert_not_called()

    def test_slozka_dat(self):
        self.assertEqual(mcp_server.slozka_dat(KOREN), KOREN / "data")  # naklonované repo
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"XDG_DATA_HOME": d, "LOCALAPPDATA": d}):
            jinde = mcp_server.slozka_dat(Path(d))  # nainstalovaný balíček: data přežijí aktualizaci
            self.assertEqual(jinde.name, "naseptavac-adres")
            self.assertNotEqual(jinde.parent, Path(d) / "data")


class Balicky(unittest.TestCase):
    def test_verze_a_nastroje_sedi(self):
        verze = kontrola_verze.aktualni_verze()
        manifest = json.loads((KOREN / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["version"], verze)
        self.assertEqual([n["name"] for n in manifest["tools"]], list(mcp_server.NASTROJE))
        p = tomllib.loads((KOREN / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertIn("version", p["project"]["dynamic"])  # bere se z VERSION, ať nejsou dvě
        self.assertIn(f"## [{verze}]", (KOREN / "CHANGELOG.md").read_text(encoding="utf-8"))

    def test_spoustec_z_cizi_slozky(self):
        """Tak ho spouští uvx: modul uvnitř balíčku, jiná složka, žádné PYTHONPATH."""
        kod = ("import importlib.util as u; s = u.spec_from_file_location('naseptavac_adres.spustit_mcp', r'%s');"
               "m = u.module_from_spec(s); s.loader.exec_module(m); m.main()" % (KOREN / "spustit_mcp.py"))
        z = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {"_meta": META}}
        with tempfile.TemporaryDirectory() as d:
            p = subprocess.run([sys.executable, "-I", "-c", kod], input=json.dumps(z).encode() + b"\n",
                               capture_output=True, cwd=d, timeout=30)
        self.assertEqual(len(json.loads(p.stdout)["result"]["tools"]), 5, p.stderr)

    def test_navody_uvadi_vsechny_nastroje(self):
        for soubor in ("README.md", "README.en.md"):
            text = (KOREN / soubor).read_text(encoding="utf-8")
            for jmeno in mcp_server.NASTROJE:
                self.assertIn(f"`{jmeno}`", text, soubor)
            for odkaz in re.findall(r"config=([A-Za-z0-9%+/=]+)", text):
                import base64
                import urllib.parse
                self.assertEqual(json.loads(base64.b64decode(urllib.parse.unquote(odkaz)))["command"], "uvx")


if __name__ == "__main__":
    unittest.main()
