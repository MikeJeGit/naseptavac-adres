"""Kontrola ID datové / elektronické schránky a našeptávání schránek orgánů veřejné moci (CZ ISDS i SK ÚPVS).

Data v datovky_ovm.json pochází z otevřeného seznamu ISDS (DIA) bez fyzických osob (vyřazen podtyp 15).
Data v ovm_sk.json pochází z otevřeného seznamu elektronických schránek slovenských OVM (NASES, CC BY 4.0).
Obnoví je `python3 datovky_import.py` a `python3 ovm_sk_import.py`.
"""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path

from hlasky import text_hlasky
from texty import bez_diakritiky, slova

_KOREN = Path(__file__).resolve().parent
_DATA_CESTA = _KOREN / "datovky_ovm.json"
_DATA_SK_CESTA = _KOREN / "ovm_sk.json"

_ZAMEK = threading.Lock()  # první dotaz může přijít ve dvou vláknech naráz

_ZAZNAMY: list[tuple[dict, str, str]] | None = None
_PODLE_ID: dict[str, dict] = {}
_PODLE_ICO: dict[str, list[dict]] = {}

_ZAZNAMY_SK: list[tuple[dict, str, str]] | None = None
_PODLE_ID_SK: dict[str, dict] = {}
_PODLE_ICO_SK: dict[str, list[dict]] = {}


def _nacti() -> list[tuple[dict, str, str]]:
    global _ZAZNAMY
    if _ZAZNAMY is not None:
        return _ZAZNAMY
    with _ZAMEK:
        if _ZAZNAMY is not None:
            return _ZAZNAMY
        zaznamy: list[tuple[dict, str, str]] = []
        if _DATA_CESTA.exists():
            surove = json.loads(_DATA_CESTA.read_text(encoding="utf-8"))
            for id_ds, ico, nazev, obec, psc in surove:
                polozka = {"id": id_ds, "ico": ico, "nazev": nazev, "obec": obec, "psc": psc}
                _PODLE_ID[id_ds] = polozka
                if ico:
                    _PODLE_ICO.setdefault(ico, []).append(polozka)
                nazev_norm = bez_diakritiky(nazev)
                hledaci = f"{nazev_norm} {bez_diakritiky(obec)} {ico} {id_ds}"
                zaznamy.append((polozka, nazev_norm, hledaci))
        _ZAZNAMY = zaznamy
    return _ZAZNAMY


def _nacti_sk() -> list[tuple[dict, str, str]]:
    global _ZAZNAMY_SK
    if _ZAZNAMY_SK is not None:
        return _ZAZNAMY_SK
    with _ZAMEK:
        if _ZAZNAMY_SK is not None:
            return _ZAZNAMY_SK
        zaznamy: list[tuple[dict, str, str]] = []
        if _DATA_SK_CESTA.exists():
            surove = json.loads(_DATA_SK_CESTA.read_text(encoding="utf-8"))
            for uri, ico, nazev in surove:
                polozka = {"id": uri, "ico": ico, "nazev": nazev, "obec": "", "psc": "", "zeme": "SK"}
                _PODLE_ID_SK[uri] = polozka
                if ico:
                    _PODLE_ICO_SK.setdefault(ico, []).append(polozka)
                nazev_norm = bez_diakritiky(nazev)
                hledaci = f"{nazev_norm} {ico} {uri}"
                zaznamy.append((polozka, nazev_norm, hledaci))
        _ZAZNAMY_SK = zaznamy
    return _ZAZNAMY_SK


def _norm_zeme(zeme: str | tuple[str, ...]) -> tuple[str, ...]:
    if isinstance(zeme, tuple):
        return zeme or ("CZ",)
    casti = tuple(z for z in (x.strip().upper() for x in zeme.split(",")) if z in ("CZ", "SK"))
    return casti or ("CZ",)


def _kontrola_sk(hodnota: str) -> dict | None:
    """Ověří slovenskou elektronickou schránku (ico://sk/..., E000... nebo IČO OVM). Vrací None, když tvar nesedí."""
    t = re.sub(r"\s", "", hodnota)
    tl = t.lower()
    _nacti_sk()
    if re.fullmatch(r"ico://sk/[0-9]{6,9}(?:_[a-z0-9]+)?", tl):
        ovm = _PODLE_ID_SK.get(tl)
        if ovm:
            return {"ok": True, "format": tl, "ovm": True, **ovm}
        return {"ok": True, "format": tl, "ovm": False, "zeme": "SK"}
    tu = t.upper()
    if re.fullmatch(r"E[0-9]{10}", tu):
        return {"ok": True, "format": tu, "ovm": False, "zeme": "SK"}
    if re.fullmatch(r"[0-9]{6,8}", t):
        shoda = _PODLE_ICO_SK.get(t.zfill(8))
        if shoda:
            hlavni = next((x for x in shoda if x["id"] == f"ico://sk/{t.zfill(8)}"), shoda[0])
            return {"ok": True, "format": hlavni["id"], "ovm": True, **hlavni}
    return None


