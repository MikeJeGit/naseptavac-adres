"""IBAN (ISO 13616) a převod bankovních účtů ČR a SR včetně BIC/SWIFT.

Číselník banky_czsk.json pochází z ČNB (ČR) a NBS (SR), obnoví ho `python3 banky_czsk_import.py`.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from hlasky import text_hlasky
from texty import bez_diakritiky

_DATA_CESTA = Path(__file__).resolve().parent / "banky_czsk.json"
BANKY_CZSK: dict[str, dict[str, dict]] = (
    json.loads(_DATA_CESTA.read_text(encoding="utf-8")) if _DATA_CESTA.exists() else {"CZ": {}, "SK": {}}
)

# Oficiální délky IBAN podle registru ISO 13616 (Evropa a hlavní světové země).
DELKY_IBAN: dict[str, int] = {
    "AD": 24, "AE": 23, "AL": 28, "AT": 20, "AZ": 28, "BA": 20, "BE": 16, "BG": 22, "BH": 22, "BI": 27,
    "BR": 29, "BY": 28, "CH": 21, "CR": 22, "CY": 28, "CZ": 24, "DE": 22, "DJ": 27, "DK": 18, "DO": 28,
    "EE": 20, "EG": 29, "ES": 24, "FI": 18, "FK": 18, "FO": 18, "FR": 27, "GB": 22, "GE": 22, "GI": 23,
    "GL": 18, "GR": 27, "GT": 28, "HR": 21, "HU": 28, "IE": 22, "IL": 23, "IQ": 23, "IS": 26, "IT": 27,
    "JO": 30, "KW": 30, "KZ": 20, "LB": 28, "LC": 32, "LI": 21, "LT": 20, "LU": 20, "LV": 21, "LY": 25,
    "MC": 27, "MD": 24, "ME": 22, "MK": 19, "MN": 20, "MR": 27, "MT": 31, "MU": 30, "NI": 28, "NL": 18,
    "NO": 15, "OM": 23, "PK": 24, "PL": 28, "PS": 29, "PT": 25, "QA": 29, "RO": 24, "RS": 22, "RU": 33,
    "SA": 24, "SC": 31, "SD": 18, "SE": 24, "SI": 19, "SK": 24, "SM": 27, "SO": 23, "ST": 25, "SV": 28,
    "TL": 23, "TN": 24, "TR": 26, "UA": 29, "VA": 22, "VG": 24, "XK": 20, "YE": 30,
}

_VAHY_MOD11 = (6, 3, 7, 9, 10, 5, 8, 4, 2, 1)


def _modulo11(cislice: str) -> bool:
    return sum(int(c) * v for c, v in zip(cislice.zfill(10), _VAHY_MOD11)) % 11 == 0


def _iban_na_cislo(iban: str) -> str:
    presunuto = iban[4:] + iban[:4]
    return "".join(str(ord(ch) - 55) if ch.isalpha() else ch for ch in presunuto)


def _mod97(iban: str) -> int:
    zbytek = 0
    for ch in _iban_na_cislo(iban):
        zbytek = (zbytek * 10 + int(ch)) % 97
    return zbytek


def formatuj_iban(iban: str) -> str:
    return " ".join(iban[i:i + 4] for i in range(0, len(iban), 4))


def _domaci_tvar(predcisli: str, cislo: str, kod: str) -> str:
    p = predcisli.lstrip("0")
    c = cislo.lstrip("0") or "0"
    return f"{p}-{c}/{kod}" if p else f"{c}/{kod}"


def kontrola_iban(hodnota: str, jazyk: str = "cs") -> dict:
    """Ověří IBAN (ISO 13616 mod 97). Pro CZ a SK doplní banku, BIC a domácí tvar účtu."""
    t = re.sub(r"[\s-]", "", hodnota).upper()
    if not t:
        return {"ok": True}
    if not re.fullmatch(r"[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}", t):
        return {"ok": False, "chyba": text_hlasky("iban_tvar", jazyk)}
    zeme = t[:2]
    ocekavana = DELKY_IBAN.get(zeme)
    if ocekavana is not None and len(t) != ocekavana:
        return {"ok": False, "chyba": text_hlasky("iban_delka", jazyk, zeme=zeme, ocekavana=ocekavana, delka=len(t))}
    if _mod97(t) != 1:
        return {"ok": False, "chyba": text_hlasky("iban_mod97", jazyk)}

    vysledek: dict = {"ok": True, "iban": t, "format": formatuj_iban(t), "zeme": zeme}
    if zeme in ("CZ", "SK"):
        bban = t[4:]
        if not bban.isdigit():
            return {"ok": False, "chyba": text_hlasky("iban_cislice", jazyk, zeme=zeme)}
        kod, predcisli, cislo = bban[:4], bban[4:10], bban[10:]
        if predcisli.lstrip("0") and not _modulo11(predcisli):
            return {"ok": False, "chyba": text_hlasky("iban_predcisli", jazyk)}
        if len(cislo.replace("0", "")) < 2 or not _modulo11(cislo):
            return {"ok": False, "chyba": text_hlasky("iban_mod11", jazyk)}
        banka = BANKY_CZSK.get(zeme, {}).get(kod)
        if not banka:
            return {"ok": False, "chyba": text_hlasky("iban_banka", jazyk, kod=kod, zeme=zeme)}
        vysledek["kod_banky"] = kod
        vysledek["banka"] = banka["nazev"]
        if banka.get("bic"):
            vysledek["bic"] = banka["bic"]
        vysledek["ucet"] = _domaci_tvar(predcisli, cislo, kod)
    return vysledek


def ucet_na_iban(hodnota: str, zeme: str = "CZ", jazyk: str = "cs") -> dict:
    """Převede české nebo slovenské domácí číslo účtu (předčíslí-číslo/kód) na IBAN včetně banky a BIC."""
    z = zeme.strip().upper()
    if z not in ("CZ", "SK"):
        return {"ok": False, "chyba": text_hlasky("iban_zeme", jazyk)}
    t = re.sub(r"\s", "", hodnota)
    if not t:
        return {"ok": True}
    m = re.fullmatch(r"(?:([0-9]{1,6})-)?([0-9]{2,10})/([0-9]{4})", t)
    if not m:
        return {"ok": False, "chyba": text_hlasky("ucet_tvar", jazyk)}
    predcisli, cislo, kod = m.group(1) or "", m.group(2), m.group(3)
    if predcisli and not _modulo11(predcisli):
        return {"ok": False, "chyba": text_hlasky("ucet_predcisli", jazyk)}
    if len(cislo.replace("0", "")) < 2 or not _modulo11(cislo):
        return {"ok": False, "chyba": text_hlasky("ucet_mod11", jazyk)}
    banka = BANKY_CZSK.get(z, {}).get(kod)
    if not banka:
        return {"ok": False, "chyba": text_hlasky("iban_banka", jazyk, kod=kod, zeme=z)}
    bban = f"{kod}{predcisli.zfill(6)}{cislo.zfill(10)}"
    kontrolni = 98 - _mod97(f"{z}00{bban}")
    iban = f"{z}{kontrolni:02d}{bban}"
    vysledek = {
        "ok": True, "iban": iban, "format": formatuj_iban(iban), "zeme": z,
        "ucet": _domaci_tvar(predcisli, cislo, kod), "kod_banky": kod, "banka": banka["nazev"],
    }
    if banka.get("bic"):
        vysledek["bic"] = banka["bic"]
    return vysledek


def seznam_bank(zeme: str) -> list[dict]:
    """Všechny banky jedné země podle kódu."""
    return [{"zeme": zeme, "kod": kod, "nazev": b["nazev"], "bic": b.get("bic", "")}
            for kod, b in sorted(BANKY_CZSK.get(zeme, {}).items())]


def najdi_banku(dotaz: str, zeme: str | None = None, limit: int = 7) -> list[dict]:
    """Vyhledá banku v ČR a SR podle kódu banky, BIC/SWIFT nebo názvu."""
    q = bez_diakritiky(" ".join(dotaz.split()))
    if not q:
        return []
    zeme_seznam = [zeme.strip().upper()] if zeme else ["CZ", "SK"]
    nalezy: list[tuple[tuple, dict]] = []
    for z in zeme_seznam:
        for kod, info in BANKY_CZSK.get(z, {}).items():
            nazev_norm = bez_diakritiky(info["nazev"])
            bic_norm = info.get("bic", "").lower()
            if q == kod or q == kod.lstrip("0") or (bic_norm and q == bic_norm):
                skore = (0, z != "CZ", kod)
            elif kod.startswith(q) or (bic_norm and bic_norm.startswith(q)):
                skore = (1, z != "CZ", kod)
            elif nazev_norm.startswith(q):
                skore = (2, z != "CZ", len(info["nazev"]))
            elif q in nazev_norm or (bic_norm and q in bic_norm):
                skore = (3, z != "CZ", len(info["nazev"]))
            else:
                continue
            nalezy.append((skore, {"zeme": z, "kod": kod, "nazev": info["nazev"], "bic": info.get("bic", "")}))
    nalezy.sort(key=lambda x: x[0])
    return [x[1] for x in nalezy[:limit]]
