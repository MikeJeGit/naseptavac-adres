"""Obory ekonomické činnosti CZ-NACE 2025 (ČSÚ, CC BY 4.0) a SK NACE Rev. 2.1 (EU Vocabularies / ŠÚ SR, CC BY 4.0).

Data v nace.json obnoví `python3 nace_import.py`, data v nace_sk.json obnoví `python3 nace_sk_import.py`.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from hlasky import text_hlasky
from texty import bez_diakritiky, prostridej, slova

_KOREN = Path(__file__).resolve().parent
_DATA_CESTA = _KOREN / "nace.json"
_DATA_SK_CESTA = _KOREN / "nace_sk.json"
NACE: list[dict] = json.loads(_DATA_CESTA.read_text(encoding="utf-8")) if _DATA_CESTA.exists() else []
NACE_SK: list[dict] = json.loads(_DATA_SK_CESTA.read_text(encoding="utf-8")) if _DATA_SK_CESTA.exists() else []

_PODLE_KODU: dict[str, dict] = {}
_INDEX: list[tuple[dict, str]] = []
for _p in NACE:
    _PODLE_KODU[_p["kod"]] = _p
    _PODLE_KODU[_p["kod_cisty"]] = _p
    _INDEX.append((_p, bez_diakritiky(_p["nazev"])))

_PODLE_KODU_SK: dict[str, dict] = {}
_INDEX_SK: list[tuple[dict, str]] = []
for _p in NACE_SK:
    _PODLE_KODU_SK[_p["kod"]] = _p
    _PODLE_KODU_SK[_p["kod_cisty"]] = _p
    _INDEX_SK.append((_p, bez_diakritiky(_p["nazev"])))


def _normalizuj_kod(kod: str) -> str:
    return re.sub(r"[\s.]", "", kod).upper()


def _vyber_sadu(zeme: str | tuple[str, ...] = "CZ", jazyk: str = "cs") -> str:
    if isinstance(zeme, tuple):
        if zeme == ("SK",):
            return "SK"
        if zeme == ("CZ",):
            return "CZ"
        return "SK" if jazyk == "sk" else "CZ"
    z = zeme.strip().upper()
    if z == "SK":
        return "SK"
    if z == "CZ":
        return "CZ"
    return "SK" if jazyk == "sk" else "CZ"


def najdi_nace(kod: str, zeme: str | tuple[str, ...] = "CZ", jazyk: str = "cs") -> dict | None:
    """Najde položku CZ-NACE / SK NACE podle tečkovaného (62.10) i čistého kódu (6210, 62100, J)."""
    k = kod.strip().upper()
    if not k:
        return None
    sada = _vyber_sadu(zeme, jazyk)
    mapa = _PODLE_KODU_SK if sada == "SK" else _PODLE_KODU
    nalez = mapa.get(k) or mapa.get(_normalizuj_kod(k))
    if nalez is None and isinstance(zeme, tuple) and len(zeme) > 1:
        druha = _PODLE_KODU if sada == "SK" else _PODLE_KODU_SK
        nalez = druha.get(k) or druha.get(_normalizuj_kod(k))
    return nalez


def kontrola_nace(hodnota: str, zeme: str | tuple[str, ...] = "CZ", jazyk: str = "cs") -> dict:
    """Ověří kód CZ-NACE nebo SK NACE a vrátí jeho normalizovaný tvar, úroveň a název."""
    t = hodnota.strip()
    if not t:
        return {"ok": True}
    polozka = najdi_nace(t, zeme=zeme, jazyk=jazyk)
    if polozka:
        return {
            "ok": True, "kod": polozka["kod"], "kod_cisty": polozka["kod_cisty"],
            "nazev": polozka["nazev"], "uroven": polozka["uroven"],
        }
    sada = _vyber_sadu(zeme, jazyk)
    klic = "nace_neexistuje_sk" if sada == "SK" else "nace_neexistuje_cz"
    return {"ok": False, "chyba": text_hlasky(klic, jazyk)}


def _hledej_v_indexu(index: list[tuple[dict, str]], surovy: str, kod_q: str, tokeny: list[str], q_norm: str, je_kod: bool) -> list[tuple[tuple, dict]]:
    nalezy: list[tuple[tuple, dict]] = []
    for polozka, nazev_norm in index:
        if je_kod:
            kc = polozka["kod_cisty"]
            if kc == kod_q:
                skore = (0, polozka["uroven"], kc)
            elif kc.startswith(kod_q):
                skore = (1, polozka["uroven"], kc)
            else:
                continue
        else:
            if not all(tok in nazev_norm for tok in tokeny):
                continue
            if nazev_norm == q_norm:
                skore = (0, polozka["uroven"], len(polozka["nazev"]))
            elif nazev_norm.startswith(q_norm):
                skore = (1, polozka["uroven"], len(polozka["nazev"]))
            else:
                # Preferujeme konkrétnější třídy/podtřídy (úroveň 4-5) při plnotextovém hledání
                skore = (2, -polozka["uroven"], len(polozka["nazev"]))
        nalezy.append((skore, polozka))
    return nalezy


def hledej_nace(dotaz: str, limit: int = 7, zeme: str | tuple[str, ...] = "CZ", jazyk: str = "cs") -> list[dict]:
    """Našeptá obory CZ-NACE nebo SK NACE podle kódu (62.1, 6210) nebo slov v názvu bez diakritiky."""
    if isinstance(zeme, tuple) and len(zeme) > 1:
        poradi = ("SK", "CZ") if jazyk == "sk" else ("CZ", "SK")
        return prostridej(*([{**x, "zeme": z} for x in hledej_nace(dotaz, limit, z, jazyk)] for z in poradi), limit)
    surovy = " ".join(dotaz.split())
    if not surovy:
        return []
    kod_q = _normalizuj_kod(surovy)
    tokeny = slova(surovy)
    if not tokeny:
        return []
    q_norm = bez_diakritiky(surovy)
    je_kod = bool(re.fullmatch(r"[A-Z]|[0-9]{1,5}", kod_q))

    sada = _vyber_sadu(zeme, jazyk)
    index = _INDEX_SK if sada == "SK" else _INDEX
    nalezy = _hledej_v_indexu(index, surovy, kod_q, tokeny, q_norm, je_kod)
    nalezy.sort(key=lambda x: (x[0], x[1]["kod_cisty"]))
    return [x[1] for x in nalezy[:limit]]
