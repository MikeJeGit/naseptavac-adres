#!/usr/bin/env python3
"""Stáhne slovenské adresy z Registra adries MV SR (data.slovensko.sk, CC0 1.0) a postaví SQLite databázi pro našeptávač.

    python3 sk_adresy_import.py [výstup.sqlite] [už stažené CSV]

Zdroj: Národný katalóg otvorených dát (data.gov.sk / data.slovensko.sk), dataset „Adresy podľa krajov (csv)“,
ID b27f57f1-7e76-45e0-8968-631f9176b2e9, správce Ministerstvo vnútra SR, licence Creative Commons CC0 1.0 Universal.
Obnovuje se čtvrtletně, obsahuje i PSČ (přes 99,9 % adres).
"""
from __future__ import annotations

import csv
import json
import os
import re
import sqlite3
import sys
import urllib.request
from collections import Counter

import stazeni
from ruian_import import SCHEMA
from texty import slova_se_zkratkami

KATALOG_API = "https://data.slovensko.sk/datasets/search"
DATASET_ID = "b27f57f1-7e76-45e0-8968-631f9176b2e9"
# Odkaz na CSV přichází z odpovědi katalogu, proto se stahuje jen z úředních adres a přes HTTPS.
POVOLENE_SERVERY = {"data.slovensko.sk", "data.gov.sk"}
MAX_KATALOG = 5 * 2**20
MAX_CSV = 600 * 2**20  # celé Slovensko má kolem 160 MB
POCET_KRAJU = 8
HLAVICKY = {"User-Agent": "naseptavac-import/1.0"}
SLOUPCE = (
    "IDENTIFIKATOR", "KRAJ", "OKRES", "OBEC", "CAST_OBCE",
    "ULICA", "SUPISNE_CISLO", "ORIENTACNE_CISLO_CELE", "PSC",
)
_RIMSKA = {"I": "1", "II": "2", "III": "3", "IV": "4", "V": "5"}
_PRVNI_CISLO = re.compile(r"\d+")


def najdi_zdroj() -> tuple[list[str], str]:
    """Zjistí z oficiálního API data.slovensko.sk odkazy na CSV a datum aktualizace datasetu."""
    telo = json.dumps({
        "language": "sk", "page": 1, "pageSize": 1,
        "filters": {"id": [DATASET_ID]}, "requiredFacets": [],
    }).encode("utf-8")
    dotaz = urllib.request.Request(
        KATALOG_API, data=telo,
        headers={**HLAVICKY, "Content-Type": "application/json", "Accept": "application/json"},
    )
    with stazeni.otevri(dotaz, POVOLENE_SERVERY, 30) as r:
        data = json.loads(stazeni.precti(r, MAX_KATALOG))
    polozky = data.get("items") or []
    if not polozky:
        raise SystemExit("V katalogu data.slovensko.sk nebyl nalezen dataset Registra adries.")
    ds = polozky[0]
    stav = _datum_iso((ds.get("temporal") or {}).get("endDate") or ds.get("lastUpdated") or "")
    dist = ds.get("distributions") or []
    vsechny = [d.get("downloadUrl") for d in dist if d.get("downloadUrl") and "všetky" in (d.get("title") or "").lower()]
    if vsechny:
        return [vsechny[0]], stav
    kraje = [d.get("downloadUrl") for d in dist if d.get("downloadUrl")]
    if not kraje:
        raise SystemExit("Dataset Registra adries neobsahuje žádné odkazy ke stažení CSV.")
    if len(kraje) != POCET_KRAJU:
        raise SystemExit(f"Dataset Registra adries má odkazy na {len(kraje)} krajů místo {POCET_KRAJU}, databáze by nebyla celá.")
    return kraje, stav


def _datum_iso(text: str) -> str:
    m = re.search(r"(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})", text)
    if m:
        return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    m2 = re.search(r"(\d{4})-(\d{2})-(\d{2})", text)
    return m2.group(0) if m2 else ""


def stahni(cil: str) -> str:
    odkazy, stav = najdi_zdroj()
    cast = cil + ".part"
    try:
        _stahni_do(cast, odkazy)
        os.replace(cast, cil)
    finally:
        if os.path.exists(cast):
            os.remove(cast)
    return stav


