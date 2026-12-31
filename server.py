#!/usr/bin/env python3
"""Našeptávač: adresy z RÚIAN a kontroly údajů pro české formuláře. HTTP služba jen na standardní knihovně.

GET /api/adresy?q=dlouha 5 praha              až 7 adres
GET /api/firmy?q=27082440                     až 7 firem z ARES podle IČO nebo názvu
GET /api/jmena?q=nov&typ=prijmeni             až 7 křestních jmen nebo příjmení
GET /api/emaily                               seznam známých e-mailových domén pro našeptávání při psaní
GET /api/banky?q=fio                          vyhledání banky v ČR a SR podle kódu, BIC nebo názvu
GET /api/iban?ucet=19-2000145399/0800&zeme=CZ převod domácího účtu ČR/SR na IBAN
GET /api/zeme?q=cesk                          našeptávání zemí světa česky s ISO kódy a předvolbou
GET /api/datovky?q=soud brno                  našeptávání datových schránek orgánů veřejné moci (OVM)
GET /api/nace?q=programovani                  našeptávání oborů ekonomické činnosti CZ-NACE 2025
GET /api/kontrola?email=&tel=&ucet=&jmeno=&domena=&iban=&zeme=&dic=&datovka=&nace=
GET /naseptavac.js                            widget, který se sám napojí na políčka formuláře
GET /health                                   stav služby a dat
GET /                                         ukázkový formulář

Dotazy se neukládají ani nelogují, adresy a telefony jsou osobní údaje. Nastavení je v proměnných prostředí, viz README.

    python3 server.py            spustí službu
    python3 server.py --stahni   když chybí databáze adres, nejdřív ji stáhne a sestaví
"""
from __future__ import annotations

import html
import json
import os
import re
import sqlite3
import sys
import threading
import time
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import datovky
import dic
import emaily
import firmy
import hlasky
import iban
import jmena
import kontrola_verze
import kontroly
import nace
import zeme
from hledani import Hledac, hledej_vice, parsuj_zeme

ZDE = Path(__file__).resolve().parent
DB_CESTA = os.environ.get("RUIAN_DB", str(ZDE / "data" / "ruian.sqlite"))
DB_SK_CESTA = os.environ.get("SK_DB", str(ZDE / "data" / "ra_sk.sqlite"))
HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "3070"))
LIMIT_ZA_MINUTU = int(os.environ.get("LIMIT_ZA_MINUTU", "240"))
DNS_LIMIT_ZA_MINUTU = int(os.environ.get("DNS_LIMIT_ZA_MINUTU", "60"))
# Za reverzní proxy je adresa návštěvníka v hlavičce X-Real-IP. Bez proxy by si ji mohl každý vymyslet a obejít limit.
ZA_PROXY = os.environ.get("ZA_PROXY", "0") == "1"
UVODNI_TEXT = os.environ.get("UVODNI_TEXT", "")  # když je vyplněný, ukáže se na / místo ukázky


def povolene_puvody(nastaveni: str) -> re.Pattern | None:
    """„example.cz, http://localhost:8080“ → které weby smí volat API z prohlížeče. Doména platí i pro subdomény, jen https."""
    vzory = []
    for d in filter(None, (x.strip().rstrip("/") for x in nastaveni.split(","))):
        if d == "*":
            vzory.append(".*")
        elif "://" in d:
            vzory.append(re.escape(d))
        else:
            vzory.append(r"https://([a-z0-9-]+\.)*" + re.escape(d))
    return re.compile("|".join(vzory)) if vzory else None


PUVODY = povolene_puvody(os.environ.get("CORS_DOMENY", ""))

_hledac: Hledac | None = None
_hledac_sk: Hledac | None = None
_zamek_db = threading.Lock()


def hledac() -> Hledac | None:
    """Otevře českou databázi při prvním dotazu. Bez ní služba běží dál a adresy vrací prázdné."""
    global _hledac
    if _hledac is None and os.path.exists(DB_CESTA):
        with _zamek_db:
            if _hledac is None:
                try:
                    _hledac = Hledac(DB_CESTA)
                except (sqlite3.Error, ValueError) as e:
                    print(f"databáze {DB_CESTA}: {e}", flush=True)
    return _hledac


