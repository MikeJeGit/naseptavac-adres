"""Stahování pro importéry: jen z určených serverů přes HTTPS (i po přesměrování), s omezenou velikostí a zápisem naráz."""
from __future__ import annotations

import os
import urllib.parse
import urllib.request
from pathlib import Path


class Odmitnuto(SystemExit):
    """Stahování se zastavilo dřív, než mohlo poškodit hotová data."""


def over_url(url: str, servery: set[str]) -> str:
    casti = urllib.parse.urlsplit(url)
    if casti.scheme != "https" or casti.hostname not in servery or casti.port not in (None, 443) or casti.username:
        raise Odmitnuto(f"Odkaz {url[:200]} nevede na očekávaný server ({', '.join(sorted(servery))}), nic se nestahuje.")
    return url


class HlidanePresmerovani(urllib.request.HTTPRedirectHandler):
    def __init__(self, servery: set[str]):
        self.servery = servery

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        over_url(newurl, self.servery)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def otevri(dotaz: urllib.request.Request, servery: set[str], timeout: int):
    over_url(dotaz.full_url, servery)
    return urllib.request.build_opener(HlidanePresmerovani(servery)).open(dotaz, timeout=timeout)


def precti(odpoved, nejvic: int) -> bytes:
    telo = odpoved.read(nejvic + 1)
    if len(telo) > nejvic:
        raise Odmitnuto(f"Stahovaný soubor má přes {nejvic // 2**20} MB, to nevypadá na očekávaná data.")
    ohlaseno = odpoved.headers.get("Content-Length")
    if ohlaseno and int(ohlaseno) != len(telo):
        raise Odmitnuto(f"Stažení se přerušilo ({len(telo)} z {ohlaseno} bajtů), zkuste to znovu.")
    return telo


def stahni(url: str, servery: set[str], nejvic: int, timeout: int = 60) -> bytes:
    dotaz = urllib.request.Request(url, headers={"User-Agent": "naseptavac-import/1.0"})
    with otevri(dotaz, servery, timeout) as r:
        return precti(r, nejvic)


def zapis(cil: Path, text: str) -> None:
    """Zapíše vedle a přesune na místo až celé, takže přerušený zápis nechá původní soubor v pořádku."""
    cast = cil.with_name(cil.name + ".part")
    try:
        cast.write_text(text, encoding="utf-8", newline="")
        os.replace(cast, cil)
    finally:
        cast.unlink(missing_ok=True)
