from __future__ import annotations

import json
import os
import pathlib
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

import kontrola_verze
import server

KOREN = pathlib.Path(__file__).resolve().parent.parent


class _FalesnyGitHub:
    def __init__(self) -> None:
        self.pozadavky: list[dict[str, str]] = []
        self.odpoved: tuple[int, dict[str, str], bytes] = (404, {}, b'{"message":"Not Found"}')
        self.zpozdeni = 0.0
        self.etag_k_shode: str | None = None
        parent = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                hlavicky = {k.lower(): v for k, v in self.headers.items()}
                parent.pozadavky.append({"path": self.path, **hlavicky})
                if parent.zpozdeni > 0:
                    time.sleep(parent.zpozdeni)
                if parent.etag_k_shode and hlavicky.get("if-none-match") == parent.etag_k_shode:
                    self.send_response(304)
                    self.send_header("ETag", parent.etag_k_shode)
                    self.end_headers()
                    return
                kod, hdr, telo = parent.odpoved
                self.send_response(kod)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(telo)))
                for k, v in hdr.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(telo)

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.srv.daemon_threads = True
        self.vlakno = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.vlakno.start()
        self.url = f"http://127.0.0.1:{self.srv.server_port}/repos/MikeJeGit/naseptavac-adres/releases/latest"

    def nastav_json(self, data: dict, *, kod: int = 200, etag: str | None = None, extra: dict | None = None) -> None:
        hdr = dict(extra or {})
        if etag:
            hdr["ETag"] = etag
        self.odpoved = (kod, hdr, json.dumps(data).encode("utf-8"))

    def zavri(self) -> None:
        self.srv.shutdown()
        self.srv.server_close()


