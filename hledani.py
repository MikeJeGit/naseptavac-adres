"""Hledání adres: každé slovo od začátku, bez diakritiky, s opravou překlepů, řazené podle velikosti obce."""
from __future__ import annotations

import math
import re
import sqlite3
import threading
import weakref
from bisect import bisect_left
from functools import lru_cache
from itertools import combinations

from ruian_import import SCHEMA
from texty import bez_diakritiky, rozsir_zkratku, slova

ZBYTECNA = {"ulice", "ul", "obec", "mesto", "psc", "okres"}
ZBYTECNA_SK = ZBYTECNA | {"ulica"}
# „č. p. 42“, „č. ev. 10“, „č. 5“: číslo za zkratkou je vždy číslo domu, ne třeba Praha 10
_OZNACENE = re.compile(r"\b(?:c\.?\s*(?:(ev)|[po])?|(ev)\.\s*c)\b\.?\s*(?=(\d+))")
# Slovensky navíc „s. č. 42“ (súpisné číslo) a „o. č. 5“ (orientačné číslo)
_OZNACENE_SK = re.compile(r"\b(?:c\.?\s*(?:(ev)|[pos])?|(ev)\.\s*c|[so]\.\s*c)\b\.?\s*(?=(\d+))")
# Číslo, u kterého je napsané, že je popisné (súpisné), nebo orientační. Pro jistou adresu na tom záleží.
_JEN_CP = re.compile(r"\b(?:c\.?\s*p|s\.\s*c)\b\.?\s*(\d+)")
_JEN_CO = re.compile(r"\b(?:c\.?\s*o|o\.\s*c)\b\.?\s*(\d+)")
MIST_NA_DOTAZ = 2000
MIST_S_CISLEM = 600


def psc_fmt(psc: str) -> str:
    return f"{psc[:3]} {psc[3:]}" if len(psc) == 5 else psc


def povolene_chyby(slovo: str) -> int:
    return 0 if len(slovo) < 4 else 1 if len(slovo) < 8 else 2


def podobna_slova(slovo: str, slovnik: list[str], chyb: int) -> list[tuple[str, int, bool]]:
    """Slova ze seřazeného slovníku do `chyb` chyb (Damerau-Levenshtein): (slovo, chyb, je to jen začátek slova).

    Slovník se prochází po společných začátcích. Jakmile začátek nemůže vyjít, přeskočí se půlením celá skupina.
    """
    n = len(slovo)
    nalez: list[tuple[str, int, bool]] = []
    tabulka = [list(range(n + 1))]  # řádek i = vzdálenosti od prvních i písmen aktuálního slova
    zacatky = [n]                   # nejmenší vzdálenost celého `slovo` od začátků aktuálního slova
    predchozi = ""
    i = 0
    while i < len(slovnik):
        s = slovnik[i]
        spolecne = 0
        for a, b in zip(s, predchozi):
            if a != b:
                break
            spolecne += 1
        spolecne = min(spolecne, len(tabulka) - 1)
        del tabulka[spolecne + 1:], zacatky[spolecne + 1:]
        predchozi = s
        slepa = False
        for d in range(spolecne + 1, len(s) + 1):
            nad, z = tabulka[d - 1], s[d - 1]
            radek = [d]
            for j in range(1, n + 1):
                v = min(nad[j] + 1, radek[j - 1] + 1, nad[j - 1] + (z != slovo[j - 1]))
                if d > 1 and j > 1 and z == slovo[j - 2] and s[d - 2] == slovo[j - 1]:
                    v = min(v, tabulka[d - 2][j - 2] + 1)
                radek.append(v)
            tabulka.append(radek)
            zacatky.append(min(zacatky[-1], radek[n]))
            if min(radek) > chyb and min(nad) > chyb and zacatky[-1] > chyb:
                i = bisect_left(slovnik, s[:d] + "{", i)  # „{“ je v ASCII hned za „z“
                slepa = True
                break
        if slepa:
            continue
        cele = tabulka[len(s)][n]
        if cele <= chyb:
            nalez.append((s, cele, False))
        elif zacatky[-1] <= chyb:
            nalez.append((s, zacatky[-1], True))
        i += 1
    return nalez


