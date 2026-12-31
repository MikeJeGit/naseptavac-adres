"""Jména: velká písmena, tituly, našeptávání, návrh háčků a čárek a překlepů z databáze jmena.tsv.

Neskloňuje a sám nikdy nepřepisuje háčky, čárky ani překlepy; pouze je nabízí k potvrzení člověkem.
Nepřechýlená příjmení žen (např. Jana Novák, Eva Novotný) jsou v pořádku bez hlášení a bez úpravy.
Zdroje dat a licence viz DATA_SOURCES.md (ČSÚ CC BY 4.0, Wikidata CC0 1.0).
"""
from __future__ import annotations

import bisect
import functools
import re
from pathlib import Path

from hlasky import text_hlasky
from texty import bez_diakritiky, prostridej

ZDE = Path(__file__).resolve().parent

TITULY_PRED = {
    "ing": "Ing.", "arch": "arch.", "mgr": "Mgr.", "mga": "MgA.", "bc": "Bc.", "bca": "BcA.", "mudr": "MUDr.", "judr": "JUDr.",
    "phdr": "PhDr.", "rndr": "RNDr.", "mvdr": "MVDr.", "mddr": "MDDr.", "pharmdr": "PharmDr.", "thdr": "ThDr.",
    "paeddr": "PaedDr.", "rsdr": "RSDr.", "doc": "doc.", "prof": "prof.", "dr": "Dr.",
}
TITULY_ZA = {
    "phd": "Ph.D.", "artd": "ArtD.", "thd": "Th.D.", "csc": "CSc.", "drsc": "DrSc.", "dsc": "DSc.", "dis": "DiS.",
    "mba": "MBA", "llm": "LL.M.", "msc": "MSc.", "ma": "MA",
}
CASTICE = {"von", "van", "der", "den", "de", "da", "di", "del", "la", "z", "ze"}
_VIETNAMSKE_PRIJMENI = frozenset({
    "nguyen", "tran", "le", "pham", "hoang", "huynh", "phan", "vu", "vo", "dang",
    "bui", "do", "ho", "ngo", "duong", "ly", "dinh", "trinh", "mai", "dao",
    "cao", "truong", "lam", "ta", "chau", "luong", "ha", "to", "vuong", "phung",
})

_CZ_PISMENA = set("aábcčdďeéěfghiíjklmnňoópqrřsštťuúůvwxyýzž-'")
_SK_SPECIFICKE = frozenset("äĺľôŕ")
_SK_PISMENA = _CZ_PISMENA | set(_SK_SPECIFICKE)
_CIZI_KODY = frozenset(("uk", "vi", "pl", "de"))

# Poměry a prahy pro návrh diakritiky, aby se u platných jmen bez háčků (Zdenka, Marian, Tobias) netvořily falešné návrhy.
_POMER_KRESTNI = 4.0
_MIN_CETNOST_KRESTNI = 15
_POMER_PRIJMENI = 3.5
_MIN_CETNOST_PRIJMENI = 10

# Prahy pro návrh překlepu (vzdálenost 1 jen u dostatečně častých českých jmen)
_PREKLEP_MIN_KRESTNI = 100
_PREKLEP_MIN_PRIJMENI = 30
_PREKLEP_POMER = 3.0


def _klic(s: str) -> str:
    return bez_diakritiky(s).replace("đ", "d").replace("ł", "l").replace("ø", "o").replace("ß", "ss")


def _jen_ceska_pismena(s: str) -> bool:
    return all(ch in _CZ_PISMENA for ch in s.lower())


def _jen_sk_pismena(s: str) -> bool:
    return all(ch in _SK_PISMENA for ch in s.lower())


def _zensky_pravidelny(p: str) -> str | None:
    """Pravidelný ženský tvar u českého příjmení pro našeptávání (vynechá nepravidelné -el/-ec/-ěk)."""
    if len(p) < 4:
        return None
    if p.endswith("ý"):
        return p[:-1] + "á"
    if p[-1] in "íůáéouyie":
        return None
    if p.endswith(("el", "ec", "ěk")):
        return None
    if p.endswith("ek") and len(p) > 4:
        return p[:-2] + "ková"
    if p.endswith("a"):
        return p[:-1] + "ová"
    return p + "ová"