def hledac_sk() -> Hledac | None:
    """Otevře slovenskou databázi při prvním dotazu. Bez ní služba běží dál."""
    global _hledac_sk
    if _hledac_sk is None and os.path.exists(DB_SK_CESTA):
        with _zamek_db:
            if _hledac_sk is None:
                try:
                    _hledac_sk = Hledac(DB_SK_CESTA)
                except (sqlite3.Error, ValueError) as e:
                    print(f"databáze {DB_SK_CESTA}: {e}", flush=True)
    return _hledac_sk


NEJVIC_IP = 50_000  # kolik adres si limit pamatuje


class Limit:
    """Klouzavé okno 60 s na IP adresu, ať si z toho nikdo nestáhne celé RÚIAN dotaz po dotazu."""

    def __init__(self, za_minutu: int):
        self.za_minutu = za_minutu
        self.okna: OrderedDict[str, list[float]] = OrderedDict()  # od nejdéle nečinné adresy
        self.zamek = threading.Lock()

    def povoleno(self, ip: str) -> bool:
        ted = time.monotonic()
        with self.zamek:
            okno = [t for t in self.okna.get(ip, []) if ted - t < 60]
            smi = len(okno) < self.za_minutu
            if smi:
                okno.append(ted)
            self.okna[ip] = okno
            self.okna.move_to_end(ip)
            if len(self.okna) > NEJVIC_IP:  # vždy jen o jednu navíc, takže záplava adres server nezpomalí
                self.okna.popitem(last=False)
            return smi


LIMIT = Limit(LIMIT_ZA_MINUTU)
DNS_LIMIT = Limit(DNS_LIMIT_ZA_MINUTU)
ARES = firmy.Ares()
RPO = firmy.Rpo()
VERZE = kontrola_verze.KontrolaVerze()