def _stahni_do(cast: str, odkazy: list[str]) -> None:
    zapsano = 0
    hlavicka = None
    with open(cast, "wb") as vystup:
        for url in odkazy:
            print("stahuji", url, flush=True)
            with stazeni.otevri(urllib.request.Request(url, headers=HLAVICKY), POVOLENE_SERVERY, 180) as r:
                prvni_radek = r.readline(4096)
                prijato = len(prvni_radek)
                nazvy = prvni_radek.decode("utf-8-sig").strip()
                if hlavicka is None:
                    hlavicka = nazvy
                    vystup.write(prvni_radek)
                elif nazvy != hlavicka:
                    raise SystemExit(f"Soubor {url} má jiné sloupce než ostatní kraje.")
                konec = b"\n"
                while blok := r.read(1 << 20):
                    prijato += len(blok)
                    zapsano += len(blok)
                    if zapsano > MAX_CSV:
                        raise stazeni.Odmitnuto("Stahovaný soubor je podezřele velký, import končí.")
                    vystup.write(blok)
                    konec = blok[-1:]
                if konec != b"\n":
                    vystup.write(b"\n")  # ať se poslední adresa kraje neslepí s první adresou dalšího
                ohlaseno = r.headers.get("Content-Length")
                if ohlaseno and int(ohlaseno) != prijato:
                    raise stazeni.Odmitnuto(f"Stažení se přerušilo ({prijato} z {ohlaseno} bajtů), zkuste to znovu.")


def radky(csv_cesta: str):
    with open(csv_cesta, encoding="utf-8-sig", newline="") as f:
        cteni = csv.reader(f, delimiter=";")
        hlavicka = [h.strip() for h in next(cteni)]
        poradi = [hlavicka.index(s) for s in SLOUPCE]
        for r in cteni:
            if len(r) <= max(poradi):
                continue
            yield [r[i].strip() for i in poradi]


def _skupina_mesta(obec: str) -> str:
    """Bratislava a Košice jsou v Registri adries rozdělené po městských částech; váhu počítáme za celé město."""
    if obec.startswith("Bratislava-"):
        return "Bratislava"
    if obec.startswith("Košice-"):
        return "Košice"
    return obec


def _okres_navic(okres: str) -> str:
    """Pro 'Bratislava I' vrátí i 'Bratislava 1', aby fungovaly oba způsoby zápisu."""
    casti = okres.split()
    if len(casti) == 2 and casti[1] in _RIMSKA:
        return f"{okres} {casti[0]} {_RIMSKA[casti[1]]}"
    return okres


def misto(r: list[str]) -> tuple:
    """Ulice nebo část obce bez ulic: všechno, co mají domy společné."""
    _, kraj, okres, obec, cast, ulica, _, _, psc = r
    return kraj, okres, obec, cast or obec, ulica, psc


def dum(r: list[str]) -> tuple:
    ident, _, _, _, _, _, sup, ori, _ = r
    m_ori = _PRVNI_CISLO.match(ori)
    m_sup = _PRVNI_CISLO.match(sup)
    poradi = int(m_ori.group(0)) if m_ori else (int(m_sup.group(0)) if m_sup else 0)
    return poradi, ident, 0, sup, ori


