"""Záplava adres, souběžný start, výpadek GitHubu a podvržené odkazy v importérech. Vše bez internetu."""
from __future__ import annotations

import gzip
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import data  # noqa: F401  přidá kořen repa do cesty

import banky_czsk_import
import datovky
import datovky_import
import dic
import firmy
import kontrola_verze
import kontroly
import server
import stazeni


class LimitDotazu(unittest.TestCase):
    def test_zaplava_adres_ma_strop_a_nezapomene_aktivni(self):
        limit = server.Limit(3)
        with mock.patch.object(server, "NEJVIC_IP", 100):
            for i in range(1000):
                limit.povoleno(f"10.0.{i // 256}.{i % 256}")
                if i % 50 == 0:
                    limit.povoleno("aktivni")
            self.assertLessEqual(len(limit.okna), 100)
            self.assertFalse(limit.povoleno("aktivni"))


class SoubeznyStart(unittest.TestCase):
    def test_prvni_dotaz_z_vice_vlaken_nezdvoji_zaznamy(self):
        stav = {"_ZAZNAMY": None, "_PODLE_ID": {}, "_PODLE_ICO": {}, "_ZAZNAMY_SK": None, "_PODLE_ID_SK": {}, "_PODLE_ICO_SK": {}}
        with mock.patch.multiple(datovky, **stav):
            brana = threading.Barrier(8)

            def prace():
                brana.wait()
                datovky._nacti()
                datovky._nacti_sk()

            vlakna = [threading.Thread(target=prace) for _ in range(8)]
            for v in vlakna:
                v.start()
            for v in vlakna:
                v.join()
            for podle_ico in (datovky._PODLE_ICO, datovky._PODLE_ICO_SK):
                self.assertTrue(podle_ico)
                for seznam in podle_ico.values():
                    self.assertEqual(len(seznam), len({x["id"] for x in seznam}))


class VypadekGitHubu(unittest.TestCase):
    def test_vypadek_nezapomene_nalezenou_verzi(self):
        odkaz = "https://github.com/MikeJeGit/naseptavac-adres/releases/tag/v9.9.9"
        with tempfile.TemporaryDirectory() as d:
            cache = Path(d) / "stav.json"
            cache.write_text(json.dumps({"checked_at": 0, "etag": '"x"', "latest_version": "9.9.9", "url": odkaz}), encoding="utf-8")
            k = kontrola_verze.KontrolaVerze(verze="0.1.0", povoleno=True, cache_cesta=cache, api_url="http://127.0.0.1:9/")
            with mock.patch.dict("os.environ", {"KONTROLA_VERZE": "1"}):
                self.assertEqual(k.zkontroluj(vynutit=True).nova, "9.9.9")
            self.assertEqual(json.loads(cache.read_text(encoding="utf-8"))["latest_version"], "9.9.9")
            self.assertEqual([p.name for p in Path(d).iterdir()], ["stav.json"])


class Importery(unittest.TestCase):
    def test_podvrzeny_odkaz_na_strance_nbs_se_nestahuje(self):
        for href in ("http://nbs.sk/x.csv", "https://example.com/x.csv", "file:///etc/passwd"):
            stranka = f'<a href="{href}">prevodník csv</a>'.encode()
            with self.subTest(href), mock.patch.object(stazeni, "stahni", return_value=stranka):
                url = banky_czsk_import._najdi_nbs_csv_url()
            with self.subTest(href), self.assertRaises(stazeni.Odmitnuto):
                stazeni.over_url(url, banky_czsk_import.SERVERY)

    def test_relativni_odkaz_nbs(self):
        stranka = '<a href="/dokument/1/?a=1&amp;b=2">prevodník csv</a>'.encode()
        with mock.patch.object(stazeni, "stahni", return_value=stranka):
            self.assertEqual(banky_czsk_import._najdi_nbs_csv_url(), "https://nbs.sk/dokument/1/?a=1&b=2")

    def test_gzip_bomba_se_nerozbali(self):
        with mock.patch.object(datovky_import, "NEJVIC", 1000), \
                mock.patch.object(stazeni, "stahni", return_value=gzip.compress(b"0" * 100_000)), \
                self.assertRaises(stazeni.Odmitnuto):
            datovky_import.nacti_ovm()


class JenBezneCislice(unittest.TestCase):
    def test_arabske_cislice_nejsou_ico_dic_ani_ucet(self):
        def arabsky(t):
            return "".join(chr(0x660 + int(c)) if c.isdigit() else c for c in t)

        self.assertFalse(firmy.platne_ico(arabsky("27082440")))
        self.assertFalse(dic.kontrola_dic_tvar("CZ" + arabsky("27082440"))["ok"])
        self.assertFalse(kontroly.kontrola_uctu(arabsky("19-2000145399/0800"))["ok"])


if __name__ == "__main__":
    unittest.main()
