#!/usr/bin/env python3
"""Stáhne adresy z RÚIAN (otevřená data ČÚZK, CC BY 4.0) a postaví z nich SQLite databázi pro našeptávač.

    python3 ruian_import.py [výstup.sqlite] [už stažený ZIP]

Data vycházejí jednou měsíčně. Popis CSV: https://vdp.cuzk.gov.cz/vymenny_format/csv/ad-csv-struktura.pdf

V databázi jsou dvě tabulky: `mista` (ulice nebo část obce bez ulic, řádově statisíce řádků) a `adresy` (čísla domů, miliony
řádků). Fulltext je jen nad místy, seřazenými od největší obce, takže Praha vyjde před Pískem a hledání je rychlé.
"""
from __future__ import annotations

import csv
import io
import os
import re
import sqlite3
import sys
import urllib.request
import zipfile
from collections import Counter

import stazeni
from texty import slova_se_zkratkami

SCHEMA = 2
FEED = "https://atom.cuzk.cz/RUIAN-CSV-ADR-ST/datasetFeeds/CZ-00025712-CUZK_RUIAN-CSV-ADR-ST_1.xml"
SERVERY = {"atom.cuzk.cz", "vdp.cuzk.gov.cz"}
NEJVIC = 500 * 2**20
ZIP_URL = re.compile(r'href="(https://vdp\.cuzk\.gov\.cz/vymenny_format/csv/\d{8}_OB_ADR_csv\.zip)"')
SLOUPCE = ("Kód ADM", "Kód obce", "Název obce", "Název MOMC", "Název obvodu Prahy", "Název části obce", "Název ulice",
           "Typ SO", "Číslo domovní", "Číslo orientační", "Znak čísla orientačního", "PSČ")


def stahni(cil: str) -> None:
    nalez = ZIP_URL.search(stazeni.stahni(FEED, SERVERY, 5 * 2**20).decode())
    if not nalez:
        raise SystemExit("Ve zdroji ČÚZK není odkaz na ZIP s adresami, zkontrolujte " + FEED)
    print("stahuji", nalez.group(1), flush=True)
    cast = cil + ".part"
    prijato = 0
    try:
        with stazeni.otevri(urllib.request.Request(nalez.group(1)), SERVERY, 60) as r, open(cast, "wb") as f:
            while blok := r.read(1 << 20):
                prijato += len(blok)
                if prijato > NEJVIC:
                    raise stazeni.Odmitnuto("Stahovaný soubor je podezřele velký, import končí.")
                f.write(blok)
            ohlaseno = r.headers.get("Content-Length")
        if ohlaseno and int(ohlaseno) != prijato:
            raise stazeni.Odmitnuto(f"Stažení se přerušilo ({prijato} z {ohlaseno} bajtů), zkuste to znovu.")
        os.replace(cast, cil)
    finally:
        if os.path.exists(cast):
            os.remove(cast)


def radky(z: zipfile.ZipFile):
    for jmeno in z.namelist():
        if not jmeno.endswith(".csv"):
            continue
        with z.open(jmeno) as f:
            cteni = csv.reader(io.TextIOWrapper(f, encoding="cp1250", newline=""), delimiter=";")
            hlavicka = next(cteni)
            poradi = [hlavicka.index(s) for s in SLOUPCE]
            for r in cteni:
                yield [r[i] for i in poradi]


def misto(r: list[str]) -> tuple:
    """Ulice nebo část obce bez ulic: všechno, co mají domy společné."""
    _, kod_obce, obec, momc, obvod, cast, ulice, _, _, _, _, psc = r
    return kod_obce, obec, momc, obvod, cast, ulice, psc


def dum(r: list[str]) -> tuple:
    ev, cp, co, znak = int(r[7] == "č.ev."), r[8], r[9], r[10]
    return int(co or cp or 0) + 100_000 * ev, int(r[0]), ev, cp, co + znak  # čísla evidenční (chaty) až za domy