def kontrola_id_ds(hodnota: str, zeme: str | tuple[str, ...] = "CZ", jazyk: str = "cs") -> dict:
    """Ověří tvar ID datové schránky (CZ) nebo elektronické schránky ÚPVS (SK). U OVM doplní název úřadu a IČO."""
    t_raw = hodnota.strip()
    if not t_raw:
        return {"ok": True}
    zeme_t = _norm_zeme(zeme)
    t = re.sub(r"\s", "", t_raw).lower()

    if "SK" in zeme_t:
        sk_vysl = _kontrola_sk(t_raw)
        if sk_vysl is not None:
            return sk_vysl
        if zeme_t == ("SK",):
            return {"ok": False, "chyba": text_hlasky("datovka_tvar_sk", jazyk)}

    if "CZ" in zeme_t:
        if re.fullmatch(r"[a-z0-9]{7}", t):
            _nacti()
            ovm = _PODLE_ID.get(t)
            if ovm:
                extra = {"zeme": "CZ"} if len(zeme_t) > 1 else {}
                return {"ok": True, "format": t, "ovm": True, **ovm, **extra}
            return {"ok": True, "format": t, "ovm": False}
        klic = "datovka_tvar_oba" if len(zeme_t) > 1 else "datovka_tvar_cz"
        return {"ok": False, "chyba": text_hlasky(klic, jazyk)}

    return {"ok": False, "chyba": text_hlasky("datovka_tvar_sk", jazyk)}


def najdi_datovku_podle_ico(ico: str, zeme: str | tuple[str, ...] = "CZ") -> list[dict]:
    """Vrátí datové/elektronické schránky OVM pro zadané 8místné IČO."""
    cislice = re.sub(r"\s", "", ico)
    if not re.fullmatch(r"[0-9]{6,8}", cislice):
        return []
    ico8 = cislice.zfill(8)
    zeme_t = _norm_zeme(zeme)
    vysledek: list[dict] = []
    if "CZ" in zeme_t:
        _nacti()
        vysledek.extend(_PODLE_ICO.get(ico8, []))
    if "SK" in zeme_t:
        _nacti_sk()
        vysledek.extend(_PODLE_ICO_SK.get(ico8, []))
    return vysledek


def _hledej_v_zaznamech(zaznamy: list[tuple[dict, str, str]], tokeny: list[str], q_norm: str, pridej_zemi: str | None = None) -> list[tuple[tuple, dict]]:
    nalezy: list[tuple[tuple, dict]] = []
    for polozka, nazev_norm, hledaci in zaznamy:
        if not all(tok in hledaci for tok in tokeny):
            continue
        if nazev_norm == q_norm:
            skore = (0, len(polozka["nazev"]))
        elif nazev_norm.startswith(q_norm):
            skore = (1, len(polozka["nazev"]))
        elif all(tok in nazev_norm for tok in tokeny):
            skore = (2, len(polozka["nazev"]))
        else:
            skore = (3, len(polozka["nazev"]))
        item = {**polozka, "zeme": pridej_zemi} if pridej_zemi and "zeme" not in polozka else polozka
        nalezy.append((skore, item))
    return nalezy


def hledej_datovku(dotaz: str, limit: int = 7, zeme: str | tuple[str, ...] = "CZ") -> list[dict]:
    """Našeptá datovou/elektronickou schránku OVM (CZ ISDS, SK ÚPVS nebo obojí) podle ID, IČO nebo názvu úřadu."""
    surovy = " ".join(dotaz.split())
    if not surovy:
        return []
    zeme_t = _norm_zeme(zeme)
    kompakt = re.sub(r"\s", "", surovy).lower()

    if "SK" in zeme_t:
        _nacti_sk()
        if kompakt in _PODLE_ID_SK:
            return [_PODLE_ID_SK[kompakt]]
    if "CZ" in zeme_t:
        _nacti()
        if re.fullmatch(r"[a-z0-9]{7}", kompakt) and kompakt in _PODLE_ID:
            p = _PODLE_ID[kompakt]
            return [{**p, "zeme": "CZ"}] if len(zeme_t) > 1 else [p]
    if re.fullmatch(r"[0-9]{6,8}", kompakt):
        ico8 = kompakt.zfill(8)
        shoda: list[dict] = []
        if "CZ" in zeme_t:
            shoda.extend({**x, "zeme": "CZ"} if len(zeme_t) > 1 else x for x in _PODLE_ICO.get(ico8, []))
        if "SK" in zeme_t:
            shoda.extend(_PODLE_ICO_SK.get(ico8, []))
        if shoda:
            return shoda[:limit]

    q_norm = bez_diakritiky(surovy)
    tokeny = slova(surovy)
    if not tokeny or len(q_norm) < 2:
        return []

    nalezy: list[tuple[tuple, dict]] = []
    if "CZ" in zeme_t:
        nalezy.extend(_hledej_v_zaznamech(_ZAZNAMY or [], tokeny, q_norm, pridej_zemi="CZ" if len(zeme_t) > 1 else None))
    if "SK" in zeme_t:
        nalezy.extend(_hledej_v_zaznamech(_ZAZNAMY_SK or [], tokeny, q_norm))
    nalezy.sort(key=lambda x: (x[0], x[1]["nazev"]))
    return [x[1] for x in nalezy[:limit]]
