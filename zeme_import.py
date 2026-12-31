#!/usr/bin/env python3
"""Obnoví zeme.json ze tří otevřených zdrojů bez ShareAlike:
- ČSÚ Číselník zemí (CZEM, kodcis 86), CC BY 4.0
- Unicode CLDR JSON (codeMappings.json, cs/territories.json), Unicode License v3
- Google libphonenumber (PhoneNumberMetadata.xml pro předvolby E.164), Apache 2.0
"""
from __future__ import annotations

import csv
import io
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import stazeni

CSU_CZEM_URL = "https://apl.czso.cz/iSMS/do_cis_export?kodcis=86&typdat=0&cisjaz=203&format=2"
CLDR_MAP_URL = "https://raw.githubusercontent.com/unicode-org/cldr-json/main/cldr-json/cldr-core/supplemental/codeMappings.json"
CLDR_CS_URL = "https://raw.githubusercontent.com/unicode-org/cldr-json/main/cldr-json/cldr-localenames-full/main/cs/territories.json"
CLDR_SK_URL = "https://raw.githubusercontent.com/unicode-org/cldr-json/main/cldr-json/cldr-localenames-full/main/sk/territories.json"
LIBPHONE_URL = "https://raw.githubusercontent.com/google/libphonenumber/master/resources/PhoneNumberMetadata.xml"

EU_STATY = {
    "AT", "BE", "BG", "CY", "CZ", "DE", "DK", "EE", "ES", "FI", "FR", "GR", "HR", "HU",
    "IE", "IT", "LT", "LU", "LV", "MT", "NL", "PL", "PT", "RO", "SE", "SI", "SK",
}


def _stahni(url: str) -> bytes:
    return stazeni.stahni(url, {"apl.czso.cz", "apl2.czso.cz", "raw.githubusercontent.com"}, 20 * 2**20)


def nacti_zeme() -> list[dict]:
    # 1. ČSÚ CZEM: oficiální české názvy podle ISO 3166-1 numeric
    csu_text = _stahni(CSU_CZEM_URL).decode("utf-8-sig")
    csu_podle_cisla: dict[str, tuple[str, str]] = {}
    for r in csv.DictReader(io.StringIO(csu_text)):
        cislo = (r.get("chodnota") or "").strip().zfill(3)
        zkr = " ".join((r.get("zkrtext") or "").split())
        plny = " ".join((r.get("text") or "").split())
        if cislo.isdigit() and zkr:
            csu_podle_cisla[cislo] = (zkr, plny or zkr)

    # 2. Unicode CLDR: mapování ISO alpha-2 <-> alpha-3 <-> numeric a české i slovenské názvy
    cldr_map = json.loads(_stahni(CLDR_MAP_URL))["supplemental"]["codeMappings"]
    cldr_cs = json.loads(_stahni(CLDR_CS_URL))["main"]["cs"]["localeDisplayNames"]["territories"]
    cldr_sk = json.loads(_stahni(CLDR_SK_URL))["main"]["sk"]["localeDisplayNames"]["territories"]

    # 3. Google libphonenumber: ITU-T E.164 předvolby podle ISO alpha-2
    xml_root = ET.fromstring(_stahni(LIBPHONE_URL))
    predvolby: dict[str, str] = {}
    for terr in xml_root.findall(".//territory"):
        kod2 = (terr.attrib.get("id") or "").upper()
        cc = (terr.attrib.get("countryCode") or "").strip()
        if len(kod2) == 2 and kod2.isalpha() and cc.isdigit():
            predvolby[kod2] = "+" + cc

    podle_cisla: dict[str, dict] = {}
    for kod2, mapa in sorted(cldr_map.items()):
        if len(kod2) != 2 or not kod2.isalpha():
            continue
        cislo = (mapa.get("_numeric") or "").strip().zfill(3)
        kod3 = (mapa.get("_alpha3") or "").strip().upper()
        if not cislo.isdigit() or cislo == "000" or len(kod3) != 3:
            continue
        if kod2 in ("AA", "EU", "ZZ") or ("QM" <= kod2 <= "QZ") or ("XA" <= kod2 <= "XZ"):
            continue
        csu = csu_podle_cisla.get(cislo)
        if not csu:
            continue
        cldr_nazev = cldr_cs.get(kod2)
        nazev_sk = cldr_sk.get(kod2)
        nazev, plny = csu
        zaznam: dict = {
            "kod": kod2,
            "kod3": kod3,
            "cislo": cislo,
            "nazev": nazev,
            "plny_nazev": plny,
            "predvolba": predvolby.get(kod2, ""),
            "eu": kod2 in EU_STATY,
        }
        if cldr_nazev and cldr_nazev.lower() != nazev.lower():
            zaznam["alias"] = cldr_nazev
        if nazev_sk and nazev_sk.lower() != nazev.lower():
            zaznam["nazev_sk"] = nazev_sk
        # Při shodném ISO numeric (např. zastaralé BU/TP/ZR vs aktivní MM/TL/CD) vyhrává aktivní kód s předvolbou.
        predchozi = podle_cisla.get(cislo)
        if predchozi is None or (zaznam["predvolba"] and not predchozi["predvolba"]):
            podle_cisla[cislo] = zaznam

    vysledek = sorted(podle_cisla.values(), key=lambda z: z["kod"])
    if len(vysledek) < 200:
        raise SystemExit("Seznam zemí je podezřele krátký, zeme.json zůstává beze změny.")
    return vysledek


def main(cesta: Path | None = None) -> None:
    cil = cesta or (Path(__file__).resolve().parent / "zeme.json")
    data = nacti_zeme()
    stazeni.zapis(cil, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print(f"hotovo: {len(data)} zemí -> {cil.name}")


if __name__ == "__main__":
    main()
