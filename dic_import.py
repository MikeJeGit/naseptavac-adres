#!/usr/bin/env python3
"""Obnoví dic_staty.json podle seznamu států z živého API Evropské komise (VIES check-status)."""
from __future__ import annotations

import json
from pathlib import Path

import stazeni

VIES_STATUS_URL = "https://ec.europa.eu/taxation_customs/vies/rest-api/check-status"

# Oficiální struktura DIČ (VAT ID) podle dokumentace Evropské komise (VIES).
VZORY_EU: dict[str, tuple[str, str]] = {
    "AT": ("Rakousko", r"U\d{8}"),
    "BE": ("Belgie", r"[01]\d{9}"),
    "BG": ("Bulharsko", r"\d{9,10}"),
    "CY": ("Kypr", r"\d{8}[A-Z]"),
    "CZ": ("Česko", r"\d{8,10}"),
    "DE": ("Německo", r"\d{9}"),
    "DK": ("Dánsko", r"\d{8}"),
    "EE": ("Estonsko", r"\d{9}"),
    "EL": ("Řecko", r"\d{9}"),
    "ES": ("Španělsko", r"[A-Z0-9]\d{7}[A-Z0-9]"),
    "FI": ("Finsko", r"\d{8}"),
    "FR": ("Francie", r"[A-HJ-NP-Z0-9]{2}\d{9}"),
    "HR": ("Chorvatsko", r"\d{11}"),
    "HU": ("Maďarsko", r"\d{8}"),
    "IE": ("Irsko", r"(?:\d{7}[A-Z]{1,2}|\d[A-Z+*]\d{5}[A-Z])"),
    "IT": ("Itálie", r"\d{11}"),
    "LT": ("Litva", r"(?:\d{9}|\d{12})"),
    "LU": ("Lucembursko", r"\d{8}"),
    "LV": ("Lotyšsko", r"\d{11}"),
    "MT": ("Malta", r"\d{8}"),
    "NL": ("Nizozemsko", r"\d{9}B\d{2}"),
    "PL": ("Polsko", r"\d{10}"),
    "PT": ("Portugalsko", r"\d{9}"),
    "RO": ("Rumunsko", r"\d{2,10}"),
    "SE": ("Švédsko", r"\d{12}"),
    "SI": ("Slovinsko", r"\d{8}"),
    "SK": ("Slovensko", r"\d{10}"),
    "XI": ("Severní Irsko", r"(?:\d{9}|\d{12}|GD\d{3}|HA\d{3})"),
}


def nacti_vies_staty() -> dict[str, dict]:
    odpoved = json.loads(stazeni.stahni(VIES_STATUS_URL, {"ec.europa.eu"}, 2**20))
    staty_api = {c.get("countryCode", "").upper() for c in odpoved.get("countries", []) if c.get("countryCode")}
    if len(staty_api) < 25:
        raise SystemExit("Odpověď VIES check-status je neúplná, dic_staty.json zůstává beze změny.")
    vysledek: dict[str, dict] = {}
    for kod in sorted(staty_api):
        nazev, vzor = VZORY_EU.get(kod, (kod, r"[A-Z0-9]{4,14}"))
        vysledek[kod] = {"nazev": nazev, "vzor": vzor}
    return vysledek


def main(cesta: Path | None = None) -> None:
    cil = cesta or (Path(__file__).resolve().parent / "dic_staty.json")
    data = nacti_vies_staty()
    stazeni.zapis(cil, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print(f"hotovo: {len(data)} států VIES -> {cil.name}")


if __name__ == "__main__":
    main()
