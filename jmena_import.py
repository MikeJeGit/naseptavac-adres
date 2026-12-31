#!/usr/bin/env python3
"""Sestaví jmena.tsv z čistého korpusu (ČSÚ CC BY 4.0 + Wikidata CC0) a volitelně doplní cizí jména z Wikidat (CC0).

Použití:
    python3 jmena_import.py --korpus korpus_jmen.csv
    python3 jmena_import.py --korpus jmena_prijmeni.sqlite --stahni-cizi
    python3 jmena_import.py --korpus korpus_jmen.csv --cizi-soubor cizi_wikidata_raw.json
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sqlite3
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import stazeni

ZDE = Path(__file__).resolve().parent
UA = "NaseptavacJmenaImport/1.0"
SPARQL = "https://query.wikidata.org/sparql"
WIKIDATA_API = "https://www.wikidata.org/w/api.php"

# Jen latinka (včetně středoevropské, polské, německé a vietnamské diakritiky), jedno slovo bez číslic
_PLATNE_JMENO = re.compile(r"^[^\W\d_][^\W\d_'\-]{1,31}$")
_POVOLENE_PISMO = ("LATIN",)

# Nejčastější cizí komunity v ČR: Ukrajina, Vietnam, Polsko, Německo, Slovensko (Wikidata CC0)
CIZI_ZEME = [
    ("uk", "Q212", 120, 180, ("en", "mul", "cs")),
    ("vi", "Q881", 100, 120, ("en", "vi", "mul")),
    ("pl", "Q36", 120, 180, ("pl", "mul", "en")),
    ("de", "Q183", 120, 180, ("de", "mul", "en")),
    ("sk", "Q214", 800, 1500, ("sk", "cs", "mul", "en")),
]


def _je_latinka(s: str) -> bool:
    if not _PLATNE_JMENO.fullmatch(s) or not s[0].isupper():
        return False
    if "--" in s or "''" in s or s.endswith(("-", "'")):
        return False
    for ch in s:
        if ch in "-'":
            continue
        nazev = unicodedata.name(ch, "")
        if not any(p in nazev for p in _POVOLENE_PISMO):
            return False
    return True


def _bez_diakritiky_latinka(s: str) -> str:
    n = "".join(ch for ch in unicodedata.normalize("NFD", s) if not unicodedata.combining(ch))
    return n.replace("Đ", "D").replace("đ", "d").replace("Ł", "L").replace("ł", "l")


def _nacti_korpus(cesta: Path) -> list[dict]:
    if cesta.suffix.lower() == ".sqlite":
        conn = sqlite3.connect(str(cesta))
        try:
            radky = conn.execute(
                "SELECT jmeno, typ, pohlavi, obourodne, cetnost_csu, poradi_csu, cetnost_wd FROM jmena"
            ).fetchall()
        finally:
            conn.close()
        return [
            {
                "jmeno": r[0], "typ": r[1], "pohlavi": r[2], "obourodne": str(r[3]),
                "cetnost_csu": str(r[4]), "poradi_csu": "" if r[5] is None else str(r[5]), "cetnost_wd": str(r[6]),
            }
            for r in radky
        ]
    with cesta.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _get_json(url: str, accept: str = "application/json") -> dict:
    for pokus in range(6):
        try:
            req = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": UA})
            with stazeni.otevri(req, {"query.wikidata.org", "www.wikidata.org"}, 45) as r:
                return json.loads(stazeni.precti(r, 50 * 2**20))
        except urllib.error.HTTPError as e:
            cekat = int(e.headers.get("Retry-After", 3 * (pokus + 1))) if e.code == 429 else 2 * (pokus + 1)
            time.sleep(cekat)
        except Exception:
            time.sleep(2 * (pokus + 1))
    raise RuntimeError(f"Nepodařilo se stáhnout {url[:120]}")


def stahni_cizi_wikidata() -> dict:
    collected: dict[str, list[list]] = {}
    vsechna_qid: set[str] = set()
    for kod, cid, lk, lp, _ in CIZI_ZEME:
        for typ, prop, lim in [("krestni", "P735", lk), ("prijmeni", "P734", lp)]:
            q = (
                f"SELECT ?item (COUNT(?p) AS ?cnt) WHERE {{ ?p wdt:P27 wd:{cid} ; wdt:{prop} ?item . }} "
                f"GROUP BY ?item ORDER BY DESC(?cnt) LIMIT {lim}"
            )
            url = SPARQL + "?" + urllib.parse.urlencode({"query": q})
            radky = _get_json(url, "application/sparql-results+json")["results"]["bindings"]
            polozky = [[r["item"]["value"].rsplit("/", 1)[-1], int(r["cnt"]["value"])] for r in radky]
            collected[f"{kod}_{typ}"] = polozky
            vsechna_qid.update(x[0] for x in polozky)
            time.sleep(0.5)

    qids = sorted(vsechna_qid)
    entities: dict[str, dict] = {}
    for i in range(0, len(qids), 50):
        davka = qids[i : i + 50]
        url = WIKIDATA_API + "?" + urllib.parse.urlencode({
            "action": "wbgetentities", "ids": "|".join(davka),
            "props": "labels|claims", "languages": "cs|sk|en|de|pl|vi|mul", "format": "json",
        })
        data = _get_json(url)
        for k, ent in data.get("entities", {}).items():
            labels = {lg: v["value"] for lg, v in ent.get("labels", {}).items()}
            p31 = [
                c["mainsnak"]["datavalue"]["value"]["id"]
                for c in ent.get("claims", {}).get("P31", [])
                if isinstance(c.get("mainsnak", {}).get("datavalue", {}).get("value"), dict)
                and "id" in c["mainsnak"]["datavalue"]["value"]
            ]
            entities[k] = {"labels": labels, "P31": p31}
        time.sleep(1.1)
    return {"collected": collected, "entities": entities}


def _pohlavi_z_p31(p31: list[str], typ: str) -> str:
    if typ == "prijmeni":
        return "O"
    je_m = "Q12308941" in p31
    je_f = "Q11879590" in p31
    if "Q3409032" in p31 or (je_m and je_f):
        return "O"
    if je_m:
        return "M"
    if je_f:
        return "F"
    return "O"


def sestav(korpus_cesta: Path, vystup_cesta: Path, cizi_data: dict | None = None) -> dict[str, int]:
    zaznamy: dict[tuple[str, str], dict] = {}

    for r in _nacti_korpus(korpus_cesta):
        jmeno = r["jmeno"].strip()
        typ = r["typ"].strip()
        if typ not in ("krestni", "prijmeni") or not _je_latinka(jmeno):
            continue
        pohlavi = "O" if r.get("obourodne") == "1" else r["pohlavi"].strip()
        if pohlavi not in ("M", "F", "O"):
            pohlavi = "O"
        csu = int(r.get("cetnost_csu") or 0)
        poradi_s = (r.get("poradi_csu") or "").strip()
        wd = int(r.get("cetnost_wd") or 0)
        # Tabulky ČSÚ s celkovým pořadím (bez absolutního počtu narozených) přepočteme na orientační váhu
        if typ == "krestni":
            csu_vaha = csu * 2 if csu > 0 else (max(5, 300 - int(poradi_s)) if poradi_s.isdigit() else 0)
            cetnost = csu_vaha + wd
        else:
            cetnost = wd

        klic = (jmeno, typ)
        if klic in zaznamy:
            z = zaznamy[klic]
            if z["pohlavi"] != pohlavi:
                z["pohlavi"] = "O"
            z["cetnost"] = max(z["cetnost"], cetnost)
        else:
            zaznamy[klic] = {"jmeno": jmeno, "typ": typ, "pohlavi": pohlavi, "cetnost": cetnost, "puvod": {"cz"}}

    pridano_cizich = 0
    oznaceno_cizich = 0
    if cizi_data:
        entities = cizi_data.get("entities", {})
        collected = cizi_data.get("collected", {})
        jazyky_mapa = {kod: pref for kod, _, _, _, pref in CIZI_ZEME}
        for klic_kolekce, polozky in collected.items():
            kod, typ = klic_kolekce.split("_", 1)
            pref = jazyky_mapa.get(kod, ("en", "mul"))
            for qid, cnt in polozky:
                ent = entities.get(qid)
                if not ent:
                    continue
                labels = ent.get("labels", {})
                jmeno = next((labels[lg].strip() for lg in pref if lg in labels and _je_latinka(labels[lg].strip())), None)
                if not jmeno:
                    continue
                kandidati = [jmeno]
                # U vietnamských jmen se v českých formulářích běžně píše tvar bez vietnamské diakritiky
                if kod == "vi":
                    ascii_tvar = _bez_diakritiky_latinka(jmeno)
                    if ascii_tvar != jmeno and _je_latinka(ascii_tvar):
                        kandidati.append(ascii_tvar)
                pohlavi = _pohlavi_z_p31(ent.get("P31", []), typ)
                for jm in kandidati:
                    klic = (jm, typ)
                    if klic in zaznamy:
                        if kod not in zaznamy[klic]["puvod"]:
                            zaznamy[klic]["puvod"].add(kod)
                            oznaceno_cizich += 1
                    else:
                        zaznamy[klic] = {"jmeno": jm, "typ": typ, "pohlavi": pohlavi, "cetnost": int(cnt), "puvod": {kod}}
                        pridano_cizich += 1

    radky = sorted(
        zaznamy.values(),
        key=lambda x: (x["typ"], 0 if "cz" in x["puvod"] else 1, -x["cetnost"], x["jmeno"]),
    )
    with vystup_cesta.open("w", encoding="utf-8", newline="") as f:
        f.write("jmeno\ttyp\tpohlavi\tcetnost\tpuvod\n")
        for r in radky:
            puvod = ",".join(sorted(r["puvod"], key=lambda p: (0 if p == "cz" else 1, p)))
            f.write(f"{r['jmeno']}\t{r['typ']}\t{r['pohlavi']}\t{r['cetnost']}\t{puvod}\n")

    k_n = sum(1 for r in radky if r["typ"] == "krestni")
    p_n = sum(1 for r in radky if r["typ"] == "prijmeni")
    return {"celkem": len(radky), "krestni": k_n, "prijmeni": p_n, "pridano_cizich": pridano_cizich, "oznaceno_cizich": oznaceno_cizich}


def stahni_sk_wikidata(lim_krestni: int = 800, lim_prijmeni: int = 1500) -> dict:
    """Stáhne slovenské křestní jména a příjmení z Wikidat (CC0 1.0, občanství SR wd:Q214)."""
    collected: dict[str, list[list]] = {}
    vsechna_qid: set[str] = set()
    for typ, prop, lim, min_cnt in [("krestni", "P735", lim_krestni, 2), ("prijmeni", "P734", lim_prijmeni, 2)]:
        q = (
            f"SELECT ?item (COUNT(?p) AS ?cnt) WHERE {{ ?p wdt:P27 wd:Q214 ; wdt:{prop} ?item . }} "
            f"GROUP BY ?item HAVING (COUNT(?p) >= {min_cnt}) ORDER BY DESC(?cnt) LIMIT {lim}"
        )
        url = SPARQL + "?" + urllib.parse.urlencode({"query": q})
        radky = _get_json(url, "application/sparql-results+json")["results"]["bindings"]
        polozky = [[r["item"]["value"].rsplit("/", 1)[-1], int(r["cnt"]["value"])] for r in radky]
        collected[f"sk_{typ}"] = polozky
        vsechna_qid.update(x[0] for x in polozky)
        time.sleep(0.5)

    qids = sorted(vsechna_qid)
    entities: dict[str, dict] = {}
    for i in range(0, len(qids), 50):
        davka = qids[i : i + 50]
        url = WIKIDATA_API + "?" + urllib.parse.urlencode({
            "action": "wbgetentities", "ids": "|".join(davka),
            "props": "labels|claims", "languages": "sk|cs|mul|en", "format": "json",
        })
        data = _get_json(url)
        for k, ent in data.get("entities", {}).items():
            labels = {lg: v["value"] for lg, v in ent.get("labels", {}).items()}
            p31 = [
                c["mainsnak"]["datavalue"]["value"]["id"]
                for c in ent.get("claims", {}).get("P31", [])
                if isinstance(c.get("mainsnak", {}).get("datavalue", {}).get("value"), dict)
                and "id" in c["mainsnak"]["datavalue"]["value"]
            ]
            entities[k] = {"labels": labels, "P31": p31}
        time.sleep(0.6)
    return {"collected": collected, "entities": entities}


def dopln_sk_do_tsv(tsv_cesta: Path, sk_data: dict) -> dict[str, int]:
    """Sloučí slovenská jména z Wikidat (CC0) do existujícího jmena.tsv bez zásahu do českých údajů.

    Nové řádky dostanou původ `jen-sk`: nabízejí se jen ve slovenském režimu, takže české návrhy zůstávají stejné.
    """
    zaznamy: dict[tuple[str, str], dict] = {}
    if tsv_cesta.exists():
        with tsv_cesta.open(encoding="utf-8") as f:
            next(f, None)
            for radek in f:
                casti = radek.rstrip("\n").split("\t")
                if len(casti) < 5:
                    continue
                jm, typ, poh, cet_s, puv_s = casti
                zaznamy[(jm, typ)] = {
                    "jmeno": jm, "typ": typ, "pohlavi": poh,
                    "cetnost": int(cet_s), "puvod": set(puv_s.split(",")),
                }
    # ASCII klíče stávajících českých jmen pro odfiltrování okrajových cizích variant s jinou diakritikou (např. Tomás vs Tomáš)
    max_cz_podle_klice: dict[tuple[str, str], int] = {}
    for (jm, typ), z in zaznamy.items():
        if "cz" in z["puvod"]:
            k_ascii = (_bez_diakritiky_latinka(jm).lower(), typ)
            max_cz_podle_klice[k_ascii] = max(max_cz_podle_klice.get(k_ascii, 0), z["cetnost"])

    entities = sk_data.get("entities", {})
    collected = sk_data.get("collected", {})
    pref = ("sk", "cs", "mul", "en")
    pridano = 0
    oznaceno = 0
    for klic_kolekce, polozky in collected.items():
        _, typ = klic_kolekce.split("_", 1)
        for qid, cnt in polozky:
            if int(cnt) < 2:
                continue
            ent = entities.get(qid)
            if not ent:
                continue
            labels = ent.get("labels", {})
            jmeno = next((labels[lg].strip() for lg in pref if lg in labels and _je_latinka(labels[lg].strip())), None)
            if not jmeno:
                continue
            pohlavi = _pohlavi_z_p31(ent.get("P31", []), typ)
            klic = (jmeno, typ)
            if klic in zaznamy:
                if not {"sk", "jen-sk"} & zaznamy[klic]["puvod"]:
                    zaznamy[klic]["puvod"].add("sk")
                    oznaceno += 1
            else:
                # Okrajová cizí diakritická varianta u jinak velmi častého jména (Tomás 7 vs Tomáš 3000+) by kazila opravu překlepů
                k_ascii = (_bez_diakritiky_latinka(jmeno).lower(), typ)
                if jmeno.lower() != k_ascii[0] and max_cz_podle_klice.get(k_ascii, 0) >= int(cnt) * 50:
                    continue
                zaznamy[klic] = {"jmeno": jmeno, "typ": typ, "pohlavi": pohlavi, "cetnost": int(cnt), "puvod": {"jen-sk"}}
                pridano += 1

    radky = sorted(
        zaznamy.values(),
        key=lambda x: (x["typ"], 0 if "cz" in x["puvod"] else 1, -x["cetnost"], x["jmeno"]),
    )
    vystup = ["jmeno\ttyp\tpohlavi\tcetnost\tpuvod\n"]
    for r in radky:
        puvod = ",".join(sorted(r["puvod"], key=lambda p: (0 if p == "cz" else 1, p)))
        vystup.append(f"{r['jmeno']}\t{r['typ']}\t{r['pohlavi']}\t{r['cetnost']}\t{puvod}\n")
    stazeni.zapis(tsv_cesta, "".join(vystup))
    sk_k = sum(1 for r in radky if {"sk", "jen-sk"} & r["puvod"] and r["typ"] == "krestni")
    sk_p = sum(1 for r in radky if {"sk", "jen-sk"} & r["puvod"] and r["typ"] == "prijmeni")
    return {"celkem": len(radky), "pridano": pridano, "oznaceno": oznaceno, "sk_krestni": sk_k, "sk_prijmeni": sk_p}


def main() -> None:
    ap = argparse.ArgumentParser(description="Import databáze křestních jmen a příjmení do jmena.tsv.")
    ap.add_argument("--korpus", type=Path, help="Cesta ke korpus_jmen.csv nebo jmena_prijmeni.sqlite")
    ap.add_argument("--vystup", type=Path, default=ZDE / "jmena.tsv", help="Výstupní soubor (výchozí jmena.tsv)")
    ap.add_argument("--cizi-soubor", type=Path, help="Volitelný JSON se staženými cizími jmény z Wikidat (CC0)")
    ap.add_argument("--stahni-cizi", action="store_true", help="Stáhnout nejčastější uk/vi/pl/de/sk jména živě z Wikidat (CC0)")
    ap.add_argument("--dopln-sk", action="store_true", help="Doplnit do existujícího jmena.tsv slovenské křestní jména a příjmení z Wikidat (CC0)")
    args = ap.parse_args()

    if args.dopln_sk:
        sk_data = json.loads(args.cizi_soubor.read_text(encoding="utf-8")) if args.cizi_soubor else stahni_sk_wikidata()
        stat = dopln_sk_do_tsv(args.vystup, sk_data)
        print(
            f"hotovo: {stat['celkem']} záznamů celkem, SK: {stat['sk_krestni']} křestních a {stat['sk_prijmeni']} příjmení "
            f"(+{stat['pridano']} nových, +{stat['oznaceno']} označených)"
        )
        return

    if not args.korpus:
        ap.error("Vyžaduje --korpus nebo --dopln-sk")

    cizi = None
    if args.cizi_soubor:
        cizi = json.loads(args.cizi_soubor.read_text(encoding="utf-8"))
    elif args.stahni_cizi:
        cizi = stahni_cizi_wikidata()

    stat = sestav(args.korpus, args.vystup, cizi)
    print(f"hotovo: {stat['celkem']} záznamů ({stat['krestni']} křestních, {stat['prijmeni']} příjmení, +{stat['pridano_cizich']} nových cizích)")


if __name__ == "__main__":
    main()
