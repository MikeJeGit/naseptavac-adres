#!/usr/bin/env python3
"""Obnoví banky_czsk.json z číselníků České národní banky (ČR) a Národnej banky Slovenska (SR)."""
from __future__ import annotations

import csv
import html as html_modul
import io
import json
import re
import urllib.parse
from pathlib import Path

import stazeni

CNB_URL = "https://www.cnb.cz/cs/platebni-styk/.galleries/ucty_kody_bank/download/kody_bank_CR.csv"
NBS_STRANKA = "https://nbs.sk/platby/vseobecne-informacie/ciselniky-a-registre/prevodnik-sk/"
NBS_FALLBACK = "https://nbs.sk/dokument/a5050ba9-1b79-4a1b-82c6-0f3a0b666af4/stiahnut/?force=true"
SERVERY = {"www.cnb.cz", "nbs.sk", "www.nbs.sk"}


def _stahni(url: str) -> bytes:
    return stazeni.stahni(url, SERVERY, 5 * 2**20)


def _cisty_text(s: str) -> str:
    return " ".join(s.replace("\xa0", " ").split())


def nacti_cnb() -> dict[str, dict]:
    text = _stahni(CNB_URL).decode("utf-8-sig")
    radky = list(csv.reader(io.StringIO(text), delimiter=";"))[1:]
    vysledek: dict[str, dict] = {}
    for r in radky:
        if len(r) < 3:
            continue
        kod = r[0].strip()
        if len(kod) != 4 or not kod.isdigit():
            continue
        nazev = _cisty_text(r[1])
        bic = r[2].strip().upper()
        certis = len(r) > 3 and r[3].strip().upper() == "A"
        vysledek[kod] = {"nazev": nazev, "bic": bic, "certis": certis}
    if len(vysledek) < 30:
        raise SystemExit("Číselník ČNB vypadá jinak než dřív, banky_czsk.json zůstává beze změny.")
    return dict(sorted(vysledek.items()))


def _najdi_nbs_csv_url() -> str:
    try:
        html = _stahni(NBS_STRANKA).decode("utf-8", "ignore")
        for m in re.finditer(r'href=["\']([^"\']+)["\'][^>]*>([^<]{0,200})', html, re.I):
            href, popis = m.group(1), m.group(2).lower()
            if "csv" in popis and ("prevodn" in popis or "stiahnut" in href.lower()):
                return urllib.parse.urljoin(NBS_STRANKA, html_modul.unescape(href))
    except OSError:
        pass
    return NBS_FALLBACK


def nacti_nbs() -> dict[str, dict]:
    surove = _stahni(_najdi_nbs_csv_url())
    try:
        text = surove.decode("utf-8-sig")
        if "Platobn" not in text and "platobn" not in text:
            raise UnicodeDecodeError("utf-8", b"", 0, 1, "neni utf-8")
    except UnicodeDecodeError:
        text = surove.decode("cp1250")
    radky = list(csv.reader(io.StringIO(text), delimiter=";"))
    vysledek: dict[str, dict] = {}
    for r in radky:
        if len(r) < 3:
            continue
        kod_surovy = r[0].strip()
        if not kod_surovy.isdigit() or not (1 <= len(kod_surovy) <= 4):
            continue
        kod = kod_surovy.zfill(4)
        nazev = _cisty_text(r[1])
        bic = r[2].strip().upper()
        sips = len(r) > 3 and r[3].strip().lower() in ("x", "a", "c")
        if nazev:
            vysledek[kod] = {"nazev": nazev, "bic": bic, "sips": sips}
    if len(vysledek) < 20:
        raise SystemExit("Číselník NBS vypadá jinak než dřív, banky_czsk.json zůstává beze změny.")
    return dict(sorted(vysledek.items()))


def main(cesta: Path | None = None) -> None:
    cil = cesta or (Path(__file__).resolve().parent / "banky_czsk.json")
    data = {"CZ": nacti_cnb(), "SK": nacti_nbs()}
    stazeni.zapis(cil, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print(f"hotovo: CZ {len(data['CZ'])} bank, SK {len(data['SK'])} bank -> {cil.name}")


if __name__ == "__main__":
    main()
