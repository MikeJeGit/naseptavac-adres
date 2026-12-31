#!/usr/bin/env python3
"""Obnoví nace.json z oficiálního číselníku ČSÚ CZ-NACE 2025 (licence CC BY 4.0)."""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path

import stazeni

CSU_NACE_URL = "https://vdb.czso.cz/opendata/ciselniky/polozky?kod=CZ_NACE_RES2025"


def formatuj_kod_nace(kod: str) -> str:
    """Převede surový kód z ČSÚ (62100) na čitelný tvar (62.10.0, 62.10, 62.1, 62, J)."""
    k = kod.strip().upper()
    if len(k) == 5 and k.isdigit():
        return f"{k[:2]}.{k[2:4]}.{k[4]}"
    if len(k) == 4 and k.isdigit():
        return f"{k[:2]}.{k[2:]}"
    if len(k) == 3 and k.isdigit():
        return f"{k[:2]}.{k[2]}"
    return k


def nacti_nace() -> list[dict]:
    text = stazeni.stahni(CSU_NACE_URL, {"vdb.czso.cz"}, 20 * 2**20).decode("utf-8-sig")
    polozky: list[dict] = []
    videne: set[str] = set()
    for r in csv.DictReader(io.StringIO(text)):
        kod = (r.get("CHODNOTA") or "").strip().upper()
        nazev = " ".join((r.get("TEXT") or r.get("ZKRTEXT") or "").split())
        uroven_s = (r.get("UROVEN") or "").strip()
        nadrazeny = (r.get("NADVAZ") or "").strip().upper()
        if not kod or not nazev or kod in videne:
            continue
        videne.add(kod)
        polozky.append({
            "kod": formatuj_kod_nace(kod),
            "kod_cisty": kod,
            "uroven": int(uroven_s) if uroven_s.isdigit() else 0,
            "nazev": nazev,
            "nadrazeny": formatuj_kod_nace(nadrazeny) if nadrazeny else "",
        })
    if len(polozky) < 1000:
        raise SystemExit("Číselník CZ-NACE vypadá neúplně, nace.json zůstává beze změny.")
    return polozky


def main(cesta: Path | None = None) -> None:
    cil = cesta or (Path(__file__).resolve().parent / "nace.json")
    data = nacti_nace()
    stazeni.zapis(cil, json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n")
    velikost_kb = cil.stat().st_size / 1024
    print(f"hotovo: {len(data)} položek CZ-NACE ({velikost_kb:.1f} KB) -> {cil.name}")


if __name__ == "__main__":
    main()