class Hledac:
    def __init__(self, cesta: str):
        self.cesta = cesta
        self._zamek = threading.Lock()
        self._conn = sqlite3.connect(f"file:{self.cesta}?mode=ro&immutable=1", uri=True, check_same_thread=False)
        self._finalizer = weakref.finalize(self, self._conn.close)
        try:
            self.meta = dict(self._conn.execute("SELECT klic, hodnota FROM meta"))
            if self.meta.get("schema") != str(SCHEMA):
                raise ValueError("databáze je z jiné verze, sestavte ji znovu přes ruian_import.py")
            pocty = {t: n for t, n in self._conn.execute("SELECT term, doc FROM slovnik") if t.isalpha() and t.isascii()}
        except Exception:
            self.close()
            raise
        self.slovnik = sorted(pocty)
        self.pocty = pocty
        self.zeme = self.meta.get("zeme", "CZ").upper()
        self.zbytecna = ZBYTECNA_SK if self.zeme == "SK" else ZBYTECNA
        self.oznacene = _OZNACENE_SK if self.zeme == "SK" else _OZNACENE
        self.opravy = lru_cache(maxsize=2048)(self._opravy)

    def _db(self) -> sqlite3.Connection:
        return self._conn

    def close(self) -> None:
        self._finalizer()

    def __enter__(self) -> Hledac:
        return self

    def __exit__(self, *args) -> None:
        self.close()

    def zname(self, slovo: str) -> bool:
        i = bisect_left(self.slovnik, slovo)
        return i < len(self.slovnik) and self.slovnik[i].startswith(slovo)

    def _opravy(self, slovo: str) -> tuple[tuple[str, int], ...]:
        for chyb in range(1, povolene_chyby(slovo) + 1):  # dvě chyby se hledají dýl, zkusí se až když jedna nestačí
            nalez = [x for x in podobna_slova(slovo, self.slovnik, chyb) if x[1] > 0]
            if nalez:
                nalez.sort(key=lambda x: (x[1], x[2], -self.pocty[x[0]]))
                return tuple((s, d) for s, d, _ in nalez[:8])
        return ()

    def moznosti(self, slovo: str, opravovat: bool, bez_oprav: bool = False) -> list[tuple[str, float]]:
        """Podoby slova, které se smí najít, a trest za každou."""
        m = [(slovo, 0.0)]
        for roz in rozsir_zkratku(slovo, self.zeme):
            if roz != slovo and (roz, 0.0) not in m:
                m.append((roz, 0.0))
        if not bez_oprav and (opravovat or not any(self.zname(s) for s, _ in m)):
            m += [(s, 3.0 * d) for s, d in self.opravy(slovo)]
        return m

    def mista(self, slova_dotazu: list[list[tuple[str, float]]], cisla: tuple[str, ...], limit: int = MIST_NA_DOTAZ) -> list[tuple[float, tuple]]:
        """Ulice a obce, kde je každé slovo i každé číslo z `cisla` (Praha 5, 28. října, PSČ). Vrací (skóre, řádek)."""
        cast = ["(" + " OR ".join(f'"{s}"*' for s, _ in m) + ")" for m in slova_dotazu]
        presne = ["(" + " OR ".join(f'"{s}"' for s, _ in m) + ")" for m in slova_dotazu]
        c = [f'"{x}"*' if len(x) >= 3 else f'"{x}"' for x in cisla]
        nalez: dict[int, tuple] = {}
        with self._zamek:
            for dotaz in (presne + c, cast + c):  # přesná slova zvlášť, ať je nevytlačí začátky slov z velkých měst
                for r in self._db().execute(
                    "SELECT m.id, m.ulice, m.cast, m.obec, m.mesto, m.psc, m.kod_obce, m.vaha, m.n_nazev, m.n_text "
                    "FROM hledani h JOIN mista m ON m.id = h.rowid WHERE hledani MATCH ? ORDER BY h.rowid LIMIT ?",
                    (" AND ".join(dotaz), limit),
                ):
                    nalez[r[0]] = r
        return sorted(((self.skore(r, slova_dotazu, cisla), r) for r in nalez.values()), key=lambda x: (-x[0], x[1][0]))

    @staticmethod
    def skore(r: tuple, slova_dotazu: list[list[tuple[str, float]]], cisla: tuple[str, ...]) -> float:
        nazev, text = r[8].split(), r[9].split()
        body = 2 * math.log10(r[7])  # velikost obce: Praha 10, okresní město 8, vesnice 4
        v_nazvu = 0
        for m in slova_dotazu:
            nej = -99.0
            for s, trest in m:
                if s in text:
                    nej = max(nej, 5 / len(slova_dotazu) - trest)
                elif any(t.startswith(s) for t in text):
                    nej = max(nej, -trest)
            body += nej
            v_nazvu += any(s in nazev for s, _ in m)
        body += 1.5 * min(1.0, (v_nazvu + sum(c in nazev for c in cisla)) / len(nazev)) if nazev else 0
        return body + 5 * len(cisla)  # číslo v názvu (Praha 5, 28. října) má přednost před číslem domu

    def adresy_mista(self, misto: int, cisla: tuple[str, ...], limit: int, jen_evidencni: bool = False) -> list[tuple[float, tuple]]:
        """Domy v ulici podle čísla popisného, orientačního nebo obou (705/16 i 16/705)."""
        sql = "SELECT poradi, kod, ev, cp, co FROM adresy WHERE misto = ?"
        par: list = [misto]
        if jen_evidencni:
            sql += " AND ev = 1"
        if len(cisla) == 1:
            sql += " AND (cp LIKE ? OR co LIKE ?)"
            par += [cisla[0] + "%"] * 2
        elif len(cisla) == 2:
            a, b = (c + "%" for c in cisla)
            sql += " AND ((cp LIKE ? AND co LIKE ?) OR (cp LIKE ? AND co LIKE ?))"
            par += [a, b, b, a]
        vysledek = []
        with self._zamek:
            radky = self._db().execute(sql + " LIMIT ?", (*par, limit if not cisla else 1000)).fetchall()
        for r in radky:
            dum = (r[3], r[4].lower())
            vysledek.append((4.0 * sum(c in dum for c in cisla) + (cisla == dum) - 0.5 * r[2], r))
        vysledek.sort(key=lambda x: (-x[0], x[1][0]))
        return vysledek[:limit]

    def hledej(self, dotaz: str, limit: int = 7) -> list[dict]:
        for opravovat in (False, True):
            nalez = self._hledej_se_skore(dotaz, limit, opravovat=opravovat)
            if nalez:
                pridat_zemi = self.zeme != "CZ"
                return self._vyber(nalez, limit, zeme=self.zeme if pridat_zemi else None)
        return []

    def presne(self, dotaz: str, limit: int = 50) -> list[tuple[tuple, tuple]]:
        """Domy, na které dotaz sedí beze zbytku, tedy bez oprav, začátků slov a odhadů.

        Hledá v celé databázi, ne jen mezi nejlepšími návrhy. Jediný výsledek proto znamená jedinou takovou adresu.
        """
        rozbor = self._rozeber(dotaz, slov=20, cisel=7)
        text = bez_diakritiky(dotaz)
        if rozbor is None or len(slova(text)) > 20 or len(re.findall(r"\d+", text)) > 7:
            return []  # co se do rozboru nevešlo, to by se nezkontrolovalo
        tokeny, sady, cisla_domu, jen_evidencni = rozbor
        jen_cp, jen_co = set(_JEN_CP.findall(text)), set(_JEN_CO.findall(text))
        pismena = [[s for s, _ in self.moznosti(t, False, bez_oprav=True)]
                   for t in tokeny if t not in self.zbytecna and not t[0].isdigit()]
        nalez: dict[int | str, tuple[tuple, tuple]] = {}
        for cisla in sady:
            for kolik in range(max(0, len(cisla) - 2), len(cisla)):  # jedno nebo dvě čísla jsou dům, zbytek patří k místu
                for vyber in combinations(range(len(cisla)), kolik):
                    do_mista = [cisla[i] for i in vyber]
                    domu = [c for i, c in enumerate(cisla) if i not in vyber]
                    if not (pismena or do_mista) or cisla_domu & set(do_mista):
                        continue
                    podminky = ["(" + " OR ".join(f'"{s}"' for s in m) + ")" for m in pismena] + [f'"{c}"' for c in do_mista]
                    a, b = domu[0], domu[-1]
                    sql = ("SELECT m.id, m.ulice, m.cast, m.obec, m.mesto, m.psc, m.kod_obce, m.vaha, m.n_nazev, m.n_text, "
                           "a.poradi, a.kod, a.ev, a.cp, a.co FROM hledani h JOIN mista m ON m.id = h.rowid "
                           "JOIN adresy a ON a.misto = m.id WHERE hledani MATCH ? AND ")
                    if len(domu) == 1:
                        sql += "(a.cp = ? OR lower(a.co) = ?)"
                        par = [a, a]
                    else:
                        sql += "((a.cp = ? AND lower(a.co) = ?) OR (a.cp = ? AND lower(a.co) = ?))"
                        par = [a, b, b, a]
                    with self._zamek:
                        radky = self._db().execute(f"{sql} ORDER BY h.rowid", (" AND ".join(podminky), *par)).fetchall()
                    for r in radky:
                        m, d = r[:10], r[10:]
                        if (jen_evidencni and not d[2]) or (jen_cp and d[2]):
                            continue
                        if jen_cp - {d[3]} or jen_co - {re.sub(r"\D", "", d[4])} or not self._sedi(tokeny, m, d[3], d[4].lower()):
                            continue
                        nalez[d[1]] = (m, d)
                        if len(nalez) >= limit:
                            return list(nalez.values())
        if len(nalez) == 1:  # část obce se stejným názvem, jaký má i jiná obec, sama o sobě nestačí
            m = next(iter(nalez.values()))[0]
            s_obci = set(slova(m[3])) <= set(tokeny) or m[5] in "".join(tokeny)
            if not s_obci and set(slova(m[2])) <= set(tokeny):
                with self._zamek:
                    if self._db().execute("SELECT 1 FROM mista WHERE obec = ? LIMIT 1", (m[2],)).fetchone():
                        return []
        return list(nalez.values())

    def _sedi(self, tokeny: list[str], m: tuple, cp: str, co: str) -> bool:
        """Jde dotaz celý složit z úplných názvů ulice, části a obce, z PSČ a z čísla domu, aby žádné slovo nezbylo?

        „Hustopeče“ proto nejsou Hustopeče nad Bečvou a „Horní 1, Loděnice“ není Horní Loděnice. Neúplný název stačí jen s PSČ.
        """
        psc, text = m[5], m[9].split()
        pred_psc = text[:text.index(psc)] if psc in text else []  # končí obcí a městskou částí: „plzen 3“, „brno stred“
        s_psc = psc in tokeny or any(tokeny[i:i + 2] == [psc[:3], psc[3:]] for i in range(len(tokeny)))
        nazvy = [(druh, slova(n)) for druh, n in (("ulice", m[1]), ("cast", m[2]), ("obec", m[3]), ("obec", m[4])) if n]
        if self.zeme == "SK":  # „Bratislava-Staré Mesto“ lidé píšou i jen jako Bratislava
            nazvy += [("obec", n[:1]) for _, n in nazvy if n[0] in ("bratislava", "kosice")]
        if m[2] == m[3]:
            nazvy.append(("cast", slova(m[3])))

        def stejne(a: str, b: str) -> bool:
            return a == b or b in rozsir_zkratku(a, self.zeme) or a in rozsir_zkratku(b, self.zeme)

        @lru_cache(maxsize=None)  # bez paměti by opakovaná slova v dotazu trvala exponenciálně dlouho
        def slozit(i: int, pouzito: frozenset) -> bool:
            if i == len(tokeny):  # číslo orientační a číslo v jiné části obce bez ulice nic neurčují
                return "ulice" in pouzito and bool({"cp", "co"} & pouzito) or {"cast", "cp"} <= pouzito
            kroky: set[tuple[int, str]] = set()
            if tokeny[i] in ("ul", "ulice", "ulica", "psc", "obec", psc):
                kroky.add((1, ""))
            if tokeny[i:i + 2] == [psc[:3], psc[3:]]:
                kroky.add((2, ""))
            for druh, n in nazvy:
                shoda = 0
                while shoda < len(n) and i + shoda < len(tokeny) and stejne(tokeny[i + shoda], n[shoda]):
                    shoda += 1
                if shoda == len(n) or (s_psc and shoda and druh != "ulice"):
                    kroky.add((shoda, druh))
                    if druh == "obec":
                        kroky |= {(d, druh) for d in range(shoda + 1, 8) if len(tokeny[i:i + d]) == d and tokeny[i:i + d] == pred_psc[-d:]}
            kroky |= {(1, d) for d, c in (("cp", cp), ("co", co)) if c and tokeny[i] == c and d not in pouzito}
            return any(slozit(i + delka, pouzito | {druh}) for delka, druh in kroky)

        return slozit(0, frozenset())

    def _rozeber(self, dotaz: str, slov: int = 8, cisel: int = 4) -> tuple[list[str], list[list[str]], set[str], bool] | None:
        """Rozdělí dotaz na slova, možné sady čísel, čísla označená jako domovní a příznak čísla evidenčního."""
        text = bez_diakritiky(dotaz)
        znacky = self.oznacene.findall(text)
        jen_evidencni = any(z[0] or z[1] for z in znacky)
        cisla_domu = {z[2] for z in znacky}
        text = self.oznacene.sub(" ", text)
        text = re.sub(r"([a-z]{3})(\d)", r"\1 \2", text)  # „Dlouha5“
        tokeny = slova(text)[:slov]
        if len("".join(tokeny)) < 3:
            return None
        uziti = self._uziti(tokeny)
        cisla = [t for t in uziti if t[0].isdigit()][:cisel]
        sady = [cisla]
        psc = re.search(r"\b(\d{3}) (\d{2})\b", text)
        if psc and psc[1] in cisla and psc[2] in cisla:
            zbytek = list(cisla)
            zbytek.remove(psc[1])
            zbytek.remove(psc[2])
            sady.append(zbytek + [psc[1] + psc[2]])
        return tokeny, sady, cisla_domu, jen_evidencni

    def _uziti(self, tokeny: list[str]) -> list[str]:
        return [t for t in tokeny if t not in self.zbytecna] or tokeny

    def _hledej_se_skore(self, dotaz: str, limit: int = 7, opravovat: bool = False, bez_oprav: bool = False) -> list:
        rozbor = self._rozeber(dotaz)
        if rozbor is None:
            return []
        tokeny, sady, cisla_domu, jen_evidencni = rozbor
        pismena = [t for t in self._uziti(tokeny) if not t[0].isdigit()]
        slova_dotazu = [self.moznosti(s, opravovat, bez_oprav=bez_oprav) for s in pismena]
        return [x for sada in sady for x in self._varianty(slova_dotazu, sada, cisla_domu, jen_evidencni, limit)]

    def _varianty(self, slova_dotazu, cisla: list[str], cisla_domu: set[str], jen_evidencni: bool, limit: int):
        """Zkusí každé rozdělení čísel mezi název místa (Praha 5) a číslo domu."""
        for kolik in range(len(cisla) + 1):
            for vyber in combinations(range(len(cisla)), kolik):
                do_mista = tuple(cisla[i] for i in vyber)
                domu = tuple(c for i, c in enumerate(cisla) if i not in vyber)
                if len(domu) > 2 or any(len(c) > 4 for c in domu) or not (slova_dotazu or do_mista) or cisla_domu & set(do_mista):
                    continue
                # čísla evidenční jsou vzácná, tam se projde celé město
                mista = self.mista(slova_dotazu, do_mista, 20_000 if jen_evidencni else MIST_NA_DOTAZ)
                presnych = 0
                for body, m in mista[: len(mista) if jen_evidencni else MIST_S_CISLEM if domu else 60]:
                    for navic, dum in self.adresy_mista(m[0], domu, limit, jen_evidencni):
                        presnych += navic >= 4 * len(domu) - 0.5
                        yield body + navic, m, dum, bool(domu)
                    if presnych >= 8 * limit:
                        break

    @staticmethod
    def _vyber(nalez: list, limit: int, zeme: str | None = None) -> list[dict]:
        nalez.sort(key=lambda x: (-x[0], x[1][0], x[2][0]))
        poradi, odlozene, obce, kody = [], [], set(), set()
        for x in nalez:
            _, m, dum, s_cislem = x
            if dum[1] in kody:
                continue
            kody.add(dum[1])
            # Bez čísla domu dá víc smyslu nabídnout stejnou ulici ve více městech než sedm domů v jednom.
            if not s_cislem and m[6] in obce:
                odlozene.append(x)
            else:
                obce.add(m[6])
                poradi.append(x)
        return [adresa(m, dum, zeme=zeme) for _, m, dum, _ in (poradi + odlozene)[:limit]]