def postav(vystup: str, zip_cesta: str, min_adres: int = 2_000_000) -> int:
    """Postaví databázi vedle a na místo ji přesune až hotovou. Pojistka `min_adres` chytí useknutý soubor."""
    tmp = vystup + ".tmp"
    if os.path.exists(tmp):
        os.remove(tmp)
    db = sqlite3.connect(tmp)
    db.executescript("""
      PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;
      CREATE TABLE meta (klic TEXT PRIMARY KEY, hodnota TEXT NOT NULL);
      -- id jde od největší obce, pořadí ve fulltextu je tím rovnou pořadí podle významu
      CREATE TABLE mista (id INTEGER PRIMARY KEY, ulice TEXT NOT NULL, cast TEXT NOT NULL, obec TEXT NOT NULL,
                          mesto TEXT NOT NULL, psc TEXT NOT NULL, kod_obce INTEGER NOT NULL, vaha INTEGER NOT NULL,
                          n_nazev TEXT NOT NULL, n_text TEXT NOT NULL);
      CREATE TABLE adresy (misto INTEGER NOT NULL, poradi INTEGER NOT NULL, kod INTEGER NOT NULL, ev INTEGER NOT NULL,
                           cp TEXT NOT NULL, co TEXT NOT NULL, PRIMARY KEY (misto, poradi, kod)) WITHOUT ROWID;
      CREATE VIRTUAL TABLE hledani USING fts5(text, content='', tokenize='unicode61', prefix='2 3');
      CREATE VIRTUAL TABLE slovnik USING fts5vocab(hledani, row);
    """)
    with zipfile.ZipFile(zip_cesta) as z:
        # Soubor se čte dvakrát, aby se tři miliony adres nemusely vejít do paměti.
        v_obci: Counter = Counter()
        klice = set()
        for r in radky(z):
            klice.add(misto(r))
            v_obci[r[1]] += 1
        id_mista = {}
        for i, klic in enumerate(sorted(klice, key=lambda k: (-v_obci[k[0]], k)), 1):
            id_mista[klic] = i
            kod_obce, obec, momc, obvod, cast, ulice, psc = klic
            n_nazev = " ".join(slova_se_zkratkami(ulice or cast))
            n_text = " ".join(dict.fromkeys(slova_se_zkratkami(f"{ulice} {cast} {obec} {obvod} {momc} {psc}")))
            db.execute("INSERT INTO mista VALUES (?,?,?,?,?,?,?,?,?,?)",
                       (i, ulice, cast, obec, obvod or obec, psc, int(kod_obce), v_obci[kod_obce], n_nazev, n_text))
            db.execute("INSERT INTO hledani(rowid, text) VALUES (?,?)", (i, n_text))
        db.executemany("INSERT INTO adresy VALUES (?,?,?,?,?,?)", ((id_mista[misto(r)], *dum(r)) for r in radky(z)))
        prvni_csv = next((j for j in z.namelist() if j.endswith(".csv")), "")
        stav = re.search(r"(\d{4})(\d{2})(\d{2})_OB", prvni_csv)
    n = sum(v_obci.values())
    if n < min_adres:
        raise SystemExit(f"Jen {n} adres, soubor je nejspíš neúplný.")
    db.execute("INSERT INTO hledani(hledani) VALUES ('optimize')")
    db.executemany("INSERT INTO meta VALUES (?,?)", [
        ("schema", str(SCHEMA)), ("stav", "-".join(stav.groups()) if stav else ""), ("adres", str(n)),
        ("zdroj", "RÚIAN, ČÚZK, CC BY 4.0")])
    db.commit()
    db.execute("VACUUM")
    db.close()
    os.replace(tmp, vystup)
    return n


def main(vystup: str = "data/ruian.sqlite", zip_cesta: str | None = None) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(vystup)), exist_ok=True)
    stazeny = vystup + ".zip"
    if not zip_cesta:
        stahni(stazeny)
    n = postav(vystup, zip_cesta or stazeny)
    if not zip_cesta:
        os.remove(stazeny)
    print(f"hotovo: {n} adres -> {vystup} ({os.path.getsize(vystup) // 2**20} MB)", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:3])
