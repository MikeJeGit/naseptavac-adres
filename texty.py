"""Společná úprava textu pro import i hledání, aby se obě strany vždy shodly."""
from __future__ import annotations

import re
import unicodedata

# Zkratky v názvech ulic. V RÚIAN je „nám. Míru“ i „náměstí Míru“, lidé píšou obojí.
ZKRATKY = {
    "nam": "namesti", "tr": "trida", "nabr": "nabrezi", "sidl": "sidliste", "arm": "armady",
    "gen": "generala", "mjr": "majora", "plk": "plukovnika", "kpt": "kapitana", "npor": "nadporucika",
    "por": "porucika", "dr": "doktora", "prof": "profesora", "ing": "inzenyra", "sv": "svateho",
}
# Slovenská databáze má vlastní tabulku, aby se české výsledky přidáním Slovenska neměnily.
# Obsahuje i české tvary: Čech hledající v Bratislavě napíše „náměstí“, ne „námestie“.
ZKRATKY_SK: dict[str, tuple[str, ...]] = {
    **{k: (v,) for k, v in ZKRATKY.items()},
    "pplk": ("podplukovnika",),
    "nam": ("namesti", "namestie"),
    "tr": ("trida", "trieda"),
    "nabr": ("nabrezi", "nabrezie"),
    "sidl": ("sidliste", "sidlisko"),
    "ing": ("inzenyra", "inziniera"),
    "sv": ("svateho", "svatej"),
    "csl": ("ceskoslovenske", "ceskoslovenskej"),
    "slov": ("slovenske", "slovenskej", "slovenskeho"),
    "namesti": ("namestie",),
    "namestie": ("namesti",),
    "nabrezi": ("nabrezie",),
    "nabrezie": ("nabrezi",),
    "trida": ("trieda",),
    "trieda": ("trida",),
    "sidliste": ("sidlisko",),
    "sidlisko": ("sidliste",),
}
_SLOVA = re.compile(r"[a-z0-9]+")


def bez_diakritiky(s: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFD", s) if not unicodedata.combining(ch)).lower()


def slova(s: str) -> list[str]:
    return _SLOVA.findall(bez_diakritiky(s))


def rozsir_zkratku(slovo: str, zeme: str = "CZ") -> tuple[str, ...]:
    """Plné tvary zkratky: v české databázi nam -> namesti, ve slovenské nam -> namesti, namestie."""
    if zeme == "SK":
        return ZKRATKY_SK.get(slovo, ())
    return (ZKRATKY[slovo],) if slovo in ZKRATKY else ()


def slova_se_zkratkami(s: str, zeme: str = "CZ") -> list[str]:
    """Slova textu a navíc plné znění zkratek („nám. Míru“ → nam, miru, namesti)."""
    t = slova(s)
    return t + [v for x in t for v in rozsir_zkratku(x, zeme)]


def prostridej(prvni: list, druhy: list, limit: int) -> list:
    """Spojí dva seznamy návrhů na střídačku a vynechá opakované."""
    vysledek: list = []
    for i in range(max(len(prvni), len(druhy))):
        for seznam in (prvni, druhy):
            if i < len(seznam) and seznam[i] not in vysledek:
                vysledek.append(seznam[i])
    return vysledek[:limit]