def postav(vystup: str, csv_cesta: str, min_adres: int = 1_500_000, stav: str = "") -> int:
    """Postaví SQLite databázi vedle a na místo ji přesune až hotovou. Useknutý soubor chytí `min_adres` a počet krajů."""
    tmp = vystup + ".tmp"
    if os.path.exists(tmp):
        os.remove(tmp)
    db = sqlite3.connect(tmp)
    db.executescript("""
      PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;
      CREATE TABLE meta (klic TEXT PRIMARY KEY, hodnota TEXT NOT NULL);
      CREATE TABLE mista (id INTEGER PRIMARY KEY, ulice TEXT NOT NULL, cast TEXT NOT NULL, obec TEXT NOT NULL,
                          mesto TEXT NOT NULL, psc TEXT NOT NULL, kod_obce INTEGER NOT NULL, vaha INTEGER NOT NULL,
                          n_nazev TEXT NOT NULL, n_text TEXT NOT NULL);
      CREATE TABLE adresy (misto INTEGER NOT NULL, poradi INTEGER NOT NULL, kod TEXT NOT NULL, ev INTEGER NOT NULL,
                           cp TEXT NOT NULL, co TEXT NOT NULL, PRIMARY KEY (misto, poradi, kod)) WITHOUT ROWID;
      CREATE VIRTUAL TABLE hledani USING fts5(text, content='', tokenize='unicode61', prefix='2 3');
      CREATE VIRTUAL TABLE slovnik USING fts5vocab(hledani, row);
    """)
    v_skupine: Counter = Counter()
    obce_kody: dict[tuple[str, str, str], int] = {}
    klice: set[tuple] = set()
    celkem = 0
    for r in radky(csv_cesta):
        k = misto(r)
        klice.add(k)
        v_skupine[_skupina_mesta(k[2])] += 1
        obce_kody.setdefault((k[0], k[1], k[2]), len(obce_kody) + 1)
        celkem += 1
    if celkem < min_adres:
        db.close()
        os.remove(tmp)
        raise SystemExit(f"Jen {celkem} adres, soubor je nejspíš neúplný.")
    if (kraju := len({k[0] for k in klice})) != POCET_KRAJU:
        db.close()
        os.remove(tmp)
        raise SystemExit(f"V souboru jsou adresy z {kraju} krajů místo {POCET_KRAJU}, databáze by nebyla celá.")

    id_mista: dict[tuple, int] = {}
    for i, klic in enumerate(sorted(klice, key=lambda k: (-v_skupine[_skupina_mesta(k[2])], k)), 1):
        id_mista[klic] = i
        kraj, okres, obec, cast, ulica, psc = klic
        kod_obce = obce_kody[(kraj, okres, obec)]
        vaha = v_skupine[_skupina_mesta(obec)]
        n_nazev = " ".join(slova_se_zkratkami(ulica or cast, "SK"))
        okres_t = _okres_navic(okres)
        n_text = " ".join(dict.fromkeys(slova_se_zkratkami(f"{ulica} {cast} {obec} {okres_t} {psc}", "SK")))
        db.execute(
            "INSERT INTO mista VALUES (?,?,?,?,?,?,?,?,?,?)",
            (i, ulica, cast, obec, obec, psc, kod_obce, vaha, n_nazev, n_text),
        )
        db.execute("INSERT INTO hledani(rowid, text) VALUES (?,?)", (i, n_text))

    db.executemany(
        "INSERT OR IGNORE INTO adresy VALUES (?,?,?,?,?,?)",
        ((id_mista[misto(r)], *dum(r)) for r in radky(csv_cesta)),
    )
    pocet = db.execute("SELECT COUNT(*) FROM adresy").fetchone()[0]
    if not stav:
        m = re.search(r"(\d{2})_(\d{4})", os.path.basename(csv_cesta))
        stav = f"{m.group(2)}-{m.group(1)}" if m else ""
    db.execute("INSERT INTO hledani(hledani) VALUES ('optimize')")
    db.executemany("INSERT INTO meta VALUES (?,?)", [
        ("schema", str(SCHEMA)),
        ("zeme", "SK"),
        ("stav", stav),
        ("adres", str(pocet)),
        ("zdroj", "Register adries, MV SR, CC0 1.0"),
    ])
    db.commit()
    db.execute("VACUUM")
    db.close()
    os.replace(tmp, vystup)
    return pocet


def main(vystup: str = "data/ra_sk.sqlite", csv_cesta: str | None = None) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(vystup)), exist_ok=True)
    stazeny = vystup + ".csv"
    stav = ""
    if not csv_cesta:
        stav = stahni(stazeny)
    n = postav(vystup, csv_cesta or stazeny, stav=stav)
    if not csv_cesta:
        os.remove(stazeny)
    print(f"hotovo: {n} slovenských adres -> {vystup} ({os.path.getsize(vystup) // 2**20} MB)", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:3])