def _damerau_1(a: str, b: str) -> bool:
    """Rychlá kontrola, zda má dvojice řetězců Damerau-Levenshteinovu vzdálenost přesně 1."""
    la, lb = len(a), len(b)
    if a == b or abs(la - lb) > 1:
        return False
    if la == lb:
        rozdily = [i for i in range(la) if a[i] != b[i]]
        if len(rozdily) == 1:
            return True
        if len(rozdily) == 2:
            i, j = rozdily
            return j == i + 1 and a[i] == b[j] and a[j] == b[i]
        return False
    # vložení nebo smazání jednoho znaku
    kratsi, delsi = (a, b) if la < lb else (b, a)
    i = j = 0
    posun = False
    while i < len(kratsi) and j < len(delsi):
        if kratsi[i] == delsi[j]:
            i += 1
            j += 1
        elif posun:
            return False
        else:
            posun = True
            j += 1
    return True


class _Databaze:
    __slots__ = (
        "krestni_radky", "prijmeni_radky", "krestni_klice", "prijmeni_klice",
        "krestni_podle_klice", "prijmeni_podle_klice",
        "zname_presne", "zname_krestni", "zname_prijmeni",
        "cz_klice", "sk_klice", "cizi_bez_cz", "cizi_bez_czsk", "cizi_krestni_plain", "cizi_prijmeni_plain",
        "caste_krestni", "caste_prijmeni",
    )

    def __init__(self, cesta: Path, sk: bool = False):
        # Slovenská jména se počítají jen do slovenského režimu, české návrhy zůstávají, jaké byly.
        # Řádky pro našeptávání: (klic, jmeno, pohlavi, je_cz, cetnost, je_sk)
        k_seznam: list[tuple[str, str, str, bool, int, bool]] = []
        p_seznam: list[tuple[str, str, str, bool, int, bool]] = []
        # Podle klíče: (jmeno, cetnost, je_cz, je_cizi, je_sk)
        k_podle: dict[str, list[tuple[str, int, bool, bool, bool]]] = {}
        p_podle: dict[str, list[tuple[str, int, bool, bool, bool]]] = {}
        zname_presne: set[str] = set()
        zname_krestni: set[str] = set()
        zname_prijmeni: set[str] = set()
        cz_klice: set[str] = set()
        sk_klice: set[str] = set()
        cizi_klice: set[str] = set()
        cizi_k_plain: set[str] = set()
        cizi_p_plain: set[str] = set()
        p_existuje: set[str] = set()

        if cesta.exists():
            with cesta.open(encoding="utf-8") as f:
                hlavicka = f.readline()
                if hlavicka:
                    for radek in f:
                        casti = radek.rstrip("\n").split("\t")
                        if len(casti) < 5:
                            continue
                        jmeno, typ, pohlavi, cet_s, puvod_s = casti
                        cetnost = int(cet_s)
                        puvody = puvod_s.split(",")
                        je_cz = "cz" in puvody
                        if not sk and puvody == ["jen-sk"]:
                            continue
                        je_sk = sk and ("sk" in puvody or "jen-sk" in puvody)
                        je_cizi = any(p in _CIZI_KODY for p in puvody)
                        kl = _klic(jmeno)
                        jl = jmeno.lower()
                        zname_presne.add(jl)
                        if je_cz:
                            cz_klice.add(kl)
                        if je_sk:
                            sk_klice.add(kl)
                        if je_cizi:
                            cizi_klice.add(kl)
                        if typ == "krestni":
                            zname_krestni.add(jl)
                            k_seznam.append((kl, jmeno, pohlavi, je_cz, cetnost, je_sk))
                            k_podle.setdefault(kl, []).append((jmeno, cetnost, je_cz, je_cizi, je_sk))
                            if je_cizi and jl == kl:
                                cizi_k_plain.add(kl)
                        elif typ == "prijmeni":
                            zname_prijmeni.add(jl)
                            p_existuje.add(jmeno)
                            p_seznam.append((kl, jmeno, pohlavi, je_cz, cetnost, je_sk))
                            p_podle.setdefault(kl, []).append((jmeno, cetnost, je_cz, je_cizi, je_sk))
                            if je_cizi and jl == kl:
                                cizi_p_plain.add(kl)
        cizi_bez_cz = cizi_klice - cz_klice
        cizi_bez_czsk = cizi_klice - cz_klice - sk_klice

        # Doplnění a vyvážení běžných pravidelných ženských příjmení (na Wikidatech jsou ženy méně zastoupené než muži)
        p_index: dict[str, int] = {x[1]: i for i, x in enumerate(p_seznam)}
        doplnek_p: list[tuple[str, str, str, bool, int, bool]] = []
        for kl, jmeno, pohlavi, je_cz, cetnost, je_sk in p_seznam:
            if not (je_cz or je_sk) or pohlavi != "M" or cetnost < 5:
                continue
            z = _zensky_pravidelny(jmeno)
            if not z or not (_jen_ceska_pismena(z) if je_cz else _jen_sk_pismena(z)):
                continue
            zkl = _klic(z)
            zcet = max(1, cetnost // 3)
            if z in p_index:
                idx = p_index[z]
                r0, r1, r2, r3, r4, r5 = p_seznam[idx]
                if (r3 or r5) and zcet > r4:
                    p_seznam[idx] = (r0, r1, r2, r3, zcet, r5 or je_sk)
                    p_podle[zkl] = [(jm, max(c, zcet) if jm == z else c, cz, ci, sk or (jm == z and je_sk)) for jm, c, cz, ci, sk in p_podle[zkl]]
            elif z not in p_existuje:
                p_existuje.add(z)
                doplnek_p.append((zkl, z, "F", je_cz, zcet, je_sk))
                if je_cz:
                    cz_klice.add(zkl)
                if je_sk:
                    sk_klice.add(zkl)
                zname_presne.add(z.lower())
                zname_prijmeni.add(z.lower())
                p_podle.setdefault(zkl, []).append((z, zcet, je_cz, False, je_sk))
        p_seznam.extend(doplnek_p)

        k_seznam.sort(key=lambda x: (x[0], 0 if x[3] else 1, -x[4], x[1]))
        p_seznam.sort(key=lambda x: (x[0], 0 if x[3] else 1, -x[4], x[1]))

        self.krestni_radky = k_seznam
        self.prijmeni_radky = p_seznam
        self.krestni_klice = [x[0] for x in k_seznam]
        self.prijmeni_klice = [x[0] for x in p_seznam]
        self.krestni_podle_klice = k_podle
        self.prijmeni_podle_klice = p_podle
        self.zname_presne = zname_presne
        self.zname_krestni = zname_krestni
        self.zname_prijmeni = zname_prijmeni
        self.cz_klice = cz_klice
        self.sk_klice = sk_klice
        self.cizi_bez_cz = cizi_bez_cz
        self.cizi_bez_czsk = cizi_bez_czsk
        self.cizi_krestni_plain = cizi_k_plain
        self.cizi_prijmeni_plain = cizi_p_plain

        # Častá česká a slovenská jména pro překlepy (seskupená podle délky ASCII klíče)
        self.caste_krestni: dict[int, list[tuple[str, str, int, bool, bool]]] = {}
        for kl, jmeno, _, je_cz, cet, je_sk in k_seznam:
            if (je_cz and cet >= _PREKLEP_MIN_KRESTNI and _jen_ceska_pismena(jmeno)) or (
                je_sk and cet >= 15 and _jen_sk_pismena(jmeno)
            ):
                if len(kl) >= 5:
                    self.caste_krestni.setdefault(len(kl), []).append((kl, jmeno, cet, je_cz, je_sk))

        self.caste_prijmeni: dict[int, list[tuple[str, str, int, bool, bool]]] = {}
        for kl, jmeno, _, je_cz, cet, je_sk in p_seznam:
            if (je_cz and cet >= _PREKLEP_MIN_PRIJMENI and _jen_ceska_pismena(jmeno)) or (
                je_sk and cet >= 10 and _jen_sk_pismena(jmeno)
            ):
                if len(kl) >= 5:
                    self.caste_prijmeni.setdefault(len(kl), []).append((kl, jmeno, cet, je_cz, je_sk))


@functools.lru_cache(maxsize=2)
def _db(sk: bool = False) -> _Databaze:
    return _Databaze(ZDE / "jmena.tsv", sk)


def _kandidati_diakritiky(
    k: str,
    podle_klice: dict[str, list[tuple[str, int, bool, bool, bool]]],
    pomer: float,
    min_cetnost: int,
    je_cizi_plain: bool,
    cizi_kontext: bool,
    rezim_sk: bool = False,
) -> list[str]:
    """Vrátí seřazené návrhy s českou/slovenskou diakritikou pro ASCII klíč `k`, nejčastější první."""
    polozky = podle_klice.get(k)
    if not polozky:
        return []
    plain_existuje = False
    plain_cet = 0
    dia: dict[str, tuple[int, bool]] = {}
    povolena_pismena = _jen_sk_pismena if rezim_sk else _jen_ceska_pismena
    for jmeno, cet, je_cz, _, je_sk in polozky:
        if rezim_sk:
            if not (je_sk or je_cz):
                continue
            vaha = cet * 4 if je_sk else cet
        else:
            if not je_cz:
                continue
            vaha = cet
        if jmeno.lower() == k:
            plain_existuje = True
            plain_cet = max(plain_cet, vaha)
        elif povolena_pismena(jmeno):
            pred = dia.get(jmeno)
            dia[jmeno] = (max(pred[0], vaha) if pred else vaha, (pred[1] if pred else False) or je_sk)
    if not dia:
        return []
    if rezim_sk:
        serazene = sorted(
            ((jm, v, sk) for jm, (v, sk) in dia.items()),
            key=lambda x: (
                0 if (x[2] and x[1] >= 8 and any(ch in _SK_SPECIFICKE for ch in x[0].lower())) else 1,
                0 if x[2] else 1,
                -x[1],
                x[0],
            ),
        )
    else:
        serazene = sorted(((jm, v, sk) for jm, (v, sk) in dia.items()), key=lambda x: (-x[1], x[0]))
    nej_jmeno, nej_cet, _ = serazene[0]

    if plain_existuje:
        if cizi_kontext:
            return []
        if je_cizi_plain and nej_cet < 300:
            return []
        if nej_cet < min_cetnost or nej_cet < plain_cet * pomer:
            return []
    elif je_cizi_plain:
        if cizi_kontext or nej_cet < 25:
            return []
    else:
        if cizi_kontext:
            return []
        if nej_cet < 2:
            return []

    # Další smysluplné varianty (např. Kolář a Kolár), nejčastější vždy první
    vysledek = [nej_jmeno]
    for jm, cet, _ in serazene[1:]:
        if cet >= 5 and (cet * 12 >= nej_cet or (rezim_sk and any(ch in _SK_SPECIFICKE for ch in nej_jmeno.lower()))):
            vysledek.append(jm)
    return vysledek


def _zensky_navrh_z_kmene(slovo: str, db: _Databaze, cizi_kontext: bool, rezim_sk: bool = False) -> list[str]:
    """Pokud příjmení na -ova/-a není přímo v tabulce, zkusí najít český/slovenský mužský kmen a vrátit přechýlený tvar."""
    k = _klic(slovo)
    if slovo.lower() != k:
        return []
    pokusy: list[tuple[str, str]] = []
    if k.endswith("ova") and len(k) >= 6:
        kmen = k[:-3]
        pokusy.append((kmen, "ová"))
        pokusy.append((kmen + "a", "a->ová"))
        if kmen.endswith("k") and len(kmen) >= 4:
            pokusy.append((kmen[:-1] + "ek", "ek->ková"))
        if kmen.endswith("c") and len(kmen) >= 4:
            pokusy.append((kmen[:-1] + "ec", "ec->cová"))
    elif k.endswith("a") and len(k) >= 5:
        pokusy.append((k[:-1] + "y", "ý->á"))

    vysledek: list[str] = []
    for kmen_klic, zpusob in pokusy:
        kandidati = _kandidati_diakritiky(
            kmen_klic, db.prijmeni_podle_klice, _POMER_PRIJMENI, _MIN_CETNOST_PRIJMENI,
            kmen_klic in db.cizi_prijmeni_plain, cizi_kontext, rezim_sk=rezim_sk,
        )
        for muz in kandidati:
            if zpusob == "ová":
                zen = muz + "ová"
            elif zpusob == "a->ová" and muz.endswith("a"):
                zen = muz[:-1] + "ová"
            elif zpusob == "ek->ková" and muz.endswith(("ek", "ěk")) and len(muz) > 4:
                if muz.endswith("ěk"):
                    mek = {"n": "ň", "d": "ď", "t": "ť"}.get(muz[-3])
                    zen = (muz[:-3] + mek + "ková") if mek else (muz[:-2] + "ková")
                else:
                    zen = muz[:-2] + "ková"
            elif zpusob == "ec->cová" and muz.endswith("ec") and len(muz) > 4:
                zen = muz[:-2] + "cová"
            elif zpusob == "ý->á" and muz.endswith("ý"):
                zen = muz[:-1] + "á"
            else:
                continue
            if _klic(zen) == k and zen != slovo and zen not in vysledek:
                vysledek.append(zen)
    return vysledek


def _navrh_preklepu(slovo: str, role: tuple[str, ...], db: _Databaze, cizi_kontext: bool, rezim_sk: bool = False) -> str | None:
    """Návrh opravy překlepu (vzdálenost 1) jen pro neznámé slovo a jasně časté české/slovenské jméno."""
    jl = slovo.lower()
    kl = _klic(slovo)
    if len(kl) < 4 or jl in db.zname_presne:
        return None
    povolena_pismena = _jen_sk_pismena if rezim_sk else _jen_ceska_pismena

    # 1) Částečná nebo chybná diakritika u jinak přesného jména (např. Tomás -> Tomáš, Jirí -> Jiří)
    if jl != kl:
        for typ in role:
            podle = db.krestni_podle_klice if typ == "krestni" else db.prijmeni_podle_klice
            polozky = podle.get(kl)
            if not polozky:
                continue
            nej = sorted(
                (
                    (cet * (4 if (rezim_sk and je_sk) else 1), jm)
                    for jm, cet, je_cz, _, je_sk in polozky
                    if (je_sk or je_cz if rezim_sk else je_cz) and povolena_pismena(jm) and _damerau_1(jl, jm.lower())
                ),
                reverse=True,
            )
            if nej and nej[0][0] >= 10:
                if len(nej) == 1 or nej[0][0] >= nej[1][0] * _PREKLEP_POMER:
                    return nej[0][1]
        return None

    # 2) Překlep v písmenech (vzdálenost 1) u slova bez diakritiky (např. Vojtch -> Vojtěch)
    if len(kl) < 5 or cizi_kontext:
        return None
    if kl in db.krestni_podle_klice or kl in db.prijmeni_podle_klice:
        return None

    nalezy: list[tuple[int, str]] = []
    for typ in role:
        tabulka = db.caste_krestni if typ == "krestni" else db.caste_prijmeni
        for delka in (len(kl) - 1, len(kl), len(kl) + 1):
            for c_kl, c_jm, c_cet, je_cz, je_sk in tabulka.get(delka, ()):
                if not (je_sk or je_cz) if rezim_sk else not je_cz:
                    continue
                # První písmeno musí sedět, případně jde o prohození prvních dvou písmen
                if c_kl[0] != kl[0] and not (c_kl[0] == kl[1] and c_kl[1] == kl[0]):
                    continue
                if _damerau_1(kl, c_kl):
                    nalezy.append((c_cet * (4 if (rezim_sk and je_sk) else 1), c_jm))
        if nalezy:
            break

    if not nalezy:
        return None
    # Sloučit stejná jména a vyžadovat jasného vítěze
    nej_podle: dict[str, int] = {}
    for cet, jm in nalezy:
        nej_podle[jm] = max(nej_podle.get(jm, 0), cet)
    serazene = sorted(nej_podle.items(), key=lambda x: (-x[1], x[0]))
    if len(serazene) == 1 or serazene[0][1] >= serazene[1][1] * _PREKLEP_POMER:
        return serazene[0][0]
    return None


def _navrh_casti(cast: str, role: tuple[str, ...], db: _Databaze, cizi_kontext: bool, rezim_sk: bool = False) -> list[str]:
    """Vrátí seznam návrhů pro jednu část jména (prázdný, pokud netřeba nic navrhovat)."""
    jl = cast.lower()
    kl = _klic(cast)
    if not kl:
        return []
    # Slovo už má diakritiku: pokud je známé, nesahat; jinak zkusit překlep (Tomás, Jirí)
    if jl != kl:
        if jl in db.zname_presne:
            return []
        preklep = _navrh_preklepu(cast, role, db, cizi_kontext, rezim_sk=rezim_sk)
        return [preklep] if preklep else []

    # Slovo bez diakritiky: hledat návrh háčků a čárek podle role
    for typ in role:
        if typ == "krestni":
            kand = _kandidati_diakritiky(
                kl, db.krestni_podle_klice, _POMER_KRESTNI, _MIN_CETNOST_KRESTNI,
                kl in db.cizi_krestni_plain, cizi_kontext, rezim_sk=rezim_sk,
            )
            if kand:
                return kand
            # Pokud je slovo platné křestní jméno bez háčků, nepřepisovat ho podle příjmení
            if jl in db.zname_krestni:
                return []
        else:
            kand = _kandidati_diakritiky(
                kl, db.prijmeni_podle_klice, _POMER_PRIJMENI, _MIN_CETNOST_PRIJMENI,
                kl in db.cizi_prijmeni_plain, cizi_kontext, rezim_sk=rezim_sk,
            )
            if kand:
                return kand
            if jl in db.zname_prijmeni:
                return []
            zen = _zensky_navrh_z_kmene(cast, db, cizi_kontext, rezim_sk=rezim_sk)
            if zen:
                return zen

    preklep = _navrh_preklepu(cast, role, db, cizi_kontext, rezim_sk=rezim_sk)
    return [preklep] if preklep else []


def _velke(slovo: str, prvni: bool, vse_male: bool = False, vse_velke: bool = False, je_vietnamske: bool = False) -> str:
    sl = slovo.lower()
    if not prvni and sl == "van":
        # Vietnamské Van je součást jména; malé „van“ necháme jen tehdy, když ho uživatel tak napsal
        # nebo u celomalého/celovelkého nevietnamského vstupu (např. „ludvig van beethoven“).
        if not vse_male and not vse_velke:
            return "van" if slovo == "van" else "Van"
        return "Van" if je_vietnamske else "van"
    if not prvni and sl in CASTICE:
        return sl
    if len(slovo) > 1 and slovo.isupper():
        slovo = sl
    return re.sub(r"(^|[-'’])([^\W\d_])", lambda m: m[1] + m[2].upper(), slovo)


def _navrh_slova(slovo: str, role: tuple[str, ...], db: _Databaze, cizi_kontext: bool, rezim_sk: bool = False) -> list[str]:
    if slovo.lower() in CASTICE:
        return [slovo]
    casti = slovo.split("-")
    varianty_casti = []
    zmena = False
    for c in casti:
        navrhy = _navrh_casti(c, role, db, cizi_kontext, rezim_sk=rezim_sk)
        if navrhy:
            zmena = True
            varianty_casti.append(navrhy)
        else:
            varianty_casti.append([c])
    if not zmena:
        return [slovo]
    # Sestavit hlavní návrh a případné alternativy u nejednoznačné části
    hlavni = "-".join(v[0] for v in varianty_casti)
    vysledek = [hlavni]
    for idx, v in enumerate(varianty_casti):
        for alt in v[1:]:
            tvar = "-".join(alt if j == idx else varianty_casti[j][0] for j in range(len(varianty_casti)))
            if tvar not in vysledek:
                vysledek.append(tvar)
    return vysledek


def _je_rezim_sk(zeme: str | tuple[str, ...]) -> bool:
    if isinstance(zeme, tuple):
        return zeme == ("SK",)
    return zeme.strip().upper() == "SK"


def kontrola_jmena(jmeno: str, zeme: str | tuple[str, ...] = "CZ", jazyk: str = "cs") -> dict:
    """`format` = bezpečná úprava (velikost písmen, mezery, tituly), `navrh` = návrh s diakritikou/opravou k potvrzení člověkem."""
    if isinstance(zeme, tuple) and len(zeme) > 1:
        cz, sk = (kontrola_jmena(jmeno, (z,), jazyk) for z in ("CZ", "SK"))
        navrhy = prostridej(*(v.get("navrhy") or [x for x in [v.get("navrh")] if x] for v in (cz, sk)), 5)
        return {**cz, **({"navrh": navrhy[0]} if navrhy else {}), **({"navrhy": navrhy} if len(navrhy) > 1 else {})}
    t = " ".join(jmeno.split())
    if not t:
        return {"ok": True}
    if re.search(r"[\d@<>]", t):
        return {"ok": False, "chyba": text_hlasky("jmeno_tvar", jazyk)}
    hlavni, *za = [x.strip() for x in t.split(",")]
    slova = hlavni.split()
    pred = []
    while len(slova) > 1 and (k := slova[0].lower().rstrip(".")) in TITULY_PRED:
        # „Doc“ nebo „Dr“ bez tečky může být i příjmení, proto se bere jako titul jen před dalším jménem
        pred.append(TITULY_PRED[k])
        slova.pop(0)
    tituly_za = []
    while len(slova) > 1 and "." in slova[-1] and (k := slova[-1].lower().replace(".", "")) in TITULY_ZA:
        tituly_za.insert(0, TITULY_ZA[k])
        slova.pop()
    for x in za:
        tituly_za += [TITULY_ZA.get(y.lower().replace(".", ""), y) for y in x.split()]
    vse_male = bool(slova) and all(s == s.lower() for s in slova)
    vse_velke = bool(slova) and all(s == s.upper() for s in slova)
    je_vietnamske = bool(slova) and _klic(slova[0]) in _VIETNAMSKE_PRIJMENI
    slova = [_velke(s, i == 0, vse_male, vse_velke, je_vietnamske) for i, s in enumerate(slova)]

    def slozit(s: list[str]) -> str:
        return ", ".join([" ".join(pred + s), *tituly_za])

    rezim_sk = _je_rezim_sk(zeme)
    db = _db(rezim_sk)
    # Pokud jiné slovo ve jméně je cizí (uk/vi/pl/de mimo domácí jména, nebo neznámé bez překlepu),
    # potlačíme částečné návrhy diakritiky (např. „Jose Garcia“ nebude nabízet jen „García“).
    domaci_klice = (db.cz_klice | db.sk_klice) if rezim_sk else db.cz_klice
    cizi_bez = db.cizi_bez_czsk if rezim_sk else db.cizi_bez_cz
    klice = [_klic(s) for s in slova]
    je_cizi_slovo = []
    for i, (s, k) in enumerate(zip(slova, klice)):
        if s.lower() in CASTICE:
            je_cizi_slovo.append(False)
        elif k in cizi_bez:
            je_cizi_slovo.append(True)
        elif k not in domaci_klice:
            role_s = ("krestni", "prijmeni") if i == 0 else ("prijmeni", "krestni")
            je_cizi_slovo.append(
                _navrh_preklepu(s, role_s, db, False, rezim_sk=rezim_sk) is None
                and not _zensky_navrh_z_kmene(s, db, False, rezim_sk=rezim_sk)
            )
        else:
            je_cizi_slovo.append(False)

    vysledek: dict = {"ok": True, "format": slozit(slova)}
    varianty_slov: list[list[str]] = []
    for i, s in enumerate(slova):
        cizi_kontext = any(je_cizi_slovo[j] for j in range(len(slova)) if j != i)
        if len(slova) == 1:
            role = ("krestni", "prijmeni")
        elif i == 0:
            # U dvou slov může být i pořadí Příjmení Jméno (např. Dvorak Tomas)
            role = ("krestni", "prijmeni")
        else:
            role = ("prijmeni", "krestni")
        varianty_slov.append(_navrh_slova(s, role, db, cizi_kontext, rezim_sk=rezim_sk))

    hlavni_navrh = [v[0] for v in varianty_slov]
    if hlavni_navrh != slova:
        vysledek["navrh"] = slozit(hlavni_navrh)
        alternativy = [vysledek["navrh"]]
        for i, v in enumerate(varianty_slov):
            for alt in v[1:]:
                tvar = slozit([alt if j == i else hlavni_navrh[j] for j in range(len(slova))])
                if tvar not in alternativy:
                    alternativy.append(tvar)
        if len(alternativy) > 1:
            vysledek["navrhy"] = alternativy[:5]
    return vysledek


def _hledej_v_seznamu(
    q_klic: str,
    q_lower: str,
    ma_diakritiku: bool,
    radky: list[tuple[str, str, str, bool, int, bool]],
    klice: list[str],
    typ: str,
    rezim_sk: bool = False,
) -> list[tuple[int, int, int, int, str, str, str]]:
    lo = bisect.bisect_left(klice, q_klic)
    n = len(klice)
    shody = []
    while lo < n and klice[lo].startswith(q_klic):
        kl, jmeno, pohlavi, je_cz, cetnost, je_sk = radky[lo]
        presna_dia = 0 if (ma_diakritiku and jmeno.lower().startswith(q_lower)) else 1
        presna_delka = 0 if kl == q_klic else 1
        if rezim_sk:
            skupina = 0 if je_sk else (1 if je_cz else 2)
        else:
            skupina = 0 if je_cz else 1
        shody.append((presna_dia, skupina, -cetnost, presna_delka, jmeno, typ, pohlavi))
        lo += 1
    return shody


def hledej_jmena(dotaz: str, typ: str = "", limit: int = 7, zeme: str | tuple[str, ...] = "CZ") -> list[dict]:
    """Našeptávání křestních jmen a příjmení podle předpony bez ohledu na háčky, seřazené podle četnosti."""
    if isinstance(zeme, tuple) and len(zeme) > 1:
        return prostridej(*(hledej_jmena(dotaz, typ, limit, (z,)) for z in ("CZ", "SK")), max(1, min(limit, 7)))
    t = dotaz.strip()
    if not t:
        return []
    q_klic = _klic(t)
    if not q_klic:
        return []
    q_lower = t.lower()
    ma_dia = q_lower != q_klic
    strop = max(1, min(limit, 7))
    rezim_sk = _je_rezim_sk(zeme)
    db = _db(rezim_sk)

    typy = (typ,) if typ in ("krestni", "prijmeni") else (("krestni", "prijmeni") if not typ else ())
    if not typy:
        return []

    shody = []
    for tr in typy:
        if tr == "krestni":
            shody.extend(_hledej_v_seznamu(q_klic, q_lower, ma_dia, db.krestni_radky, db.krestni_klice, "krestni", rezim_sk=rezim_sk))
        else:
            shody.extend(_hledej_v_seznamu(q_klic, q_lower, ma_dia, db.prijmeni_radky, db.prijmeni_klice, "prijmeni", rezim_sk=rezim_sk))

    shody.sort(key=lambda x: (x[0], x[1], x[2], x[3], x[4]))
    vysledek = []
    videne: set[tuple[str, str]] = set()
    for _, _, _, _, jmeno, tr, pohlavi in shody:
        if (jmeno, tr) in videne:
            continue
        videne.add((jmeno, tr))
        vysledek.append({"text": jmeno, "typ": tr, "pohlavi": pohlavi})
        if len(vysledek) >= strop:
            break
    return vysledek
