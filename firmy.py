"""Firmy podle IČO nebo názvu z českého registru ARES (MF ČR) a slovenského RPO (ŠÚ SR, CC BY 4.0).

Podmínky ARES: nejvýš 500 dotazů za minutu, neposílat opakovaně stejné ani chybné dotazy, málo souběžných dotazů.
https://mf.gov.cz/cs/ministerstvo/informacni-systemy/ares
Slovenský RPO: https://api.statistics.sk/rpo/v1/search (Register právnických osôb, Štatistický úrad SR, CC BY 4.0).
Proto: IČO se nejdřív ověří kontrolní číslicí, odpovědi se drží den v paměti a ven jde vždy jen jeden dotaz.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict, deque

from hledani import psc_fmt
from texty import bez_diakritiky

URL = os.environ.get("ARES_URL", "https://ares.gov.cz/ekonomicke-subjekty-v-be/rest/ekonomicke-subjekty")
ZAPNUTO = os.environ.get("ARES", "1") == "1"
ZA_MINUTU = min(int(os.environ.get("ARES_ZA_MINUTU", "120")), 450)
RPO_URL = os.environ.get("RPO_URL", "https://api.statistics.sk/rpo/v1/search")
RPO_ZAPNUTO = os.environ.get("RPO", "1") == "1"
RPO_ZA_MINUTU = min(int(os.environ.get("RPO_ZA_MINUTU", "60")), 200)
ODPOVED_MAX = 10 * 2**20
PLATNOST = 24 * 3600
KOLIK = 7


class Nedostupne(Exception):
    """ARES neodpověděl nebo je vyčerpaný vlastní limit dotazů."""


def platne_ico(ico: str) -> bool:
    if not re.fullmatch(r"[0-9]{8}", ico) or ico == "00000000":
        return False
    zbytek = sum(int(c) * v for c, v in zip(ico, range(8, 1, -1))) % 11
    return int(ico[7]) == (11 - zbytek) % 10


_MESICE_RC = {m + navic for m in range(1, 13) for navic in (0, 20, 50, 70)}


def obsahuje_rodne_cislo(text: str) -> bool:
    """Může být kdekoli v textu rodné číslo? Takový dotaz nejde ven. Snese jakékoli oddělovače i jiné znaky pro číslice.

    Devět nebo deset číslic vcelku odmítne vždy, rozdělené jen když dávají datum narození (měsíc může mít +20, +50 nebo +70).
    """
    text = "".join(str(unicodedata.decimal(z)) if z.isdecimal() else z
                   for z in unicodedata.normalize("NFKC", text) if unicodedata.category(z) != "Cf")
    useky = list(re.finditer(r"[0-9]+", text))
    for i, prvni in enumerate(useky):
        cislice, konec, minule = "", prvni.start(), 0
        for u in useky[i:]:
            mezera = text[konec:u.start()]
            if len(mezera) > 5 or any(z.isalpha() for z in mezera) or platne_ico(u[0]) or len(cislice + u[0]) > 10:
                break
            if mezera == ", " and 3 <= minule <= 5:  # výčet čísel domů nebo PSČ za adresou
                break
            cislice, konec, minule = cislice + u[0], u.end(), len(u[0])
            if len(cislice) >= 9 and (u is prvni or (int(cislice[2:4]) in _MESICE_RC and 1 <= int(cislice[4:6]) <= 31)):
                return True
    return False


class Ares:
    def __init__(self):
        self._pamet: OrderedDict[str, tuple[float, list[dict]]] = OrderedDict()
        self._casy: deque[float] = deque()
        self._zamek = threading.Lock()   # paměť
        self._fronta = threading.Lock()  # ven jde vždy jen jeden dotaz

    def _z_pameti(self, klic: str) -> list[dict] | None:
        with self._zamek:
            z = self._pamet.get(klic)
            return z[1] if z and time.time() - z[0] < PLATNOST else None

    def _posli(self, cesta: str, telo: dict | None) -> dict | None:
        ted = time.monotonic()
        while self._casy and ted - self._casy[0] > 60:
            self._casy.popleft()
        if len(self._casy) >= ZA_MINUTU:
            raise Nedostupne
        self._casy.append(ted)
        dotaz = urllib.request.Request(URL + cesta, json.dumps(telo).encode() if telo else None,
                                       {"Content-Type": "application/json", "Accept": "application/json"})
        try:
            with urllib.request.urlopen(dotaz, timeout=4) as r:
                return json.loads(r.read(ODPOVED_MAX))  # useknutá odpověď není platný JSON a skončí jako nedostupná
        except urllib.error.HTTPError as e:
            if e.code in (400, 404):  # nenalezeno, nebo moc obecný název (přes 1 000 firem)
                return None
            raise Nedostupne from e
        except (OSError, ValueError) as e:
            raise Nedostupne from e

    def hledej(self, dotaz: str) -> list[dict]:
        dotaz = " ".join(dotaz.split())
        cislice = re.sub(r"\s", "", dotaz)
        podle_ico = bool(re.fullmatch(r"[0-9]{6,8}", cislice))
        klic = cislice.zfill(8) if podle_ico else dotaz.lower()
        if not ZAPNUTO or (podle_ico and not platne_ico(klic)) or len(klic) < 3:
            return []
        if (z := self._z_pameti(klic)) is not None:
            return z
        if not self._fronta.acquire(timeout=5):
            raise Nedostupne
        try:
            if (z := self._z_pameti(klic)) is not None:  # mezitím se na totéž zeptal někdo jiný
                return z
            if podle_ico:
                r = self._posli("/" + klic, None)
                nalez = [r] if r else []
            else:
                r = self._posli("/vyhledat", {"obchodniJmeno": dotaz, "pocet": 20, "start": 0})
                nalez = (r or {}).get("ekonomickeSubjekty", [])
        finally:
            self._fronta.release()
        firmy = [firma(x) for x in nalez if x.get("ico")]
        # činné firmy první, pak ty, jejichž název dotazem přímo začíná
        firmy.sort(key=lambda f: (not f["aktivni"], not f["nazev"].lower().startswith(klic), len(f["nazev"])))
        with self._zamek:
            self._pamet[klic] = (time.time(), firmy[:KOLIK])
            self._pamet.move_to_end(klic)
            while len(self._pamet) > 5000:
                self._pamet.popitem(last=False)
        return firmy[:KOLIK]


def firma(x: dict) -> dict:
    s = x.get("sidlo") or {}
    cp, co = str(s.get("cisloDomovni") or ""), f"{s.get('cisloOrientacni') or ''}{s.get('cisloOrientacniPismeno') or ''}"
    ulice, cast, obec = s.get("nazevUlice") or "", s.get("nazevCastiObce") or "", s.get("nazevObce") or ""
    mesto = s.get("nazevMestskehoObvodu") or obec
    psc = str(s.get("psc") or "")
    cislo = f"{cp}/{co}" if cp and co else cp or co
    if cislo and obec:
        radek = f"{ulice or cast or obec} {cislo}"
        cast_obce = cast if ulice and cast != obec else ""
        text = ", ".join(t for t in (radek, cast_obce, f"{psc_fmt(psc)} {mesto}".strip()) if t)
    else:  # zahraniční nebo neúplné sídlo
        radek, cast_obce, text = "", "", s.get("textovaAdresa") or ""
    nazev = " ".join((x.get("obchodniJmeno") or "").split())
    return {
        "ico": x["ico"], "dic": x.get("dic") or "", "nazev": nazev, "aktivni": not x.get("datumZaniku"),
        "adresa": {"kod": s.get("kodAdresnihoMista"), "radek": radek, "castObce": cast_obce, "obec": mesto, "psc": psc,
                   "ulice": ulice, "castPlna": cast, "cp": cp, "co": co, "text": text},
        "text": f"{nazev} (IČO {x['ico']}), {mesto}" if mesto else f"{nazev} (IČO {x['ico']})",
    }


def _aktualni_polozka(seznam: list[dict]) -> dict | None:
    if not seznam:
        return None
    for x in reversed(seznam):
        if not x.get("validTo"):
            return x
    return seznam[-1]


def firma_rpo(x: dict) -> dict | None:
    """Převede záznam ze slovenského RPO (api.statistics.sk) na stejný tvar jako ARES s `zeme='SK'`."""
    id_zaznam = _aktualni_polozka(x.get("identifiers") or [])
    ico = re.sub(r"\s", "", str((id_zaznam or {}).get("value") or ""))
    if not ico:
        return None
    if ico.isdigit():
        ico = ico.zfill(8)
    jmeno_zaznam = _aktualni_polozka(x.get("fullNames") or [])
    nazev = " ".join(str((jmeno_zaznam or {}).get("value") or "").split())
    if not nazev:
        return None
    addr = _aktualni_polozka(x.get("addresses") or []) or {}
    ulice = " ".join(str(addr.get("street") or "").split())
    reg = addr.get("regNumber")
    cp = str(reg) if reg not in (None, "", 0, "0") else ""
    co = " ".join(str(addr.get("buildingNumber") or "").split())
    obec_obj = addr.get("municipality")
    obec = " ".join(str(obec_obj.get("value") if isinstance(obec_obj, dict) else (obec_obj or "")).split())
    psc_list = addr.get("postalCodes") or []
    psc = re.sub(r"\s", "", str(psc_list[0])) if psc_list else ""
    cislo = f"{cp}/{co}" if cp and co else cp or co
    if cislo and obec:
        radek = f"{ulice or obec} {cislo}"
        text = ", ".join(t for t in (radek, f"{psc_fmt(psc)} {obec}".strip()) if t)
    else:
        radek = f"{ulice} {cislo}".strip()
        text = " ".join(str(addr.get("formatedAddress") or "").split()) or ", ".join(
            t for t in (radek, f"{psc_fmt(psc)} {obec}".strip()) if t
        )
    return {
        "ico": ico,
        "dic": "",
        "nazev": nazev,
        "aktivni": not x.get("termination"),
        "zeme": "SK",
        "adresa": {
            "kod": None, "radek": radek, "castObce": "", "obec": obec, "psc": psc,
            "ulice": ulice, "castPlna": "", "cp": cp, "co": co, "text": text, "zeme": "SK",
        },
        "text": f"{nazev} (IČO {ico}), {obec}" if obec else f"{nazev} (IČO {ico})",
    }


class _BezPresmerovani(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # rejstřík nikam nepřesměrovává, hledaný název tedy nepošleme jinam


class Rpo:
    """Klient pro oficiální slovenský Register právnických osôb (Štatistický úrad SR, CC BY 4.0)."""

    def __init__(self):
        self._pamet: OrderedDict[str, tuple[float, list[dict]]] = OrderedDict()
        self._casy: deque[float] = deque()
        self._zamek = threading.Lock()
        self._fronta = threading.Lock()

    def _z_pameti(self, klic: str) -> list[dict] | None:
        with self._zamek:
            z = self._pamet.get(klic)
            return z[1] if z and time.time() - z[0] < PLATNOST else None

    def _posli(self, parametry: dict[str, str]) -> dict | None:
        ted = time.monotonic()
        while self._casy and ted - self._casy[0] > 60:
            self._casy.popleft()
        if len(self._casy) >= RPO_ZA_MINUTU:
            raise Nedostupne
        self._casy.append(ted)
        url = RPO_URL + "?" + urllib.parse.urlencode(parametry)
        dotaz = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "naseptavac/1.0"})
        try:
            with urllib.request.build_opener(_BezPresmerovani).open(dotaz, timeout=6) as r:
                return json.loads(r.read(ODPOVED_MAX))  # useknutá odpověď není platný JSON a skončí jako nedostupná
        except urllib.error.HTTPError as e:
            if e.code in (400, 404):
                return None
            raise Nedostupne from e
        except (OSError, ValueError) as e:
            raise Nedostupne from e

    def hledej(self, dotaz: str) -> list[dict]:
        dotaz = " ".join(dotaz.split())
        cislice = re.sub(r"\s", "", dotaz)
        podle_ico = bool(re.fullmatch(r"[0-9]{6,8}", cislice))
        klic = cislice.zfill(8) if podle_ico else dotaz.lower()
        if not RPO_ZAPNUTO or (podle_ico and not platne_ico(klic)) or len(klic) < 3:
            return []
        if (z := self._z_pameti(klic)) is not None:
            return z
        if not self._fronta.acquire(timeout=6):
            raise Nedostupne
        try:
            if (z := self._z_pameti(klic)) is not None:
                return z
            parametry = {"identifier": klic} if podle_ico else {"fullName": dotaz}
            r = self._posli(parametry)
            nalez = (r or {}).get("results") or []
        finally:
            self._fronta.release()
        q_norm = bez_diakritiky(klic)
        vysledek = [f for x in nalez if (f := firma_rpo(x)) is not None]
        vysledek.sort(key=lambda f: (
            not f["aktivni"],
            q_norm not in bez_diakritiky(f["nazev"]),
            not bez_diakritiky(f["nazev"]).startswith(q_norm),
            len(f["nazev"]),
        ))
        vysledek = vysledek[:KOLIK]
        with self._zamek:
            self._pamet[klic] = (time.time(), vysledek)
            self._pamet.move_to_end(klic)
            while len(self._pamet) > 5000:
                self._pamet.popitem(last=False)
        return vysledek


def hledej_firmy(dotaz: str, zeme: tuple[str, ...] = ("CZ",), ares: Ares | None = None, rpo: Rpo | None = None) -> list[dict]:
    """Hledá firmy v CZ (ARES), SK (RPO) nebo v obou registrech současně. Rodné číslo do registrů nepošle."""
    if obsahuje_rodne_cislo(dotaz):
        return []
    if zeme == ("CZ",):
        return ares.hledej(dotaz) if ares else []
    if zeme == ("SK",):
        return rpo.hledej(dotaz) if rpo else []

    vysledky: list[dict] = []
    chyby = 0
    zdroje = 0
    if "CZ" in zeme and ares is not None:
        zdroje += 1
        try:
            for f in ares.hledej(dotaz):
                vysledky.append({**f, "zeme": "CZ"})
        except Nedostupne:
            chyby += 1
    if "SK" in zeme and rpo is not None:
        zdroje += 1
        try:
            vysledky.extend(rpo.hledej(dotaz))
        except Nedostupne:
            chyby += 1
    if zdroje and chyby == zdroje:
        raise Nedostupne
    q_norm = bez_diakritiky(" ".join(dotaz.split()))
    vysledky.sort(key=lambda f: (
        not f["aktivni"],
        not bez_diakritiky(f["nazev"]).startswith(q_norm),
        len(f["nazev"]),
    ))
    return vysledky[:KOLIK]
