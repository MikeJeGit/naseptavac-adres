"""Kontroly údajů ve formulářích: telefon (číslovací plán) a číslo účtu (mod 11, kód banky). E-mail je v emaily.py.

Kódy bank v banky.json jsou z číselníku ČNB, obnoví je `python3 banky_import.py`.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from hlasky import text_hlasky

# Telefon: Google libphonenumber (balíček phonenumberslite). Zná číslovací plány ČR (+420) i SR (+421), takže pozná čísla
# z rozsahů, které nikdo nepřidělil. Neověří, jestli konkrétní číslo někdo právě používá. Hledá se i ve složce vendor/.
sys.path.insert(0, str(Path(__file__).resolve().parent / "vendor"))
try:
    import phonenumbers
    from phonenumbers import PhoneNumberType as _T
except ImportError:  # bez knihovny platí základní pravidla (9 číslic pro +420/+421)
    phonenumbers = None

_KOREN = Path(__file__).resolve().parent
BANKY: dict[str, str] = json.loads((_KOREN / "banky.json").read_text(encoding="utf-8"))
_BANKY_CZSK_CESTA = _KOREN / "banky_czsk.json"
_BANKY_SK: dict[str, str] = (
    {k: v["nazev"] for k, v in json.loads(_BANKY_CZSK_CESTA.read_text(encoding="utf-8")).get("SK", {}).items()}
    if _BANKY_CZSK_CESTA.exists()
    else {}
)

PREDVOLBY = ("+420", "+421")


def _vychozi_predvolba(zeme: str | tuple[str, ...]) -> str:
    if isinstance(zeme, tuple):
        return "+421" if zeme == ("SK",) else "+420"
    return "+421" if zeme.strip().upper() == "SK" else "+420"


def _povolena_sk_nula(zeme: str | tuple[str, ...]) -> bool:
    if isinstance(zeme, tuple):
        return "SK" in zeme
    return "SK" in zeme.strip().upper()


def rozdel_telefon(hodnota: str, vychozi: str = "+420") -> tuple[str, str]:
    t = re.sub(r"^00", "+", hodnota.strip())
    p = next((x for x in PREDVOLBY if t.startswith(x)), None)
    return (p or vychozi, (t[len(p):] if p else t).strip())


def _format_cz_sk(predvolba: str, cislice: str) -> str:
    return f"{predvolba} {cislice[:3]} {cislice[3:6]} {cislice[6:]}"


def _kontrola_telefonu_zakladni(t: str, zeme: str | tuple[str, ...] = "CZ", jazyk: str = "cs") -> dict:
    """Základní pravidla bez knihovny: české a slovenské číslo má 9 číslic, cizí předvolby 8 až 15 číslic."""
    t2 = re.sub(r"^00", "+", t)
    if t2.startswith("+") and not t2.startswith(PREDVOLBY):
        cislice = re.sub(r"\D", "", t2)
        if 8 <= len(cislice) <= 15:
            return {"ok": True, "format": "+" + cislice}
        return {"ok": False, "chyba": text_hlasky("tel_spatny_tvar", jazyk)}
    vychozi = _vychozi_predvolba(zeme)
    predvolba, cislo = rozdel_telefon(t, vychozi=vychozi)
    cislice = re.sub(r"\D", "", cislo)
    # Na Slovensku se vnitrostátní čísla běžně píšou s úvodní nulou (0905 123 456, 02 5555 1234).
    if not t2.startswith("+") and _povolena_sk_nula(zeme) and len(cislice) == 10 and cislice.startswith("0") and cislice[1] in "2345689":
        predvolba = "+421"
        cislice = cislice[1:]
    if len(cislice) != 9:
        return {"ok": False, "chyba": text_hlasky("tel_delka", jazyk)}
    return {"ok": True, "format": _format_cz_sk(predvolba, cislice)}


TYPY = {}
TYPY_SK = {}
if phonenumbers:
    TYPY = {
        _T.MOBILE: "mobil", _T.FIXED_LINE: "pevná linka", _T.FIXED_LINE_OR_MOBILE: "mobil nebo pevná linka",
        _T.VOIP: "internetová telefonie (VoIP)", _T.PERSONAL_NUMBER: "osobní číslo", _T.UAN: "firemní číslo",
        _T.TOLL_FREE: "bezplatná linka", _T.PREMIUM_RATE: "placená linka", _T.SHARED_COST: "linka se sdílenými náklady",
        _T.VOICEMAIL: "hlasová schránka", _T.PAGER: "pager",
    }
    TYPY_SK = {
        _T.MOBILE: "mobil", _T.FIXED_LINE: "pevná linka", _T.FIXED_LINE_OR_MOBILE: "mobil alebo pevná linka",
        _T.VOIP: "internetová telefónia (VoIP)", _T.PERSONAL_NUMBER: "osobné číslo", _T.UAN: "firemné číslo",
        _T.TOLL_FREE: "bezplatná linka", _T.PREMIUM_RATE: "platená linka", _T.SHARED_COST: "linka so zdieľanými nákladmi",
        _T.VOICEMAIL: "hlasová schránka", _T.PAGER: "pager",
    }
    # Na tahle čísla se člověku zavolat nedá: do formuláře jako kontakt nepatří.
    NE_KONTAKT = {_T.TOLL_FREE, _T.PREMIUM_RATE, _T.SHARED_COST, _T.VOICEMAIL, _T.PAGER}


def kontrola_telefonu(hodnota: str, zeme: str | tuple[str, ...] = "CZ", jazyk: str = "cs") -> dict:
    """Telefon podle číslovacího plánu (+420 i +421). Bez předvolby se bere podle `zeme` (výchozí CZ).
    Vrací ok, format (+420 777 123 456 / +421 905 123 456), typ (mobil, pevná linka...), mobil (bool), případně chyba."""
    t = hodnota.strip()
    if not t:
        return {"ok": True}
    zaklad = _kontrola_telefonu_zakladni(t, zeme=zeme, jazyk=jazyk)
    if not phonenumbers or not zaklad["ok"]:
        return zaklad  # špatný počet číslic je srozumitelnější hláška než „neexistuje“
    t2 = zaklad["format"] if not re.sub(r"^00", "+", t).startswith("+") else re.sub(r"^00", "+", t)
    try:
        cislo = phonenumbers.parse(t2, None)
    except phonenumbers.NumberParseException:
        return {"ok": False, "chyba": text_hlasky("tel_spatny_tvar", jazyk)}
    if not phonenumbers.is_valid_number(cislo):
        return {"ok": False, "chyba": text_hlasky("tel_neexistuje", jazyk)}
    typ = phonenumbers.number_type(cislo)
    typy_mapa = TYPY_SK if jazyk == "sk" else TYPY
    if typ in NE_KONTAKT:
        popis = typy_mapa.get(typ, text_hlasky("tel_sluzebni", jazyk))
        return {"ok": False, "typ": typy_mapa.get(typ, ""), "chyba": text_hlasky("tel_ne_kontakt", jazyk, typ=popis)}
    vysledek = {"ok": True, "typ": typy_mapa.get(typ, ""), "mobil": typ in (_T.MOBILE, _T.FIXED_LINE_OR_MOBILE)}
    if cislo.country_code in (420, 421):
        vysledek["format"] = _format_cz_sk(f"+{cislo.country_code}", str(cislo.national_number))
    else:
        vysledek["format"] = phonenumbers.format_number(cislo, phonenumbers.PhoneNumberFormat.INTERNATIONAL)
    return vysledek


VAHY = [6, 3, 7, 9, 10, 5, 8, 4, 2, 1]


def modulo11(cislice: str) -> bool:
    return sum(int(c) * VAHY[i] for i, c in enumerate(cislice.zfill(10))) % 11 == 0


def kontrola_uctu(hodnota: str, zeme: str | tuple[str, ...] = "CZ", jazyk: str = "cs") -> dict:
    """Tvar „předčíslí-číslo/kód banky“: kontrolní součet mod 11 a existence kódu banky (ČNB / NBS)."""
    t = re.sub(r"\s", "", hodnota)
    if not t:
        return {"ok": True}
    m = re.fullmatch(r"(?:([0-9]{1,6})-)?([0-9]{2,10})/([0-9]{4})", t)
    if not m:
        return {"ok": False, "chyba": text_hlasky("ucet_tvar", jazyk)}
    predcisli, cislo, kod = m.group(1) or "", m.group(2), m.group(3)
    if predcisli and not modulo11(predcisli):
        return {"ok": False, "chyba": text_hlasky("ucet_predcisli", jazyk)}
    if len(cislo.replace("0", "")) < 2 or not modulo11(cislo):
        return {"ok": False, "chyba": text_hlasky("ucet_mod11", jazyk)}
    zeme_set = set(zeme) if isinstance(zeme, tuple) else {z.strip().upper() for z in zeme.split(",") if z.strip()}
    if not zeme_set:
        zeme_set = {"CZ"}
    if zeme_set == {"CZ"}:
        banka = BANKY.get(kod)
        return {"ok": True, "banka": banka} if banka else {"ok": False, "chyba": text_hlasky("ucet_banka_cz", jazyk, kod=kod)}
    if zeme_set == {"SK"}:
        banka = _BANKY_SK.get(kod)
        return {"ok": True, "banka": banka, "zeme": "SK"} if banka else {"ok": False, "chyba": text_hlasky("ucet_banka_sk", jazyk, kod=kod)}
    if kod in BANKY:
        return {"ok": True, "banka": BANKY[kod], "zeme": "CZ"}
    if kod in _BANKY_SK:
        return {"ok": True, "banka": _BANKY_SK[kod], "zeme": "SK"}
    return {"ok": False, "chyba": text_hlasky("ucet_banka_czsk", jazyk, kod=kod)}
