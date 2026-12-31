import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer

from data import postav

import server


class Server(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.slozka = tempfile.TemporaryDirectory()
        server.DB_CESTA = postav(cls.slozka.name)
        server._hledac = None
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), server.Obsluha)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.slozka.cleanup()

    def setUp(self):
        server.LIMIT = server.Limit(1000)
        server.PUVODY = server.povolene_puvody("example.cz, http://localhost:8080")

    def get(self, cesta, hlavicky=None, **q):
        d = urllib.request.Request(self.url + cesta + ("?" + urllib.parse.urlencode(q) if q else ""), headers=hlavicky or {})
        try:
            with urllib.request.urlopen(d, timeout=5) as r:
                return r.status, r.headers, r.read()
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.headers, e.read()

    def test_adresy_a_predpona(self):
        for cesta in ("/api/adresy", "/_naseptavac/api/adresy"):
            kod, h, telo = self.get(cesta, q="Václavské nám")
            self.assertEqual((kod, h["Content-Type"]), (200, "application/json; charset=utf-8"))
            self.assertEqual(json.loads(telo)["adresy"][0]["obec"], "Praha 1")
        self.assertEqual(json.loads(self.get("/api/adresy")[2]), {"adresy": []})

    def test_kontrola(self):
        d = json.loads(self.get("/api/kontrola", email="jan@gamil.cz", tel="777123456", ucet="19-2000145399/0800", jmeno="jan novák")[2])
        self.assertEqual(d["email"]["navrh"], "jan@gmail.com")
        self.assertEqual(d["tel"]["format"], "+420 777 123 456")
        self.assertTrue(d["ucet"]["ok"])
        self.assertEqual(d["jmeno"]["format"], "Jan Novák")
        self.assertEqual(json.loads(self.get("/api/kontrola")[2]), {})

    def test_soubory(self):
        for cesta, typ in [("/", "text/html"), ("/naseptavac.js", "application/javascript"), ("/health", "application/json")]:
            kod, h, telo = self.get(cesta)
            self.assertEqual(kod, 200)
            self.assertTrue(h["Content-Type"].startswith(typ) and telo)
        self.assertEqual(self.get("/../server.py")[0], 404)
        self.assertTrue(json.loads(self.get("/health")[2])["ruian"])

    def test_cors(self):
        for puvod, smi in [("https://example.cz", True), ("https://www.example.cz", True), ("http://localhost:8080", True),
                           ("http://example.cz", False), ("https://zlyexample.cz", False), ("https://example.cz.utok.com", False)]:
            with self.subTest(puvod):
                h = self.get("/health", {"Origin": puvod})[1]
                self.assertEqual(h["Access-Control-Allow-Origin"], puvod if smi else None)
        self.assertIsNone(server.povolene_puvody(""))

    def test_chyba_spojeni_nevypise_adresu_navstevnika(self):
        import contextlib
        import io
        import socket

        srv = server.Sluzba(("127.0.0.1", 0), server.Obsluha)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        vystup = io.StringIO()
        try:
            with contextlib.redirect_stdout(vystup), contextlib.redirect_stderr(vystup):
                # Moc dlouhý řádek a zavřené spojení: odpověď 414 už nemá kam odejít.
                for _ in range(3):
                    s = socket.create_connection(("127.0.0.1", srv.server_port), timeout=5)
                    s.sendall(b"GET /" + b"a" * 200_000 + b" HTTP/1.1\r\n\r\n")
                    s.close()
                kod = urllib.request.urlopen(f"http://127.0.0.1:{srv.server_port}/health", timeout=5).status
                for druh in (BrokenPipeError, ValueError):
                    try:
                        raise druh("q=tajny dotaz")
                    except druh:
                        srv.handle_error(None, ("203.0.113.9", 4321))
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertEqual(kod, 200)
        self.assertNotIn("203.0.113.9", vystup.getvalue())
        self.assertNotIn("127.0.0.1", vystup.getvalue())
        self.assertNotIn("tajny", vystup.getvalue())
        self.assertNotIn("Traceback", vystup.getvalue())
        self.assertIn("chyba spojení: ValueError", vystup.getvalue())

    def test_limit(self):
        server.LIMIT = server.Limit(3)
        # bez proxy se hlavička ignoruje, jinak by si každý vymyslel novou adresu a limit obešel
        kody = [self.get("/api/adresy", {"X-Real-IP": f"10.0.0.{i}"}, q="praha")[0] for i in range(4)]
        self.assertEqual(kody, [200, 200, 200, 429])
        self.assertEqual(self.get("/health")[0], 200)


if __name__ == "__main__":
    unittest.main()
