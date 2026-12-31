#!/usr/bin/env python3
"""Obnoví banky.json z číselníku kódů platebního styku ČNB."""
import csv
import io
import json
from pathlib import Path

import stazeni

URL = "https://www.cnb.cz/cs/platebni-styk/.galleries/ucty_kody_bank/download/kody_bank_CR.csv"


def main() -> None:
    text = stazeni.stahni(URL, {"www.cnb.cz"}, 5 * 2**20).decode("utf-8-sig")
    radky = list(csv.reader(io.StringIO(text), delimiter=";"))[1:]
    banky = {r[0]: r[1] for r in radky if len(r) > 1 and len(r[0]) == 4 and r[0].isdigit()}
    if len(banky) < 30:
        raise SystemExit("Číselník ČNB vypadá jinak než dřív, banky.json zůstává beze změny.")
    stazeni.zapis(Path(__file__).resolve().parent / "banky.json", json.dumps(banky, ensure_ascii=False, indent=0) + "\n")
    print(f"hotovo: {len(banky)} kódů bank")


if __name__ == "__main__":
    main()
