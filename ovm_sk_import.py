#!/usr/bin/env python3
"""Obnoví ovm_sk.json z otevřeného seznamu elektronických schránek slovenských OVM (NASES, CC BY 4.0).

Zdroj: Národná agentúra pre sieťové a elektronické služby (NASES), Národný katalóg otvorených dát
(https://data.gov.sk/set/89d2eb46-0b1f-49d1-925a-986c9c2b8e07, licence CC BY 4.0).
Katalog sice uvádí, že seznam neobsahuje osobní údaje, jsou v něm ale jménem notáři, exekutoři a správci konkurzní
podstaty. Ti se vyřazují stejně jako v české části, zůstávají jen úřady a instituce. Vyřazují se i záznamy označené
slovem test a schránky, do kterých se podle názvu nemá nic posílat. Zkušební záznamy bez takového označení v seznamu zůstávají.
"""
from __future__ import annotations

import csv
import io
import json
import re
import urllib.request
from pathlib import Path

import stazeni

OVM_SK_URL = "https://slovensko.sk/static/zoznam-ovm/zoznam-ovm.csv"
HLAVICKY = {"User-Agent": "naseptavac-import/1.0"}
_VYLOUCENE = re.compile(r"\b(?:ptest|test\s+nases|testovacia)\b|nedoru[cč]ova[tť]|nezasiela[tť]|_mark(?:_|$)", re.IGNORECASE)
# Samostatné slovo „test“ i slepené s podtržítkem nebo velkým písmenem („OJ_TEST_mar“, „TestOVM311218“, „OVM_testDVA“).
# Slova, která ho jen obsahují („RETEST, centrum pre deti a rodiny“, „atestačný“), zůstávají.
_TEST = re.compile(r"(?<![A-Za-zÀ-ž])(?:TEST|Test|test)(?![a-zà-ž])|(?<=[a-zà-ž])Test(?![a-zà-ž])|(?<=[A-Z])test(?![a-zà-ž])")
_PROFESE = re.compile(r"^správca\b|\b(?:notár(?:ka|sky)?|exekútor(?:ka|sky)?|advokát(?:ka|sky)?|mediátor(?:ka)?)\b", re.IGNORECASE)
# Titul na začátku názvu má člověk („JUDr. Jana Vzorová (OVM)“), titul uprostřed bývá v názvu školy („Základná škola Dr. ...“).
_TITUL_NA_ZACATKU = re.compile(r"^(?:judr|mudr|mvdr|phdr|rndr|paeddr|thdr|mgr|ing|bc|doc|prof|prom|dr)\b", re.IGNORECASE)
_JMENA = Path(__file__).resolve().parent / "jmena.tsv"


def _krestni_jmena() -> set[str]:
    with _JMENA.open(encoding="utf-8") as f:
        return {c[0].lower() for c in (r.split("\t") for r in f) if c[1] == "krestni"}


def je_osoba(nazev: str, krestni: set[str]) -> bool:
    """Pozná schránku vedenou na člověka: profese, titul na začátku, nebo holé křestní jméno a příjmení."""
    if _PROFESE.search(nazev) or _TITUL_NA_ZACATKU.match(nazev):
        return True
    slova = re.sub(r"\(ovm\)", "", nazev, flags=re.IGNORECASE).split()
    return len(slova) == 2 and slova[0].lower() in krestni and slova[1].istitle()


def je_vyloucena(nazev: str) -> bool:
    """Pozná testovací záznam a schránku, do které se podle jejího názvu nemá nic posílat."""
    return bool(_VYLOUCENE.search(nazev) or _TEST.search(nazev))


def cisty_nazev(nazev: str) -> str:
    """Zdroj má pár názvů zabalených do uvozovek dvakrát, po načtení CSV by v nabídce zůstaly navíc."""
    n = nazev.strip()
    if len(n) > 1 and n[0] == n[-1] == '"' and '""' in n:
        n = n[1:-1].replace('""', '"')
    return n if n.count('"') % 2 == 0 else n.strip('" ')


def nacti_ovm_sk(csv_cesta: Path | None = None) -> list[list[str]]:
    if csv_cesta is not None:
        text = csv_cesta.read_text(encoding="utf-8-sig")
    else:
        req = urllib.request.Request(OVM_SK_URL, headers=HLAVICKY)
        with stazeni.otevri(req, {"slovensko.sk", "www.slovensko.sk"}, 60) as r:
            text = stazeni.precti(r, 20 * 2**20).decode("utf-8-sig")

    krestni = _krestni_jmena()
    polozky: list[list[str]] = []
    videne: set[str] = set()
    for r in csv.reader(io.StringIO(text)):
        if len(r) < 3:
            continue
        ico, uri, nazev = r[0].strip(), r[1].strip(), " ".join(cisty_nazev(r[2]).split())
        if ico.upper() == "ICO" or not uri or not nazev:
            continue
        if not uri.lower().startswith("ico://sk/"):
            continue
        if je_vyloucena(nazev) or je_osoba(nazev, krestni):
            continue
        uri_norm = uri.lower()
        if uri_norm in videne:
            continue
        videne.add(uri_norm)
        ico_norm = ico.zfill(8) if ico.isdigit() and len(ico) <= 8 else ico
        polozky.append([uri_norm, ico_norm, nazev])

    if len(polozky) < 5000:
        raise SystemExit("Seznam slovenských OVM vypadá neúplně, ovm_sk.json zůstává beze změny.")
    polozky.sort(key=lambda x: (x[2].lower(), x[0]))
    return polozky


def main(cesta: Path | None = None, csv_cesta: Path | None = None) -> None:
    cil = cesta or (Path(__file__).resolve().parent / "ovm_sk.json")
    data = nacti_ovm_sk(csv_cesta)
    stazeni.zapis(cil, json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n")
    velikost_kb = cil.stat().st_size / 1024
    print(f"hotovo: {len(data)} slovenských OVM schránek ({velikost_kb:.1f} KB) -> {cil.name}")


if __name__ == "__main__":
    main()