class TestKontrolaVerze(unittest.TestCase):
    def setUp(self) -> None:
        self.gh = _FalesnyGitHub()
        self.slozka = tempfile.TemporaryDirectory()
        self.cache = pathlib.Path(self.slozka.name) / "cache.json"

    def tearDown(self) -> None:
        self.gh.zavri()
        self.slozka.cleanup()

    def _klient(self, *, verze: str = "0.1.0", timeout: float = 3.0, povoleno: bool | None = True, cas=None):
        return kontrola_verze.KontrolaVerze(
            verze=verze,
            api_url=self.gh.url,
            timeout=timeout,
            povoleno=povoleno,
            cache_cesta=self.cache,
            casovac=cas,
        )

    def test_novejsi_verze_a_hlavicky(self) -> None:
        self.gh.nastav_json(
            {
                "tag_name": "v0.2.0",
                "html_url": "https://github.com/MikeJeGit/naseptavac-adres/releases/tag/v0.2.0",
                "draft": False,
                "prerelease": False,
            },
            etag='"etag-1"',
        )
        v = self._klient(verze="0.1.0").zkontroluj()
        self.assertIsNotNone(v)
        assert v is not None
        self.assertEqual(v.nova, "0.2.0")
        self.assertEqual(v.aktualni, "0.1.0")
        self.assertIn("Vyšla nová verze 0.2.0 (máte 0.1.0)", v.zprava())
        self.assertIn("https://github.com/MikeJeGit/naseptavac-adres/releases/tag/v0.2.0", v.zprava())
        self.assertEqual(len(self.gh.pozadavky), 1)
        self.assertEqual(self.gh.pozadavky[0]["user-agent"], "naseptavac-adres/0.1.0")
        self.assertNotIn("authorization", self.gh.pozadavky[0])

    def test_ciselne_porovnani_0_10_nad_0_9(self) -> None:
        self.gh.nastav_json(
            {
                "tag_name": "v0.10.0",
                "html_url": "https://github.com/MikeJeGit/naseptavac-adres/releases/tag/v0.10.0",
                "draft": False,
                "prerelease": False,
            }
        )
        v = self._klient(verze="0.9.0").zkontroluj()
        self.assertIsNotNone(v)
        assert v is not None
        self.assertEqual(v.nova, "0.10.0")

    def test_stejna_a_starsi_verze(self) -> None:
        self.gh.nastav_json(
            {
                "tag_name": "v0.1.0",
                "html_url": "https://github.com/MikeJeGit/naseptavac-adres/releases/tag/v0.1.0",
                "draft": False,
                "prerelease": False,
            }
        )
        self.assertIsNone(self._klient(verze="0.1.0").zkontroluj())
        self.assertIsNone(self._klient(verze="0.2.0").zkontroluj(vynutit=True))

    def test_predbezna_verze_se_ignoruje(self) -> None:
        for payload in (
            {
                "tag_name": "v0.2.0",
                "html_url": "https://github.com/MikeJeGit/naseptavac-adres/releases/tag/v0.2.0",
                "prerelease": True,
                "draft": False,
            },
            {
                "tag_name": "v0.2.0-rc1",
                "html_url": "https://github.com/MikeJeGit/naseptavac-adres/releases/tag/v0.2.0-rc1",
                "prerelease": False,
                "draft": False,
            },
            {
                "tag_name": "v0.2.0",
                "html_url": "https://github.com/MikeJeGit/naseptavac-adres/releases/tag/v0.2.0",
                "prerelease": False,
                "draft": True,
            },
        ):
            self.gh.nastav_json(payload)
            self.assertIsNone(self._klient().zkontroluj(vynutit=True))

    def test_404_limit_a_pomala_odpoved(self) -> None:
        self.gh.nastav_json({"message": "Not Found"}, kod=404)
        self.assertIsNone(self._klient().zkontroluj())

        self.gh.nastav_json({"message": "API rate limit exceeded"}, kod=403, extra={"X-RateLimit-Remaining": "0"})
        self.assertIsNone(self._klient().zkontroluj(vynutit=True))

        self.gh.odpoved = (200, {}, b"nesmysl-ne-json")
        self.assertIsNone(self._klient().zkontroluj(vynutit=True))

        self.gh.nastav_json(
            {
                "tag_name": "v0.2.0",
                "html_url": "https://github.com/MikeJeGit/naseptavac-adres/releases/tag/v0.2.0",
            }
        )
        self.gh.zpozdeni = 0.6
        t0 = time.monotonic()
        self.assertIsNone(self._klient(timeout=0.15).zkontroluj(vynutit=True))
        self.assertLess(time.monotonic() - t0, 0.5)

    def test_podvrzeny_odkaz_odmitnut(self) -> None:
        for spatny in (
            "https://evil.example/naseptavac-adres/releases/tag/v0.2.0",
            "https://github.com/jiny/naseptavac-adres/releases/tag/v0.2.0",
            "http://github.com/MikeJeGit/naseptavac-adres/releases/tag/v0.2.0",
            "https://github.com/MikeJeGit/naseptavac-adres/releases/../../evil",
            "javascript:alert(1)",
        ):
            self.gh.nastav_json({"tag_name": "v0.2.0", "html_url": spatny, "draft": False, "prerelease": False})
            self.assertIsNone(self._klient().zkontroluj(vynutit=True), msg=spatny)

    def test_vypnuto_nejde_na_sit(self) -> None:
        self.gh.nastav_json(
            {
                "tag_name": "v0.2.0",
                "html_url": "https://github.com/MikeJeGit/naseptavac-adres/releases/tag/v0.2.0",
            }
        )
        self.assertIsNone(self._klient(povoleno=False).zkontroluj())
        self.assertEqual(len(self.gh.pozadavky), 0)

        with mock.patch.dict(os.environ, {"KONTROLA_VERZE": "0"}):
            self.assertIsNone(self._klient(povoleno=True).zkontroluj())
        self.assertEqual(len(self.gh.pozadavky), 0)

    def test_druhe_volani_do_24h_nejde_na_sit_a_etag_304(self) -> None:
        hodiny = [1_700_000_000.0]
        self.gh.nastav_json(
            {
                "tag_name": "v0.2.0",
                "html_url": "https://github.com/MikeJeGit/naseptavac-adres/releases/tag/v0.2.0",
            },
            etag='"v020"',
        )
        klient = self._klient(cas=lambda: hodiny[0])
        v1 = klient.zkontroluj()
        self.assertIsNotNone(v1)
        self.assertEqual(len(self.gh.pozadavky), 1)

        # Do 24 hodin: v paměti i přes novou instanci ze souboru bez sítě
        hodiny[0] += 3600
        v2 = klient.zkontroluj()
        self.assertEqual(v2, v1)
        self.assertEqual(len(self.gh.pozadavky), 1)

        klient2 = self._klient(cas=lambda: hodiny[0])
        self.assertEqual(klient2.zkontroluj(), v1)
        self.assertEqual(len(self.gh.pozadavky), 1)

        # Po 24 hodinách pošle If-None-Match a 304 zachová výsledek
        hodiny[0] += 86401
        self.gh.etag_k_shode = '"v020"'
        v3 = klient2.zkontroluj()
        self.assertEqual(v3, v1)
        self.assertEqual(len(self.gh.pozadavky), 2)
        self.assertEqual(self.gh.pozadavky[1].get("if-none-match"), '"v020"')

    def test_health_bez_podrobnosti_a_widget_bez_kontroly(self) -> None:
        self.gh.nastav_json(
            {
                "tag_name": "v0.2.0",
                "html_url": "https://github.com/MikeJeGit/naseptavac-adres/releases/tag/v0.2.0",
            }
        )
        puvodni = server.VERZE
        klient = self._klient()
        klient.zkontroluj()
        server.VERZE = klient
        srv = ThreadingHTTPServer(("127.0.0.1", 0), server.Obsluha)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(f"http://127.0.0.1:{srv.server_port}/health", timeout=5) as r:
                raw = r.read().decode("utf-8")
                data = json.loads(raw)
            self.assertIs(data["nova_verze"], True)
            self.assertNotIn("0.2.0", raw)
            self.assertNotIn("github.com", raw)
        finally:
            srv.shutdown()
            srv.server_close()
            server.VERZE = puvodni

        widget = (KOREN / "static" / "naseptavac.js").read_text(encoding="utf-8")
        self.assertNotIn("github.com", widget)
        self.assertNotIn("nova_verze", widget)

    def test_pozadi_zapise_oznameni_do_logu(self) -> None:
        self.gh.nastav_json(
            {
                "tag_name": "v0.2.0",
                "html_url": "https://github.com/MikeJeGit/naseptavac-adres/releases/tag/v0.2.0",
            }
        )
        zpravy: list[str] = []
        udalost = threading.Event()

        def zachyt(msg: str) -> None:
            zpravy.append(msg)
            udalost.set()

        klient = self._klient()
        klient.spust_na_pozadi(oznam=zachyt)
        try:
            self.assertTrue(udalost.wait(timeout=3.0))
            self.assertEqual(len(zpravy), 1)
            self.assertIn("Vyšla nová verze 0.2.0 (máte 0.1.0)", zpravy[0])
        finally:
            klient.zastav()


if __name__ == "__main__":
    unittest.main()
