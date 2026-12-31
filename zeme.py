"""Země světa česky s ISO 3166-1 kódy a telefonními předvolbami (E.164).

Data v zeme.json kombinují ČSÚ CZEM (CC BY 4.0), Unicode CLDR (Unicode-3.0) a libphonenumber (Apache-2.0).
Obnoví je `python3 zeme_import.py`.
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path

from hlasky import text_hlasky
from texty import bez_diakritiky

_DATA_CESTA = Path(__file__).resolve().parent / "zeme.json"
ZEME: list[dict] = json.loads(_DATA_CESTA.read_text(encoding="utf-8")) if _DATA_CESTA.exists() else []
if not any(z["kod"] == "XK" for z in ZEME):
    ZEME.append({
        "kod": "XK", "kod3": "XKX", "cislo": "926",
        "nazev": "Kosovo", "plny_nazev": "Kosovská republika", "predvolba": "+383", "eu": False,
    })

_PODLE_KOD2: dict[str, dict] = {z["kod"]: z for z in ZEME}
_PODLE_KOD3: dict[str, dict] = {z["kod3"]: z for z in ZEME}
_PODLE_CISLA: dict[str, dict] = {z["cislo"]: z for z in ZEME}
_PRIORITA = {"CZ": 0, "SK": 1, "DE": 2, "AT": 3, "PL": 4}
_PRIORITA_SK = {"SK": 0, "CZ": 1, "AT": 2, "PL": 3, "HU": 4, "DE": 5}

# Běžné hovorové a zkrácené české názvy zemí, které v oficiálním číselníku ČSÚ chybí.
_BEZNE_ALIASY: dict[str, tuple[str, ...]] = {
    "NL": ("Holandsko", "Nizozemí"),
    "GB": ("Velká Británie", "Anglie", "Británie", "UK", "Skotsko", "Wales"),
    "US": ("Amerika", "USA", "Spojené státy americké"),
    "CZ": ("ČR", "Česká republika", "Čechy"),
    "SK": ("SR", "Slovenská republika"),
    "RU": ("Rusko", "Ruská federace"),
    "AE": ("Emiráty", "SAE", "Spojené arabské emiráty"),
    "CH": ("Švýcary",),
    "DE": ("SRN",),
    "XK": ("Kosovo", "Kosovská republika"),
}
_BEZNE_ALIASY_SK: dict[str, tuple[str, ...]] = {
    "GB": ("Veľká Británia", "Anglicko", "Británia", "Škótsko"),
    "US": ("Spojené štáty", "Spojené štáty americké"),
    "CZ": ("Česko",),
    "SK": ("Slovensko",),
    "RU": ("Ruská federácia",),
    "CH": ("Švajčiarsko",),
    "DE": ("Nemecko",),
}


def _ceske_nazvy(z: dict) -> list[str]:
    v = [z["nazev"], z["plny_nazev"]]
    if z.get("alias"):
        v.append(z["alias"])
    v.extend(_BEZNE_ALIASY.get(z["kod"], ()))
    return [bez_diakritiky(x) for x in v if x]


def _vsechny_nazvy(z: dict) -> list[str]:
    v = [z.get("nazev_sk"), *_BEZNE_ALIASY_SK.get(z["kod"], ())]
    return _ceske_nazvy(z) + [bez_diakritiky(x) for x in v if x]


def _nazev_pro_jazyk(z: dict, jazyk: str) -> str:
    if jazyk == "sk" and z.get("nazev_sk"):
        return z["nazev_sk"]
    return z["nazev"]


def _polozka_pro_jazyk(z: dict, jazyk: str) -> dict:
    return {k: v for k, v in {**z, "nazev": _nazev_pro_jazyk(z, jazyk)}.items() if k != "nazev_sk"}


def najdi_zemi(kod: str) -> dict | None:
    """Najde zemi podle kódu ISO 3166-1 alpha-2 (CZ), alpha-3 (CZE) nebo numerického (203)."""
    k = kod.strip().upper()
    if not k:
        return None
    if len(k) == 2 and k.isalpha():
        return _PODLE_KOD2.get(k)
    if len(k) == 3 and k.isalpha():
        return _PODLE_KOD3.get(k)
    if k.isdigit() and len(k) <= 3:
        return _PODLE_CISLA.get(k.zfill(3))
    return None


def hledej_zemi(dotaz: str, limit: int = 7, jazyk: str = "cs", i_slovensky: bool = False) -> list[dict]:
    """Našeptá země podle názvu, ISO kódu nebo telefonní předvolby (+420, 421).

    Slovenské názvy se berou ve slovenštině. Česky jen s `i_slovensky` a až když nesedí žádný český název.
    """
    if jazyk == "sk":
        return _hledej_zemi(dotaz, limit, jazyk, _vsechny_nazvy)
    nalez = _hledej_zemi(dotaz, limit, jazyk, _ceske_nazvy)
    return nalez or (_hledej_zemi(dotaz, limit, jazyk, _vsechny_nazvy) if i_slovensky else [])


def _hledej_zemi(dotaz: str, limit: int, jazyk: str, nazvy_zeme: Callable[[dict], list[str]]) -> list[dict]:
    surovy = " ".join(dotaz.split())
    if not surovy:
        return []
    q = bez_diakritiky(surovy)
    predvolba_q = re.sub(r"^00", "+", surovy.replace(" ", ""))
    je_predvolba = bool(re.fullmatch(r"\+?\d{1,4}", predvolba_q))
    if je_predvolba and not predvolba_q.startswith("+"):
        predvolba_q = "+" + predvolba_q

    prior_mapa = _PRIORITA_SK if jazyk == "sk" else _PRIORITA
    nalezy: list[tuple[tuple, dict]] = []
    for z in ZEME:
        nazvy = nazvy_zeme(z)
        nazev_j = _nazev_pro_jazyk(z, jazyk)
        priorita = prior_mapa.get(z["kod"], 10 if z["eu"] else 20)
        if q == z["kod"].lower() or q == z["kod3"].lower() or q == z["cislo"]:
            skore = (0, priorita, len(nazev_j))
        elif je_predvolba and z["predvolba"] == predvolba_q:
            skore = (0, priorita, len(nazev_j))
        elif any(n == q for n in nazvy):
            skore = (0, priorita, len(nazev_j))
        elif any(n.startswith(q) for n in nazvy):
            skore = (1, priorita, len(nazev_j))
        elif je_predvolba and z["predvolba"].startswith(predvolba_q):
            skore = (1, priorita, len(nazev_j))
        elif any(q in n for n in nazvy):
            skore = (2, priorita, len(nazev_j))
        else:
            continue
        nalezy.append((skore, z))

    nalezy.sort(key=lambda x: (x[0], _nazev_pro_jazyk(x[1], jazyk)))
    return [_polozka_pro_jazyk(x[1], jazyk) for x in nalezy[:limit]]


def kontrola_zeme(hodnota: str, jazyk: str = "cs", i_slovensky: bool = False) -> dict:
    """Ověří název nebo ISO kód země. Vrací ok, format (název v jazyce), kod, predvolba, eu."""
    t = " ".join(hodnota.split())
    if not t:
        return {"ok": True}
    z = najdi_zemi(t)
    if not z:
        q = bez_diakritiky(t)
        nazvy_zeme = _vsechny_nazvy if jazyk == "sk" or i_slovensky else _ceske_nazvy
        for polozka in ZEME:
            if q in nazvy_zeme(polozka):
                z = polozka
                break
    if z:
        return {
            "ok": True, "format": _nazev_pro_jazyk(z, jazyk), "kod": z["kod"], "kod3": z["kod3"],
            "predvolba": z["predvolba"], "eu": z["eu"],
        }
    navrhy = hledej_zemi(t, limit=3, jazyk=jazyk, i_slovensky=i_slovensky)
    vysledek: dict = {"ok": False, "chyba": text_hlasky("zeme_neznama", jazyk)}
    if navrhy:
        vysledek["navrh"] = navrhy[0]["nazev"]
    return vysledek


def kontrola_zeme_api(hodnota: str, jazyk: str = "cs", i_slovensky: bool = False) -> dict:
    """Neblokující kontrola pro API a formuláře: neznámá země je jen upozornění, nikoli chyba."""
    r = kontrola_zeme(hodnota, jazyk=jazyk, i_slovensky=i_slovensky)
    if r.get("ok"):
        return r
    vysl: dict = {
        "ok": True,
        "znama": False,
        "varovani": text_hlasky("zeme_varovani", jazyk),
    }
    if r.get("navrh"):
        vysl["navrh"] = r["navrh"]
    return vysl
