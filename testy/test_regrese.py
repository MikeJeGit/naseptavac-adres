from __future__ import annotations

import gc
import json
import os
import pathlib
import sqlite3
import tempfile
import threading
import unittest
import urllib.request
import warnings
import zipfile
from http.server import ThreadingHTTPServer
from unittest import mock

import data

import emaily
import hledani
import ruian_import
import server

KOREN = pathlib.Path(__file__).resolve().parent.parent


class RegreseDockerAEmaily(unittest.TestCase):
    def test_dockerfile_kopiruje_jednorazove(self):
        radky = (KOREN / "Dockerfile").read_text(encoding="utf-8").splitlines()
        copy_radky = [r for r in radky if r.strip().upper().startswith("COPY ")]
        self.assertTrue(
            any("jednorazove.txt" in r for r in copy_radky),
            "Dockerfile musí kopírovat jednorazove.txt do obrazu",
        )

    def test_chybejici_jednorazove_neshodi_kontrolu(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.object(emaily, "ZDE", pathlib.Path(td)), mock.patch.object(
            emaily, "prijima_postu", return_value=None
        ):
            emaily._jednorazove.cache_clear()
            try:
                self.assertEqual(emaily.kontrola_emailu("jan@firma.cz"), {"ok": True})
            finally:
                emaily._jednorazove.cache_clear()


class RegreseSqliteSpojeni(unittest.TestCase):
    def test_vice_vlaken_neotevira_nova_spojeni_a_nezanecha_varovani(self):
        with tempfile.TemporaryDirectory() as td:
            db = data.postav(td)
            vysledky = []
            with warnings.catch_warnings(record=True) as zachyceno:
                warnings.simplefilter("always", ResourceWarning)
                with mock.patch.object(hledani.sqlite3, "connect", wraps=sqlite3.connect) as pripoj:
                    h = hledani.Hledac(db)
                    vlakna = [
                        threading.Thread(target=lambda: vysledky.append(h.hledej("Vaclavske nam")))
                        for _ in range(6)
                    ]
                    for v in vlakna:
                        v.start()
                    for v in vlakna:
                        v.join()
                    pocet_spojeni = pripoj.call_count
                    h.close()
                del h
                gc.collect()
            self.assertEqual(len(vysledky), 6)
            self.assertTrue(all(r and r[0]["obec"] == "Praha 1" for r in vysledky))
            self.assertEqual(pocet_spojeni, 1)
            self.assertEqual([w for w in zachyceno if issubclass(w.category, ResourceWarning)], [])

    def test_chybne_schema_zavre_databazi(self):
        with tempfile.TemporaryDirectory() as td:
            cesta = os.path.join(td, "stara.sqlite")
            d = sqlite3.connect(cesta)
            d.executescript("CREATE TABLE meta (klic, hodnota); INSERT INTO meta VALUES ('schema', '1');")
            d.close()
            with warnings.catch_warnings(record=True) as zachyceno:
                warnings.simplefilter("always", ResourceWarning)
                with self.assertRaises(ValueError):
                    hledani.Hledac(cesta)
                gc.collect()
            self.assertEqual([w for w in zachyceno if issubclass(w.category, ResourceWarning)], [])


class RegreseRuianImport(unittest.TestCase):
    def test_stav_dat_i_kdyz_zip_zacina_slozkou(self):
        with tempfile.TemporaryDirectory() as td:
            zip_cesta = os.path.join(td, "vyrez.zip")
            with zipfile.ZipFile(zip_cesta, "w") as z:
                z.writestr("CSV/", b"")
                hlavicka = ";".join(data.HLAVICKA)
                radek = ";".join([
                    "1001", "1", "Praha", "", "Praha 1", "", "Praha 1", "",
                    "Nové Město", "", "Vodičkova", "č.p.", "677", "10", "", "11000", "", "", "",
                ])
                z.writestr("CSV/20261130_OB_1_ADR.csv", (hlavicka + "\r\n" + radek + "\r\n").encode("cp1250"))
            db_cesta = os.path.join(td, "ruian.sqlite")
            ruian_import.postav(db_cesta, zip_cesta, min_adres=1)
            conn = sqlite3.connect(db_cesta)
            try:
                meta = dict(conn.execute("SELECT klic, hodnota FROM meta"))
            finally:
                conn.close()
            self.assertEqual(meta["stav"], "2026-11-30")


class RegreseServerPrazdneParametry(unittest.TestCase):
    def test_kontrola_zachova_prazdne_parametry(self):
        srv = ThreadingHTTPServer(("127.0.0.1", 0), server.Obsluha)
        vlakno = threading.Thread(target=srv.serve_forever, daemon=True)
        vlakno.start()
        try:
            url = f"http://127.0.0.1:{srv.server_port}/api/kontrola?email=&tel=&ucet=&jmeno="
            with urllib.request.urlopen(url, timeout=5) as r:
                odpoved = json.loads(r.read())
            self.assertEqual(
                odpoved,
                {"email": {"ok": True}, "tel": {"ok": True}, "ucet": {"ok": True}, "jmeno": {"ok": True}},
            )
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
