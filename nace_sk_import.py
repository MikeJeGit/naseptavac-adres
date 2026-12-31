#!/usr/bin/env python3
"""Obnoví nace_sk.json z oficiální klasifikace NACE Rev. 2.1 ve slovenštině (EU Vocabularies / ŠÚ SR, CC BY 4.0).

Zdroj: Úřad pro publikace EU (SPARQL endpoint pro NACE Rev. 2.1, slovenské štítky odpovídající
Delegovanému nařízení Komise (EU) 2023/137 a číselníku ŠÚ SR CL010579 v MetaIS).
Licence: CC BY 4.0 (Rozhodnutí Komise 2011/833/EU).
"""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

import stazeni

EU_SPARQL = "https://publications.europa.eu/webapi/rdf/sparql"
DOTAZ = """
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
SELECT ?not ?lbl ?parent WHERE {
  ?c skos:inScheme <http://data.europa.eu/ux2/nace2.1/nace2.1> ;
     skos:notation ?not ;
     skos:prefLabel ?lbl .
  OPTIONAL {
    ?c skos:broader ?p .
    ?p skos:notation ?parent .
  }
  FILTER(LANG(?lbl) = "sk")
}
"""
HLAVICKY = {"User-Agent": "naseptavac-import/1.0", "Accept": "application/sparql-results+json"}


def _uroven(kod_cisty: str) -> int:
    if len(kod_cisty) == 1 and kod_cisty.isalpha():
        return 1
    if len(kod_cisty) == 2:
        return 2
    if len(kod_cisty) == 3:
        return 3
    if len(kod_cisty) == 4:
        return 4
    return 5


def nacti_nace_sk() -> list[dict]:
    url = EU_SPARQL + "?" + urllib.parse.urlencode({"query": DOTAZ})
    req = urllib.request.Request(url, headers=HLAVICKY)
    with stazeni.otevri(req, {"publications.europa.eu"}, 45) as r:
        data = json.loads(stazeni.precti(r, 20 * 2**20))
    podle_kodu: dict[str, dict] = {}
    for b in data.get("results", {}).get("bindings", []):
        kod = (b.get("not", {}).get("value") or "").strip().upper()
        lbl = " ".join((b.get("lbl", {}).get("value") or "").split())
        parent = (b.get("parent", {}).get("value") or "").strip().upper()
        if not kod or not lbl:
            continue
        # Štítky z EU Vocabularies začínají samotným kódem („62.10 Počítačové programovanie“).
        nazev = re.sub(r"^" + re.escape(kod) + r"\s+", "", lbl).strip()
        kod_cisty = kod.replace(".", "")
        if kod_cisty not in podle_kodu:
            podle_kodu[kod_cisty] = {
                "kod": kod,
                "kod_cisty": kod_cisty,
                "uroven": _uroven(kod_cisty),
                "nazev": nazev,
                "nadrazeny": parent,
            }
    polozky = sorted(podle_kodu.values(), key=lambda x: (0 if x["uroven"] == 1 else 1, x["kod_cisty"]))
    if len(polozky) < 900:
        raise SystemExit("Číselník SK NACE vypadá neúplně, nace_sk.json zůstává beze změny.")
    return polozky


def main(cesta: Path | None = None) -> None:
    cil = cesta or (Path(__file__).resolve().parent / "nace_sk.json")
    data = nacti_nace_sk()
    stazeni.zapis(cil, json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n")
    velikost_kb = cil.stat().st_size / 1024
    print(f"hotovo: {len(data)} položek SK NACE 2.1 ({velikost_kb:.1f} KB) -> {cil.name}")


if __name__ == "__main__":
    main()
