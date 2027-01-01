"""MCP server: protokol (nový bez navázání i starší s `initialize`), nástroje a ochrana rodných čísel."""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from data import postav

import firmy
import mcp_server
import server

KOREN = Path(__file__).resolve().parent.parent
META = {"io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {}}
FIRMA = {"ico": "00006947", "dic": "CZ7001011234", "nazev": "Jan Smyšlený", "aktivni": True, "adresa": {}, "text": "Jan Smyšlený"}


class Zaklad(unittest.TestCase):
    def setUp(self):
        self.mcp = mcp_server.Mcp()

    def dotaz(self, metoda, parametry=None, meta=META, id_=1):
        p = {**(parametry or {}), **({"_meta": meta} if meta is not None else {})}
        return self.mcp.zprava({"jsonrpc": "2.0", "id": id_, "method": metoda, "params": p})

    def nastroj(self, jmeno, /, **argumenty):
        return self.dotaz("tools/call", {"name": jmeno, "arguments": argumenty})["result"]


class Protokol(Zaklad):
    def test_novy_protokol(self):
        r = self.dotaz("server/discover")["result"]
        self.assertEqual((r["resultType"], r["supportedVersions"]), ("complete", ["2026-07-28"]))
        self.assertIn("tools", r["capabilities"])
        r = self.dotaz("tools/list")["result"]
        self.assertEqual(r["resultType"], "complete")
        self.assertIn("ttlMs", r)
        self.assertEqual(len({n["name"] for n in r["tools"]}), 5)
        for n in r["tools"]:
            self.assertRegex(n["name"], r"\A[a-z_]+\Z")
            self.assertFalse(n["inputSchema"]["additionalProperties"])
            self.assertTrue(n["annotations"]["readOnlyHint"])

    def test_chybna_verze_a_chybejici_meta(self):
        e = self.dotaz("tools/list", meta={**META, "io.modelcontextprotocol/protocolVersion": "1900-01-01"})["error"]
        self.assertEqual((e["code"], e["data"]), (-32022, {"supported": ["2026-07-28"], "requested": "1900-01-01"}))
        self.assertEqual(self.dotaz("tools/list", meta=None)["error"]["code"], -32602)
        bez = {"io.modelcontextprotocol/protocolVersion": "2026-07-28"}
        self.assertEqual(self.dotaz("tools/list", meta=bez)["error"]["code"], -32602)

    def test_starsi_protokol(self):
        for chce, dostane in [("2025-06-18", "2025-06-18"), ("2025-11-25", "2025-11-25"), ("2024-11-05", "2025-11-25")]:
            self.mcp = mcp_server.Mcp()
            r = self.dotaz("initialize", {"protocolVersion": chce, "capabilities": {}}, meta=None)["result"]
            self.assertEqual(r["protocolVersion"], dostane)
            self.assertEqual(r["serverInfo"]["name"], "naseptavac-adres")
            self.assertIsNone(self.mcp.zprava({"jsonrpc": "2.0", "method": "notifications/initialized"}))
            self.assertEqual(self.dotaz("ping", meta=None)["result"], {})
            r = self.dotaz("tools/list", meta=None)["result"]
            self.assertEqual(set(r), {"tools"})

    def test_chybne_zpravy(self):
        for z in ([], "x", {"id": 1}, {"jsonrpc": "2.0", "id": None, "method": "ping"}, {"jsonrpc": "2.0", "id": 1, "method": 5}):
            self.assertEqual(self.mcp.zprava(z)["error"]["code"], -32600, z)
        self.assertEqual(self.dotaz("neco/jineho")["error"]["code"], -32601)
        self.assertEqual(self.dotaz("tools/call", {"name": "neni", "arguments": {}})["error"]["code"], -32602)
        self.assertEqual(self.mcp.zprava({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": []})["error"]["code"], -32602)

    def test_proud(self):
        vstup = b'{rozbite\n\n' + json.dumps({"jsonrpc": "2.0", "id": "a", "method": "tools/call", "params": {
            "_meta": META, "name": "zkontroluj_udaje", "arguments": {"jmeno": "\ud800 jan"}}}).encode() + b"\n"
        vystup = io.BytesIO()
        self.mcp.obsluhuj(io.BytesIO(vstup), vystup)
        radky = [json.loads(x) for x in vystup.getvalue().splitlines()]
        self.assertEqual([x.get("id") for x in radky], [None, "a"])
        self.assertEqual(radky[0]["error"]["code"], -32700)


class Nastroje(Zaklad):
    def setUp(self):
        super().setUp()
        for cil in ("_hledac", "_hledac_sk"):
            p = mock.patch.object(server, cil, None)
            p.start()
            self.addCleanup(p.stop)

    def test_adresa(self):
        with tempfile.TemporaryDirectory() as slozka, mock.patch.object(server, "DB_CESTA", postav(slozka)), \
                mock.patch.object(server, "DB_SK_CESTA", os.path.join(slozka, "neni")):
            r = self.nastroj("najdi_adresu", dotaz="Vaclvske nam 846")
            self.assertFalse(r["isError"])
            d = r["structuredContent"]
            self.assertEqual((d["adresy"][0]["ulice"], d["adresy"][0]["zeme"]), ("Václavské náměstí", "CZ"))
            self.assertIn("ČÚZK", d["zdroj"])
            self.assertEqual(json.loads(r["content"][0]["text"]), d)
            self.assertIn("varovani", self.nastroj("najdi_adresu", dotaz="Václavské", zeme="CZ,SK")["structuredContent"])
            self.assertTrue(self.nastroj("najdi_adresu", dotaz="Hodžovo", zeme="SK")["isError"])
            server._hledac.close()

    def test_bez_databaze_rekne_co_s_tim(self):
        with mock.patch.object(server, "DB_CESTA", "/neni/ruian.sqlite"):
            r = self.nastroj("najdi_adresu", dotaz="Praha")
        self.assertTrue(r["isError"])
        self.assertIn("ruian_import.py", r["content"][0]["text"])

    def test_kontroly(self):
        d = self.nastroj("zkontroluj_udaje", email="jan@gamil.cz", telefon="777123456", ucet="19-2000145399/0800",
                         jmeno="jan novák", stat="Holandsko", dic="CZ00006947")["structuredContent"]
        self.assertEqual(set(d), {"email", "telefon", "ucet", "jmeno", "stat", "dic"})
        self.assertEqual(d["email"]["navrh"], "jan@gmail.com")
        self.assertEqual(d["telefon"]["format"], "+420 777 123 456")
        self.assertTrue(d["ucet"]["ok"] and d["stat"]["ok"] and d["dic"]["ok"])
        self.assertTrue(self.nastroj("zkontroluj_udaje")["isError"])
        self.assertTrue(self.nastroj("zkontroluj_udaje", zeme="SK")["isError"])

    def test_vies_jen_na_vyzadani(self):
        with mock.patch.object(mcp_server.dic, "kontrola_dic", return_value={"ok": True}) as k:
            self.nastroj("zkontroluj_udaje", dic="CZ00006947")
            self.assertFalse(k.call_args.kwargs["overit_vies"])
            self.nastroj("zkontroluj_udaje", dic="CZ00006947", overit_vies=True)
            self.assertTrue(k.call_args.kwargs["overit_vies"])

    def test_iban_a_ciselniky(self):
        d = self.nastroj("ucet_na_iban", ucet="19-2000145399/0800")["structuredContent"]
        self.assertEqual(d["iban"].replace(" ", ""), "CZ6508000000192000145399")
        for ciselnik, dotaz in [("banky", "fio"), ("zeme", "holandsko"), ("datovky", "soud brno"), ("nace", "programování"),
                                ("krestni_jmena", "tom"), ("prijmeni", "nov")]:
            with self.subTest(ciselnik):
                self.assertTrue(self.nastroj("hledej_v_ciselniku", ciselnik=ciselnik, dotaz=dotaz)["structuredContent"]["polozky"])

    def test_chybne_argumenty(self):
        for a in ({}, {"dotaz": 5}, {"dotaz": "x" * 500}, {"dotaz": "Praha", "zeme": "DE"}, {"dotaz": "Praha", "navic": "1"}):
            with self.subTest(a):
                self.assertTrue(self.nastroj("najdi_adresu", **a)["isError"])
        self.assertTrue(self.nastroj("zkontroluj_udaje", dic="CZ00006947", overit_vies="ano")["isError"])

    def test_rodne_cislo_neprojde(self):
        with mock.patch.object(mcp_server.dic, "kontrola_dic") as k:
            for h in ("7001011234", "700101/1234"):
                r = self.nastroj("zkontroluj_udaje", dic=h)
                self.assertTrue(r["isError"], h)
                self.assertNotIn("1234", json.dumps(r))
            k.assert_not_called()
        # S předponou CZ je to DIČ živnostníka: zkontroluje se, ale do VIES neodejde.
        with mock.patch.object(mcp_server.dic.Vies, "_posli") as vies:
            for h in ("CZ7001011234", "cz 700101/1234", "CZ700101123"):
                d = self.nastroj("zkontroluj_udaje", dic=h, overit_vies=True)["structuredContent"]["dic"]
                self.assertTrue(d["ok"] and d["fyzicka_osoba"], h)
                self.assertIsNone(d["vies"])
            vies.assert_not_called()
        with mock.patch.object(server.ARES, "hledej", return_value=[dict(FIRMA)]) as h:
            self.assertTrue(self.nastroj("najdi_firmu", dotaz="700101/1234")["isError"])
            h.assert_not_called()
            d = self.nastroj("najdi_firmu", dotaz="Jan Smyšlený")["structuredContent"]
        self.assertEqual(d["firmy"][0]["dic"], "CZ7001011234")
        self.assertNotIn("dic_skryto", d["firmy"][0])

    def test_firma_a_vypadek(self):
        with mock.patch.object(server.ARES, "hledej", return_value=[{**FIRMA, "dic": "CZ00006947"}]):
            f = self.nastroj("najdi_firmu", dotaz="00006947")["structuredContent"]["firmy"][0]
        self.assertEqual(f["dic"], "CZ00006947")
        self.assertNotIn("dic_skryto", f)
        with mock.patch.object(server.ARES, "hledej", side_effect=firmy.Nedostupne):
            r = self.nastroj("najdi_firmu", dotaz="00006947")
        self.assertTrue(r["isError"])
        self.assertIn("ARES", r["content"][0]["text"])

    def test_chyba_nevypise_dotaz(self):
        with mock.patch.object(mcp_server.iban, "ucet_na_iban", side_effect=ValueError("tajne")), \
                mock.patch("sys.stderr", io.StringIO()) as chyby:
            r = self.nastroj("ucet_na_iban", ucet="123")
        self.assertTrue(r["isError"])
        self.assertNotIn("tajne", json.dumps(r) + chyby.getvalue())
        self.assertIn("ValueError", chyby.getvalue())


class Proces(unittest.TestCase):
    def test_na_stdout_je_jen_protokol(self):
        """Poškozená databáze vypíše hlášku, ta ale nesmí skončit mezi zprávami. Spouští se z cizí složky."""
        with tempfile.TemporaryDirectory() as slozka:
            db = Path(slozka) / "vadna.sqlite"
            db.write_bytes(b"to neni databaze")
            z = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                 "params": {"_meta": META, "name": "najdi_adresu", "arguments": {"dotaz": "Praha"}}}
            p = subprocess.run([sys.executable, str(KOREN / "mcp_server.py")], input=json.dumps(z).encode() + b"\n",
                               capture_output=True, cwd=slozka, env={**os.environ, "RUIAN_DB": str(db)}, timeout=30)
        self.assertEqual(p.returncode, 0)
        radky = p.stdout.splitlines()
        self.assertEqual(len(radky), 1)
        self.assertTrue(json.loads(radky[0])["result"]["isError"])
        self.assertIn(b"vadna.sqlite", p.stderr)


if __name__ == "__main__":
    unittest.main()
