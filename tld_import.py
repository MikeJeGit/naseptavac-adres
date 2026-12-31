#!/usr/bin/env python3
"""Obnoví tld.txt z oficiálního seznamu koncovek domén IANA (tlds-alpha-by-domain.txt)."""
from __future__ import annotations

import datetime
from pathlib import Path

import stazeni

URL = "https://data.iana.org/TLD/tlds-alpha-by-domain.txt"


def main(cil: Path | None = None) -> None:
    cesta = cil or (Path(__file__).resolve().parent / "tld.txt")
    obsah = stazeni.stahni(URL, {"data.iana.org"}, 2**20).decode("ascii")
    radky = [x.strip() for x in obsah.splitlines() if x.strip()]
    hlavicka = radky[0] if radky and radky[0].startswith("#") else ""
    koncovky = sorted({x.lower() for x in radky if not x.startswith("#")})
    if len(koncovky) < 1000 or "cz" not in koncovky or "com" not in koncovky:
        raise SystemExit("Seznam koncovek IANA vypadá neúplně, tld.txt zůstává beze změny.")
    dnes = datetime.date.today().isoformat()
    vystup = [
        f"# Zdroj: {URL}",
        f"# Staženo: {dnes}",
    ]
    if hlavicka:
        vystup.append(hlavicka)
    vystup.extend(koncovky)
    stazeni.zapis(cesta, "\n".join(vystup) + "\n")
    print(f"hotovo: {len(koncovky)} koncovek ({hlavicka or dnes})")


if __name__ == "__main__":
    main()