def parsuj_zeme(hodnota: str | None, vychozi: tuple[str, ...] = ("CZ",)) -> tuple[str, ...]:
    """Rozebere parametr země ('CZ', 'SK', 'CZ,SK', 'ALL', 'CZSK') na uspořádanou n-tici kódů."""
    if not hodnota or not hodnota.strip():
        return vychozi
    t = hodnota.strip().upper().replace(" ", "")
    if t in ("ALL", "OBOJI", "CZSK", "SKCZ", "*"):
        return ("CZ", "SK")
    vysledek: list[str] = []
    for cast in re.split(r"[,;+|/]", t):
        if cast in ("CZ", "SK") and cast not in vysledek:
            vysledek.append(cast)
    return tuple(vysledek) if vysledek else vychozi


def hledej_vice(
    hledace: dict[str, Hledac | None],
    dotaz: str,
    zeme: tuple[str, ...] = ("CZ",),
    limit: int = 7,
    vzdy_zeme: bool = False,
) -> list[dict]:
    """Společné hledání v jedné nebo více zemích (CZ, SK, nebo obojí).

    Pro samotné CZ vrací stejný tvar odpovědi jako dřív. Pro SK, kombinaci CZ+SK nebo `vzdy_zeme=True` doplňuje pole `zeme`.
    """
    aktivni = [(z, hledace.get(z)) for z in zeme if hledace.get(z) is not None]
    if not aktivni:
        return []
    if len(aktivni) == 1:
        z, h = aktivni[0]
        vysledek = h.hledej(dotaz, limit)
        # Kdo se ptá na obě země (nebo API vrstva přes vzdy_zeme=True), pozná zemi u každé adresy.
        return [{**a, "zeme": z} for a in vysledek] if (vzdy_zeme or len(zeme) > 1) else vysledek

    # Nejdřív rychlé přesné hledání v obou zemích bez překlepů; opravy se spustí až když nikde nic není.
    sloucene: list[tuple[float, str, tuple, tuple, bool]] = []
    for opravovat, bez_oprav in ((False, True), (False, False), (True, False)):
        for z, h in aktivni:
            for body, m, dum, s_cislem in h._hledej_se_skore(dotaz, limit, opravovat=opravovat, bez_oprav=bez_oprav):
                sloucene.append((body, z, m, dum, s_cislem))
        if sloucene:
            break
    if not sloucene:
        return []
    sloucene.sort(key=lambda x: (-x[0], x[1], x[2][0], x[3][0]))
    poradi, odlozene, obce, kody = [], [], set(), set()
    for x in sloucene:
        _, z, m, dum, s_cislem = x
        klic_kodu = (z, dum[1])
        if klic_kodu in kody:
            continue
        kody.add(klic_kodu)
        klic_obce = (z, m[6])
        if not s_cislem and klic_obce in obce:
            odlozene.append(x)
        else:
            obce.add(klic_obce)
            poradi.append(x)
    return [adresa(m, dum, zeme=z) for _, z, m, dum, _ in (poradi + odlozene)[:limit]]


def adresa(m: tuple, dum: tuple, zeme: str | None = None) -> dict:
    _, ulice, cast, obec, mesto, psc = m[:6]
    _, kod, ev, cp, co = dum
    cislo = f"{cp}/{co}" if co else cp
    radek = f"{ulice or cast or obec} {'č. ev. ' if ev else ''}{cislo}"
    cast_obce = cast if ulice and cast != obec else ""
    vysledek = {
        "kod": kod, "radek": radek, "castObce": cast_obce, "obec": mesto, "psc": psc, "ulice": ulice, "castPlna": cast,
        "cp": ("E" if ev else "") + cp, "co": co,
        "text": ", ".join(x for x in (radek, cast_obce, f"{psc_fmt(psc)} {mesto}".strip()) if x),
    }
    if zeme:
        vysledek["zeme"] = zeme
    return vysledek
