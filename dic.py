"""Kontrola DIČ (CZ, SK a státy EU) podle tvaru a volitelně živé ověření přes EU VIES REST API.

U 9 a 10místného českého DIČ kontroluje pouze číselný tvar, nikoli rodné číslo.
Při výpadku služby VIES vrací `ok: True` (pokud sedí tvar), `vies: None` a `varovani`, takže formulář neblokuje.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from collections import OrderedDict, deque
from pathlib import Path

from hlasky import text_hlasky

_DATA_CESTA = Path(__file__).resolve().parent / "dic_staty.json"
STATY_VIES: dict[str, dict] = json.loads(_DATA_CESTA.read_text(encoding="utf-8")) if _DATA_CESTA.exists() else {}

VIES_URL = os.environ.get("VIES_URL", "https://ec.europa.eu/taxation_customs/vies/rest-api/check-vat-number")
VIES_ZAPNUTO = os.environ.get("VIES", "1") == "1"
VIES_ZA_MINUTU = min(int(os.environ.get("VIES_ZA_MINUTU", "60")), 200)
VIES_TIMEOUT = float(os.environ.get("VIES_TIMEOUT", "6"))
PLATNOST = 24 * 3600


def _platne_cz_ico8(cislice: str) -> bool:
    if len(cislice) != 8 or not cislice.isdigit() or cislice == "00000000":
        return False
    zbytek = sum(int(c) * v for c, v in zip(cislice, range(8, 1, -1))) % 11
    return int(cislice[7]) == (11 - zbytek) % 10


def je_cz_rc_dic(hodnota: str) -> bool:
    """True pro české DIČ o 9 nebo 10 číslicích (obsahuje rodné číslo živnostníka).

    Takové DIČ se ověřuje jen v prohlížeči a nikdy se neposílá do VIES ani neukládá do paměti.
    """
    t = re.sub(r"[\s.-]", "", hodnota).upper()
    return bool(re.fullmatch(r"CZ[0-9]{9,10}", t))


def kontrola_dic_tvar(hodnota: str, jazyk: str = "cs") -> dict:
    """Rychlá lokální kontrola tvaru DIČ (CZ, SK a všechny země EU + XI) bez síťového dotazu."""
    t = re.sub(r"[\s.-]", "", hodnota).upper()
    if not t:
        return {"ok": True}
    if len(t) < 4 or not t[:2].isalpha():
        return {"ok": False, "chyba": text_hlasky("dic_tvar", jazyk)}
    zeme, cislo = t[:2], t[2:]
    # Řecko má v ISO kód GR, ve VIES kód EL
    if zeme == "GR":
        zeme = "EL"
    info = STATY_VIES.get(zeme)
    if not info:
        return {"ok": False, "chyba": text_hlasky("dic_zeme", jazyk, zeme=zeme)}
    if not re.fullmatch(info["vzor"], cislo, re.ASCII):
        return {"ok": False, "chyba": text_hlasky("dic_vzor", jazyk, nazev=info["nazev"], zeme=zeme)}
    if zeme == "CZ" and len(cislo) == 8 and not _platne_cz_ico8(cislo):
        return {"ok": False, "chyba": text_hlasky("dic_cz_ico", jazyk)}
    if zeme == "SK" and int(cislo) % 11 != 0:
        return {"ok": False, "chyba": text_hlasky("dic_sk_11", jazyk)}
    return {"ok": True, "dic": zeme + cislo, "zeme": zeme, "cislo": cislo, "stat": info["nazev"]}


class _BezPresmerovani(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # DIČ nepošleme jinam než do VIES


class Vies:
    """Klient pro EU VIES REST API s pamětí (24 h), limitem dotazů, časovým limitem a bez blokování."""

    def __init__(self) -> None:
        self._pamet: OrderedDict[str, tuple[float, dict]] = OrderedDict()
        self._casy: deque[float] = deque()
        self._zamek = threading.Lock()
        self._fronta = threading.Lock()

    def _z_pameti(self, klic: str) -> dict | None:
        with self._zamek:
            z = self._pamet.get(klic)
            if z and time.time() - z[0] < PLATNOST:
                self._pamet.move_to_end(klic)
                return z[1]
            return None

    def _posli(self, zeme: str, cislo: str) -> dict | None:
        ted = time.monotonic()
        while self._casy and ted - self._casy[0] > 60:
            self._casy.popleft()
        if len(self._casy) >= VIES_ZA_MINUTU:
            return None
        self._casy.append(ted)
        telo = json.dumps({"countryCode": zeme, "vatNumber": cislo}).encode("utf-8")
        dotaz = urllib.request.Request(
            VIES_URL, data=telo,
            headers={"Content-Type": "application/json", "Accept": "application/json", "User-Agent": "naseptavac/1.0"},
        )
        try:
            with urllib.request.build_opener(_BezPresmerovani).open(dotaz, timeout=VIES_TIMEOUT) as r:
                odpoved = json.loads(r.read(2**20))
        except (urllib.error.URLError, OSError, ValueError):
            return None
        if not isinstance(odpoved, dict) or "valid" not in odpoved:
            return None
        if odpoved.get("actionSucceed") is False:
            return None
        return odpoved

    def over(self, zeme: str, cislo: str) -> dict | None:
        if not VIES_ZAPNUTO:
            return None
        if zeme == "CZ" and len(cislo) in (9, 10):
            return None  # rodné číslo živnostníka se nikdy neposílá do VIES ani neukládá do paměti
        klic = zeme + cislo
        if (z := self._z_pameti(klic)) is not None:
            return z
        if not self._fronta.acquire(timeout=4):
            return None
        try:
            if (z := self._z_pameti(klic)) is not None:
                return z
            odpoved = self._posli(zeme, cislo)
        finally:
            self._fronta.release()
        if odpoved is None:
            return None
        nazev = " ".join((odpoved.get("name") or "").split())
        adresa = ", ".join(" ".join(r.split()) for r in (odpoved.get("address") or "").splitlines() if r.strip())
        vysledek = {
            "platne": bool(odpoved.get("valid")),
            "nazev": "" if nazev in ("---", "") else nazev,
            "adresa": "" if adresa in ("---", "") else adresa,
        }
        with self._zamek:
            self._pamet[klic] = (time.time(), vysledek)
            self._pamet.move_to_end(klic)
            while len(self._pamet) > 5000:
                self._pamet.popitem(last=False)
        return vysledek


_VIES = Vies()


def kontrola_dic(hodnota: str, overit_vies: bool = False, klient: Vies | None = None, jazyk: str = "cs") -> dict:
    """Ověří tvar DIČ a při `overit_vies=True` prověří registraci v EU VIES bez blokování při výpadku."""
    zaklad = kontrola_dic_tvar(hodnota, jazyk=jazyk)
    if not zaklad.get("ok") or "dic" not in zaklad or not overit_vies:
        return zaklad
    if je_cz_rc_dic(hodnota):
        return {
            **zaklad, "vies": None, "fyzicka_osoba": True,
            "varovani": text_hlasky("dic_rc_vies", jazyk),
        }
    vies = (klient or _VIES).over(zaklad["zeme"], zaklad["cislo"])
    if vies is None:
        return {**zaklad, "vies": None, "varovani": text_hlasky("dic_vies_vypadek", jazyk)}
    if not vies["platne"]:
        return {
            "ok": False, "dic": zaklad["dic"], "zeme": zaklad["zeme"], "vies": False, "platce_dph": False,
            "chyba": text_hlasky("dic_vies_neplatne", jazyk),
        }
    vysledek = {**zaklad, "vies": True, "platce_dph": True}
    if vies["nazev"]:
        vysledek["nazev"] = vies["nazev"]
    if vies["adresa"]:
        vysledek["adresa"] = vies["adresa"]
    return vysledek
