"""Malý výřez ve formátu ČÚZK, aby testy běžely za vteřinu a bez stahování. Čísla a kódy jsou smyšlené."""
from __future__ import annotations

import csv
import io
import os
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ruian_import  # noqa: E402

HLAVICKA = ("Kód ADM;Kód obce;Název obce;Kód MOMC;Název MOMC;Kód obvodu Prahy;Název obvodu Prahy;Kód části obce;"
            "Název části obce;Kód ulice;Název ulice;Typ SO;Číslo domovní;Číslo orientační;Znak čísla orientačního;PSČ;"
            "Souřadnice Y;Souřadnice X;Platí Od").split(";")

# (kód obce, obec, část, ulice, PSČ, městská část, obvod Prahy), kolik domů navíc kvůli velikosti obce
OBCE = {"Praha": (1, 900), "Brno": (2, 500), "Ostrava": (3, 300), "Plzeň": (4, 250), "České Budějovice": (5, 200),
        "Olomouc": (6, 190), "Pardubice": (7, 180), "Kladno": (8, 120), "Písek": (9, 60), "Vysoké Mýto": (10, 30),
        "Třinec": (11, 50), "Beroun": (12, 40), "Lukoveček": (13, 5), "Letohrad": (14, 12), "Horní Lhota": (15, 5)}
# obec, část, ulice, č. p., č. o., znak, PSČ, městská část, obvod
DOMY = [
    ("Praha", "Nové Město", "Václavské náměstí", "846", "1", "", "11000", "Praha 1", "Praha 1"),
    ("Praha", "Nové Město", "Václavské náměstí", "812", "59", "", "11000", "Praha 1", "Praha 1"),
    ("Praha", "Nové Město", "Vodičkova", "677", "10", "", "11000", "Praha 1", "Praha 1"),
    ("Praha", "Nové Město", "Vodičkova", "704", "36", "", "11000", "Praha 1", "Praha 1"),
    ("Praha", "Nové Město", "Jindřišská", "901", "14", "", "11000", "Praha 1", "Praha 1"),
    ("Praha", "Nové Město", "Národní", "58", "10", "", "11000", "Praha 1", "Praha 1"),
    ("Praha", "Staré Město", "Dlouhá", "705", "16", "", "11000", "Praha 1", "Praha 1"),
    ("Praha", "Staré Město", "Dlouhá", "923", "5", "a", "11000", "Praha 1", "Praha 1"),
    ("Praha", "Staré Město", "Kaprova", "42", "14", "", "11000", "Praha 1", "Praha 1"),
    ("Praha", "Staré Město", "náměstí Republiky", "1078", "1", "", "11000", "Praha 1", "Praha 1"),
    ("Praha", "Vinohrady", "náměstí Míru", "820", "1", "", "12000", "Praha 2", "Praha 2"),
    ("Praha", "Smíchov", "Nádražní", "32", "7", "", "15000", "Praha 5", "Praha 5"),
    ("Brno", "Brno-město", "Masarykova", "444", "1", "", "60200", "Brno-střed", ""),
    ("Brno", "Brno-město", "Dlouhá", "11", "5", "", "60200", "Brno-střed", ""),
    ("Ostrava", "Moravská Ostrava", "28. října", "297", "5", "", "70200", "Moravská Ostrava a Přívoz", ""),
    ("Plzeň", "Vnitřní Město", "náměstí Republiky", "290", "1", "", "30100", "Plzeň 3", ""),
    ("České Budějovice", "České Budějovice 1", "nám. Přemysla Otakara II.", "1", "1", "", "37001", "", ""),
    ("Vysoké Mýto", "Vysoké Mýto-Město", "nám. Přemysla Otakara II.", "12", "", "", "56601", "", ""),
    ("Olomouc", "Neředín", "tř. Míru", "95", "60", "", "77900", "", ""),
    ("Pardubice", "Zelené Předměstí", "třída Míru", "60", "", "", "53002", "", ""),
    ("Třinec", "Kanada", "Míru", "60", "", "", "73961", "", ""),
    ("Kladno", "Kročehlavy", "Václavské náměstí", "2409", "", "", "27201", "", ""),
    ("Beroun", "Beroun-Město", "Václavské nám.", "219", "1", "", "26601", "", ""),
    ("Písek", "Václavské Předměstí", "Václavské nám.", "41", "", "", "39701", "", ""),
    ("Písek", "Václavské Předměstí", "Václavské nám.", "94", "", "", "39701", "", ""),
    ("Letohrad", "Letohrad", "Václavské náměstí", "1", "", "", "56151", "", ""),
    ("Lukoveček", "Lukoveček", "Masarykova", "1", "", "", "76316", "", ""),
    ("Horní Lhota", "Horní Lhota", "", "1", "", "", "76323", "", ""),
]


def postav(slozka: str) -> str:
    """Zapíše CSV jako ČÚZK (Windows-1250, středníky, ZIP) a prožene je skutečným importem."""
    soubory: dict[str, list[list]] = {}
    kod = 1000
    def pridej(obec, cast, ulice, typ, cp, co, znak, psc, momc, obvod):
        nonlocal kod
        kod += 1
        kod_obce = OBCE[obec][0]
        soubory.setdefault(f"CSV/20261130_OB_{kod_obce}_ADR.csv", []).append(
            [kod, kod_obce, obec, "", momc, "", obvod, "", cast, "", ulice, typ, cp, co, znak, psc, "", "", ""])
    for obec, cast, ulice, cp, co, znak, psc, momc, obvod in DOMY:
        pridej(obec, cast, ulice, "č.p.", cp, co, znak, psc, momc, obvod)
    pridej("Praha", "Dubeč", "", "č.ev.", "10", "", "", "10700", "Praha-Dubeč", "Praha 10")
    pridej("Praha", "Dubeč", "", "č.p.", "10", "", "", "10700", "Praha-Dubeč", "Praha 10")
    pridej("Praha", "Dubeč", "", "č.ev.", "63", "", "", "10700", "Praha-Dubeč", "Praha 10")
    for obec, (_, kolik) in OBCE.items():
        praha = obec == "Praha"
        for i in range(kolik):
            pridej(obec, "Výplň", "Výplňová", "č.p.", 5000 + i, "", "", "19900" if praha else "99999", "", "Praha 9" if praha else "")
    zip_cesta = os.path.join(slozka, "vyrez.zip")
    with zipfile.ZipFile(zip_cesta, "w") as z:
        for jmeno, radky in soubory.items():
            t = io.StringIO()
            csv.writer(t, delimiter=";", lineterminator="\r\n").writerows([HLAVICKA, *radky])
            z.writestr(jmeno, t.getvalue().encode("cp1250"))
    db = os.path.join(slozka, "ruian.sqlite")
    ruian_import.postav(db, zip_cesta, min_adres=100)
    return db