class Obsluha(BaseHTTPRequestHandler):
    server_version = "naseptavac"
    sys_version = ""
    timeout = 30

    def log_message(self, *args):  # žádné logování dotazů
        pass

    def klient_ip(self) -> str:
        return (ZA_PROXY and self.headers.get("X-Real-IP", "").strip()) or self.client_address[0]

    def posli(self, kod: int, telo: bytes, typ: str, cache: str = "no-store", extra: dict | None = None):
        self.send_response(kod)
        self.send_header("Content-Type", typ)
        self.send_header("Content-Length", str(len(telo)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        if PUVODY:
            self.send_header("Vary", "Origin")
            puvod = self.headers.get("Origin", "")
            if puvod and PUVODY.fullmatch(puvod):
                self.send_header("Access-Control-Allow-Origin", puvod)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(telo)

    def json(self, kod: int, data, cache: str = "no-store"):
        self.posli(kod, json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8", cache)

    def uvod(self):
        if UVODNI_TEXT:
            telo = ('<!doctype html><html lang="cs"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,'
                    'initial-scale=1"><meta name="robots" content="noindex"><title>Našeptávač</title></head><body style="margin:0;'
                    "min-height:100vh;display:flex;align-items:center;justify-content:center;background:#fff;color:#111;"
                    'font:600 18px/1.5 system-ui,sans-serif;text-align:center;padding:16px">'
                    f"<p>{html.escape(UVODNI_TEXT)}</p></body></html>").encode()
        else:
            telo = (ZDE / "static" / "ukazka.html").read_bytes()
        self.posli(200, telo, "text/html; charset=utf-8", "public, max-age=300")

    def do_OPTIONS(self):
        self.posli(204, b"", "text/plain", extra={"Access-Control-Allow-Methods": "GET", "Access-Control-Max-Age": "86400"})

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        u = urlparse(self.path)
        cesta = u.path
        # Web s přísnou CSP si službu proxuje na vlastní doméně pod /_naseptavac/
        if cesta.startswith("/_naseptavac/"):
            cesta = cesta[len("/_naseptavac"):]
        q = parse_qs(u.query, keep_blank_values=True)
        try:
            if cesta == "/":
                return self.uvod()
            if cesta == "/health":
                h = hledac()
                h_sk = hledac_sk()
                return self.json(200, {
                    "ok": True, "ruian": h is not None, "ra_sk": h_sk is not None,
                    "telefony": getattr(kontroly.phonenumbers, "__version__", None),
                    "adres": int(h.meta["adres"]) if h else 0, "stav_dat": h.meta["stav"] if h else None,
                    "adres_sk": int(h_sk.meta["adres"]) if h_sk else 0, "stav_dat_sk": h_sk.meta["stav"] if h_sk else None,
                    "zdroj": "RÚIAN, ČÚZK, CC BY 4.0", "zdroj_sk": "Register adries, MV SR, CC0 1.0",
                    "nova_verze": VERZE.je_nova_verze()})
            if cesta == "/naseptavac.js":
                telo = (ZDE / "static" / "naseptavac.js").read_bytes()
                return self.posli(200, telo, "application/javascript; charset=utf-8", "public, max-age=300")
            jazyk_q = q.get("jazyk", q.get("lang", [""]))[0][:8]
            zeme_q = q.get("zeme", q.get("krajina", q.get("rezim", [""])))[0][:16]
            zeme_t = parsuj_zeme(zeme_q)
            jazyk = hlasky.norm_jazyk(jazyk_q, zeme_t)
            if cesta.startswith("/api/") and not LIMIT.povoleno(self.klient_ip()):
                return self.json(429, {"chyba": hlasky.text_hlasky("prilis_dotazu", jazyk)})
            if cesta == "/api/adresy":
                mapa = {}
                if "CZ" in zeme_t:
                    mapa["CZ"] = hledac()
                if "SK" in zeme_t:
                    mapa["SK"] = hledac_sk()
                return self.json(200, {"adresy": hledej_vice(mapa, q.get("q", [""])[0][:120], zeme=zeme_t, vzdy_zeme=True)}, "private, max-age=300")
            if cesta == "/api/emaily":
                return self.json(200, {"domeny": emaily.naseptavac_domeny("SK" if zeme_t == ("SK",) else "CZ")}, "public, max-age=3600")
            if cesta == "/api/jmena":
                typ = q.get("typ", [""])[0][:16]
                return self.json(200, {"jmena": jmena.hledej_jmena(q.get("q", [""])[0][:80], typ, zeme=zeme_t)}, "private, max-age=300")
            if cesta == "/api/banky":
                z_raw = q.get("zeme", [""])[0][:16].strip().upper()
                zeme_kod = z_raw if z_raw in ("CZ", "SK") else None
                return self.json(200, {"banky": iban.najdi_banku(q.get("q", [""])[0][:80], zeme_kod)}, "public, max-age=3600")
            if cesta == "/api/iban":
                zeme_kod = q.get("zeme", ["CZ"])[0][:4] or "CZ"
                j_iban = hlasky.norm_jazyk(jazyk_q, parsuj_zeme(zeme_kod))
                return self.json(200, iban.ucet_na_iban(q.get("ucet", [""])[0][:40], zeme_kod, jazyk=j_iban))
            if cesta == "/api/zeme":
                return self.json(200, {"zeme": zeme.hledej_zemi(q.get("q", [""])[0][:80], jazyk=jazyk, i_slovensky="SK" in zeme_t)}, "public, max-age=3600")
            if cesta == "/api/datovky":
                return self.json(200, {"datovky": datovky.hledej_datovku(q.get("q", [""])[0][:120], zeme=zeme_t)}, "public, max-age=3600")
            if cesta == "/api/nace":
                return self.json(200, {"nace": nace.hledej_nace(q.get("q", [""])[0][:120], zeme=zeme_t, jazyk=jazyk)}, "public, max-age=3600")
            if cesta == "/api/kontrola":
                krajina_q = q.get("krajina", q.get("rezim", q.get("stat", [""])))[0][:16]
                zeme_k = parsuj_zeme(krajina_q, vychozi=("SK",) if jazyk_q.lower().startswith("sk") else ("CZ",))
                jazyk_k = hlasky.norm_jazyk(jazyk_q, zeme_k)
                vysledek = {}
                ip = self.klient_ip()
                dns_vycerpan = False

                def povoleno_dns() -> bool:
                    nonlocal dns_vycerpan
                    if DNS_LIMIT.povoleno(ip):
                        return True
                    dns_vycerpan = True
                    return False

                if "email" in q:
                    vysledek["email"] = emaily.kontrola_emailu_api(q["email"][0][:200], povoleno_dns=povoleno_dns, jazyk=jazyk_k)
                if "domena" in q:
                    vysledek["domena"] = emaily.kontrola_domeny(q["domena"][0][:255], povoleno_dns=povoleno_dns, jazyk=jazyk_k)
                    if dns_vycerpan and set(q.keys()) - {"krajina", "rezim", "stat", "jazyk", "lang"} == {"domena"}:
                        return self.json(429, {"chyba": hlasky.text_hlasky("prilis_dns", jazyk_k)})
                if "tel" in q:
                    vysledek["tel"] = kontroly.kontrola_telefonu(q["tel"][0][:40], zeme=zeme_k, jazyk=jazyk_k)
                if "ucet" in q:
                    vysledek["ucet"] = kontroly.kontrola_uctu(q["ucet"][0][:40], zeme=zeme_k, jazyk=jazyk_k)
                if "jmeno" in q:
                    vysledek["jmeno"] = jmena.kontrola_jmena(q["jmeno"][0][:120], zeme=zeme_k, jazyk=jazyk_k)
                if "iban" in q:
                    vysledek["iban"] = iban.kontrola_iban(q["iban"][0][:40], jazyk=jazyk_k)
                if "zeme" in q:
                    vysledek["zeme"] = zeme.kontrola_zeme_api(q["zeme"][0][:80], jazyk=jazyk_k, i_slovensky="SK" in zeme_k)
                if "dic" in q:
                    overit_vies = q.get("vies", ["0"])[0] == "1"
                    vysledek["dic"] = dic.kontrola_dic(q["dic"][0][:24], overit_vies=overit_vies, jazyk=jazyk_k)
                if "datovka" in q:
                    vysledek["datovka"] = datovky.kontrola_id_ds(q["datovka"][0][:60], zeme=zeme_k, jazyk=jazyk_k)
                if "nace" in q:
                    vysledek["nace"] = nace.kontrola_nace(q["nace"][0][:20], zeme=zeme_k, jazyk=jazyk_k)
                return self.json(200, vysledek)
            if cesta == "/api/firmy":
                try:
                    return self.json(200, {"firmy": firmy.hledej_firmy(q.get("q", [""])[0][:120], zeme=zeme_t, ares=ARES, rpo=RPO)}, "private, max-age=3600")
                except firmy.Nedostupne:
                    klic = "firmy_nedostupne_sk" if zeme_t == ("SK",) else ("firmy_nedostupne_oba" if len(zeme_t) > 1 else "firmy_nedostupne_cz")
                    return self.json(503, {"chyba": hlasky.text_hlasky(klic, jazyk)})
            return self.json(404, {"chyba": hlasky.text_hlasky("nenalezeno", jazyk)})
        except (BrokenPipeError, ConnectionResetError):
            pass  # prohlížeč dotaz zrušil, protože uživatel píše dál
        except Exception as e:  # noqa: BLE001
            print(f"chyba {cesta}: {type(e).__name__}", flush=True)  # bez textu výjimky, mohl by v něm být dotaz
            return self.json(500, {"chyba": "interní chyba"})


class Sluzba(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        """Standardní knihovna by vypsala celý výpis chyby i s adresou návštěvníka. Stačí druh chyby."""
        druh = sys.exc_info()[0]
        if druh is not None and not issubclass(druh, (ConnectionError, TimeoutError)):
            print(f"chyba spojení: {druh.__name__}", flush=True)


def main():
    if ("--stahni" in sys.argv[1:] or "--stahni-vse" in sys.argv[1:]) and not os.path.exists(DB_CESTA):
        import ruian_import
        ruian_import.main(DB_CESTA)
    if (
        "--stahni-sk" in sys.argv[1:]
        or "--stahni-vse" in sys.argv[1:]
        or os.environ.get("STAHNI_SK", "0") == "1"
    ) and not os.path.exists(DB_SK_CESTA):
        import sk_adresy_import
        sk_adresy_import.main(DB_SK_CESTA)
    srv = Sluzba((HOST, PORT), Obsluha)
    h = hledac()
    h_sk = hledac_sk()
    stav_cz = f"CZ {h.meta['adres']} adres k {h.meta['stav']}" if h else f"BEZ CZ ADRES ({DB_CESTA})"
    stav_sk = f", SK {h_sk.meta['adres']} adres k {h_sk.meta['stav']}" if h_sk else ""
    print(f"našeptávač běží na http://{HOST}:{srv.server_port}, {stav_cz}{stav_sk}", flush=True)
    VERZE.spust_na_pozadi(cache_cesta=Path(DB_CESTA).parent / ".kontrola_verze.json")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        VERZE.zastav()
        srv.server_close()
        if _hledac is not None:
            _hledac.close()
        if _hledac_sk is not None:
            _hledac_sk.close()


if __name__ == "__main__":
    main()
