#!/usr/bin/env python3
"""MCP server: stejná data a kontroly jako HTTP API, ale pro AI asistenty (Claude a další). Jen standardní knihovna.

Běží lokálně, asistent si ho spouští sám a mluví s ním přes stdin a stdout:

    claude mcp add naseptavac-adres -- /cesta/.venv/bin/python /cesta/mcp_server.py

    python mcp_server.py --stahni      když chybí české adresy, stáhne je na pozadí
    python mcp_server.py --stahni-sk   totéž pro slovenské (nebo STAHNI_SK=1)

Umí protokol MCP 2026-07-28 (bez navazování spojení) i starší 2025-11-25 a 2025-06-18 (s `initialize`).
Dotazy se neukládají ani nelogují, na stderr jde při chybě jen její druh. Co asistent pošle a dostane, vidí i jeho
poskytovatel, proto odmítáme samotná rodná čísla. DIČ živnostníka s předponou CZ je veřejný údaj z ARES,
to kontrolujeme (jen tvar, do VIES nejde) a ve výsledcích firem zůstává.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO

import datovky
import dic
import emaily
import firmy
import hlasky
import iban
import jmena
import kontroly
import nace
import server
import zeme as zeme_sveta
from hledani import adresa as zapis_adresu
from hledani import hledej_vice, parsuj_zeme
from kontrola_verze import aktualni_verze
from texty import slova

VERZE_NOVE = ("2026-07-28",)
VERZE_STARSI = ("2025-11-25", "2025-06-18")  # od nejnovější
PREDPONA = "io.modelcontextprotocol/"
INFO = {"name": "naseptavac-adres", "title": "Našeptávač adres", "version": aktualni_verze()}
POKYNY = (
    "České a slovenské adresy, firmy a kontroly údajů z formulářů. Výchozí země je Česko, za Slovensko pošlete zeme=SK. "
    "Víc záznamů, třeba tabulku, kontrolujte najednou přes `radky` v zkontroluj_udaje. "
    "Neposílejte samotná rodná čísla, server je odmítne. DIČ vždy pošlete i s kódem země (CZ, SK). "
    "Když adresy nebo slovenské firmy zobrazujete, uveďte zdroj z pole `zdroj`."
)
ZDROJ_ADRES = {"CZ": "RÚIAN, ČÚZK, CC BY 4.0", "SK": "Register adries, MV SR, CC0 1.0"}
ZDROJ_FIREM = {"CZ": "ARES, MF ČR", "SK": "Register právnických osôb, ŠÚ SR, CC BY 4.0"}
IMPORT = {"CZ": "ruian_import.py data/ruian.sqlite", "SK": "sk_adresy_import.py data/ra_sk.sqlite"}
PREPINAC = {"CZ": "--stahni", "SK": "--stahni-sk"}
NEJVIC_RADKU = 50  # odpověď na víc řádků by se asistentovi nevešla do jednoho výsledku
SIT_NEJVYS = 20.0  # kolik sekund smí jedna kontrola strávit dotazy do DNS a VIES
CEKANI = 40.0      # jak dlouho hledání počká na první stažení adres, než řekne, ať to asistent zkusí znovu


class ChybaNastroje(Exception):
    """Chyba, kterou má asistent vidět a může podle ní dotaz opravit. Text nesmí obsahovat zadané údaje."""


class ChybaProtokolu(Exception):
    def __init__(self, kod: int, text: str, data: dict | None = None):
        super().__init__(text)
        self.chyba = {"code": kod, "message": text, **({"data": data} if data else {})}


class RodneCislo(ChybaNastroje):
    """Údaj, který může být rodným číslem. V hromadné kontrole nezastaví ostatní řádky."""


def slozka_dat(projekt: Path) -> Path:
    """Naklonované repo má data u sebe, nainstalovaný balíček ve složce uživatele, kde přežijí aktualizaci."""
    if (projekt / "spustit.sh").exists():
        return projekt / "data"
    if sys.platform == "win32":
        zaklad = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
    elif sys.platform == "darwin":
        zaklad = Path.home() / "Library" / "Application Support"
    else:
        zaklad = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    return Path(zaklad) / "naseptavac-adres"


class Stahovani:
    """První stažení adres na pozadí, ať asistent na spuštění serveru nečeká."""

    def __init__(self, zeme: tuple[str, ...]):
        self.zeme = zeme
        self._vlakna: dict[str, threading.Thread] = {}

    def spust(self, zeme: str) -> None:
        """Nic neudělá, když se země stahovat nemá, už se stahuje, nebo databázi máme."""
        cil = server.DB_CESTA if zeme == "CZ" else server.DB_SK_CESTA
        bezi = self._vlakna.get(zeme)
        if zeme not in self.zeme or os.path.exists(cil) or (bezi and bezi.is_alive()):
            return
        self._vlakna[zeme] = threading.Thread(target=self._stahni, args=(zeme, Path(cil)), daemon=True)
        self._vlakna[zeme].start()

    def pockej(self, zeme: str, nejvys: float | None = None) -> bool:
        """True, když už se nestahuje."""
        vlakno = self._vlakna.get(zeme)
        if vlakno:
            vlakno.join(nejvys)
        return not (vlakno and vlakno.is_alive())

    @staticmethod
    def _stahni(zeme: str, cil: Path) -> None:
        if zeme == "CZ":
            import ruian_import as dovoz
        else:
            import sk_adresy_import as dovoz
        try:
            cil.parent.mkdir(parents=True, exist_ok=True)
            for zbytek in cil.parent.glob("stahuji-*"):  # po násilně ukončeném běhu, mladší může patřit jinému asistentovi
                if time.time() - zbytek.stat().st_mtime > 24 * 3600:
                    shutil.rmtree(zbytek, ignore_errors=True)
            # Vlastní složka: dva asistenti můžou stahovat naráz a nesmí si přepsat rozdělaný soubor.
            with tempfile.TemporaryDirectory(prefix="stahuji-", dir=cil.parent) as slozka:
                hotovo = os.path.join(slozka, cil.name)
                dovoz.main(hotovo)
                os.replace(hotovo, cil)
        except (Exception, SystemExit) as e:  # noqa: BLE001
            print(f"stažení adres {zeme}: {type(e).__name__}", file=sys.stderr, flush=True)


STAHOVANI = Stahovani(())


def muze_byt_rodne_cislo(hodnota: str) -> bool:
    """Samotných 9 nebo 10 číslic, i s lomítkem a mezerami. S předponou CZ je to DIČ."""
    return bool(re.fullmatch(r"[0-9]{9,10}", re.sub(r"[\s./-]", "", hodnota)))


def _databaze(kody: tuple[str, ...]) -> tuple[dict, str]:
    """Otevřené databáze a návod pro ty, které chybí."""
    def otevri(z: str):
        return server.hledac() if z == "CZ" else server.hledac_sk()

    konec = time.monotonic() + CEKANI
    hledace, navody = {}, []
    for z in kody:
        if otevri(z) is None:
            STAHOVANI.spust(z)
            hotovo = STAHOVANI.pockej(z, max(0.0, konec - time.monotonic()))
            if otevri(z) is None:
                cil = server.DB_CESTA if z == "CZ" else server.DB_SK_CESTA
                if hotovo and os.path.exists(cil):
                    navody.append(f"{z}: databáze je poškozená nebo ze starší verze, smažte soubor {cil} a připravte ji znovu")
                elif not hotovo:
                    navody.append(f"{z}: adresy se právě stahují, poprvé to trvá pár minut, zkuste to za chvíli znovu")
                elif z in STAHOVANI.zeme:
                    navody.append(f"{z}: stažení adres se nepovedlo, zkontrolujte připojení a zkuste to znovu")
                else:
                    navody.append(f"{z}: server spusťte s přepínačem {PREPINAC[z]}, nebo ve složce projektu python3 {IMPORT[z]}")
                continue
        hledace[z] = otevri(z)
    return hledace, "; ".join(navody)


def _upresneni(dotaz: str, presne: list[dict], navrhy: list[dict]) -> str:
    """Co doplnit, aby zadání sedělo na jedinou adresu."""
    if not presne:
        if not re.search(r"[0-9]", dotaz) and navrhy:
            return "Chybí číslo domu."
        return ("Zadání beze zbytku nesedí na žádnou adresu, `adresy` jsou nejbližší návrhy. Nechte si vybranou potvrdit." if navrhy
                else "V registru se nic podobného nenašlo, zkontrolujte ulici i obec.")
    uvod = "Zadání sedí na víc adres, doplňte "
    if len({(a["zeme"], a["obec"]) for a in presne}) > 1:
        return uvod + "obec nebo PSČ."
    if len({(a["psc"], a["castPlna"]) for a in presne}) > 1:
        return uvod + "část obce nebo PSČ."
    if len({a["cp"].startswith("E") for a in presne}) > 1:
        return uvod + "jestli je číslo popisné, nebo evidenční."
    return uvod + "obě čísla domu, popisné i orientační (třeba 846/1)."


# Číslo domu i se zkratkou, ne však „28. října“ ani PSČ
_CISLO_DOMU = re.compile(r"(?<![0-9])(?:[čc]\.?\s*(?:[po]|ev)\.?\s*)?[0-9]{1,4}[a-zA-Z]?(?:/[0-9]{1,4}[a-zA-Z]?)?\b(?!\s*\.|\s?[0-9]{2}\b)")


def _hledej_adresu(hledace: dict, dotaz: str, kody: tuple[str, ...]) -> tuple[dict | None, list[dict], str]:
    """Jediná jistá adresa (nebo None), návrhy a co doplnit, když jistá není."""
    presne: dict[str, dict] = {}
    for z, h in hledace.items():
        for m, dum in h.presne(dotaz):
            a = zapis_adresu(m, dum, zeme=z)
            presne.setdefault(a["text"], a)
    prvni = list(presne.values())
    jen_chata = len(prvni) == 1 and prvni[0]["cp"].startswith("E") and "ev" not in slova(dotaz)
    if len(prvni) == 1 and not jen_chata and len(hledace) == len(kody):
        return prvni[0], prvni, ""
    videne = {(a["zeme"], a["kod"]) for a in prvni}
    dalsi = [a for a in hledej_vice(hledace, dotaz, zeme=kody, vzdy_zeme=True) if (a["zeme"], a["kod"]) not in videne]
    navrhy = (prvni + dalsi)[:7]
    if len(hledace) < len(kody):
        return None, navrhy, "Neprohledaly se obě země, jistotu proto nemáme. Zadejte jen tu, kde adresa je."
    if jen_chata:
        return None, navrhy, "Pod tím číslem je v registru jen číslo evidenční (chata), ověřte, jestli jde o ni."
    if not navrhy and (bez_cisla := _CISLO_DOMU.sub(" ", dotaz)) != dotaz:
        navrhy = hledej_vice(hledace, bez_cisla, zeme=kody, vzdy_zeme=True)
        if navrhy:
            return None, navrhy, "Místo v registru je, ale takové číslo domu tam není. `adresy` jsou jiné domy, nechte si číslo ověřit."
    return None, navrhy, _upresneni(dotaz, prvni, navrhy)


def najdi_adresu(dotaz: str, zeme: str = "CZ") -> dict:
    kody = parsuj_zeme(zeme)
    hledace, navod = _databaze(kody)
    if not hledace:
        raise ChybaNastroje(f"Databáze adres není připravená. {navod}.")
    jista, navrhy, upresneni = _hledej_adresu(hledace, dotaz, kody)
    vysledek = {
        "jista": jista, **({"upresneni": upresneni} if upresneni else {}), "adresy": navrhy,
        "zdroj": "; ".join(ZDROJ_ADRES[z] for z in hledace), "stav_dat": {z: h.meta["stav"] for z, h in hledace.items()},
    }
    if navod:
        vysledek["varovani"] = f"Prohledala se jen část. {navod}."
    return vysledek


def najdi_firmu(dotaz: str, zeme: str = "CZ") -> dict:
    if firmy.obsahuje_rodne_cislo(dotaz):
        raise RodneCislo("V dotazu může být rodné číslo, proto ho do registru neposíláme. Firmu hledejte podle IČO nebo názvu.")
    kody = parsuj_zeme(zeme)
    try:
        nalez = firmy.hledej_firmy(dotaz, zeme=kody, ares=server.ARES, rpo=server.RPO)
    except firmy.Nedostupne:
        klic = "firmy_nedostupne_oba" if len(kody) > 1 else f"firmy_nedostupne_{kody[0].lower()}"
        raise ChybaNastroje(hlasky.text_hlasky(klic)) from None
    return {"firmy": nalez, "zdroj": "; ".join(ZDROJ_FIREM[z] for z in kody)}


def zkontroluj_udaje(zeme: str = "CZ", overit_vies: bool = False, radky: list[dict] | None = None, **udaje: str) -> dict:
    kody = parsuj_zeme(zeme)
    if radky is None:
        if not udaje:
            raise ChybaNastroje("Pošlete aspoň jeden údaj ke kontrole.")
        return _zkontroluj(kody, overit_vies, [udaje])[0]
    if udaje:
        raise ChybaNastroje("Pošlete buď jednotlivé údaje, nebo `radky`, ne obojí.")
    vysledky = [{"radek": i, **v} for i, v in enumerate(_zkontroluj(kody, overit_vies, radky, hromadne=True), 1)]

    def cisla(podminka: Callable[[dict], bool]) -> list[int]:
        return [v["radek"] for v in vysledky if any(podminka(u) for k, u in v.items() if k != "radek")]

    return {"radky": vysledky, "souhrn": {
        "radku": len(vysledky), "s_chybou": cisla(lambda u: u["ok"] is False),
        "s_upozornenim": cisla(lambda u: u["ok"] is not False and any(k in u for k in ("navrh", "oprava", "varovani"))),
    }}


def _zkontroluj(kody: tuple[str, ...], overit_vies: bool, zaznamy: list[dict], hromadne: bool = False) -> list[dict]:
    spol = {"zeme": kody, "jazyk": hlasky.norm_jazyk(None, kody)}
    jazyk = spol["jazyk"]
    konec_site = time.monotonic() + SIT_NEJVYS
    hledace, navod = _databaze(kody) if any(z.get("adresa", "").strip() for z in zaznamy) else ({}, "")
    dns_odmitnuto = False

    def dns() -> bool:
        nonlocal dns_odmitnuto
        smi = time.monotonic() < konec_site and server.DNS_LIMIT.povoleno("mcp")
        dns_odmitnuto = dns_odmitnuto or not smi
        return smi

    def over_dic(h: str) -> dict:
        if muze_byt_rodne_cislo(h):
            raise RodneCislo("DIČ pošlete i s kódem země, třeba CZ27082440 nebo SK2020273893. Samotných 9 nebo 10 číslic může být "
                             "rodné číslo, proto je nekontrolujeme.")
        h = h.replace("/", "")  # živnostník ho píše i jako CZ 700101/1234
        stihne = time.monotonic() < konec_site
        r = dic.kontrola_dic(h, overit_vies=overit_vies and stihne, jazyk=jazyk)
        if overit_vies and not stihne and r["ok"]:
            return {**r, "vies": None, "varovani": hlasky.text_hlasky("dic_vies_nestihl", jazyk)}
        return r

    def over_adresu(h: str) -> dict:
        if navod:
            return {"ok": None, "varovani": f"Adresu jsme neověřili. {navod}."}
        jista, navrhy, upresneni = _hledej_adresu(hledace, h, kody)
        if jista:
            klice = ("kod", "radek", "castObce", "obec", "psc", "zeme")  # celý záznam vrací najdi_adresu, tady by tabulka narostla
            return {"ok": True, "adresa": {k: jista[k] for k in klice}, "zdroj": ZDROJ_ADRES[jista["zeme"]]}
        return {"ok": False, "chyba": upresneni, "navrhy": [a["text"] for a in navrhy[:3]]}

    kontrola: dict[str, Callable[[str], dict]] = {
        "adresa": over_adresu,
        "email": lambda h: emaily.kontrola_emailu_api(h, povoleno_dns=dns, jazyk=jazyk),
        "domena": lambda h: emaily.kontrola_domeny(h, povoleno_dns=dns, jazyk=jazyk),
        "telefon": lambda h: kontroly.kontrola_telefonu(h, **spol),
        "ucet": lambda h: kontroly.kontrola_uctu(h, **spol),
        "iban": lambda h: iban.kontrola_iban(h, jazyk=jazyk),
        "jmeno": lambda h: jmena.kontrola_jmena(h, **spol),
        "stat": lambda h: zeme_sveta.kontrola_zeme_api(h, jazyk=jazyk, i_slovensky="SK" in kody),
        "dic": over_dic,
        "datovka": lambda h: datovky.kontrola_id_ds(h, **spol),
        "nace": lambda h: nace.kontrola_nace(h, **spol),
    }

    def jeden(pole: str, hodnota: str) -> dict:
        nonlocal dns_odmitnuto
        dns_odmitnuto = False
        try:
            r = kontrola[pole](hodnota)
        except RodneCislo as e:
            if not hromadne:
                raise
            return {"ok": False, "chyba": str(e)}
        return {**r, "varovani": hlasky.text_hlasky("domena_neoverena", jazyk)} if dns_odmitnuto and r["ok"] else r

    return [{k: jeden(k, h) for k, h in z.items() if h.strip()} for z in zaznamy]


def ucet_na_iban(ucet: str, zeme: str = "CZ") -> dict:
    return iban.ucet_na_iban(ucet, zeme, jazyk=hlasky.norm_jazyk(None, (zeme,)))


def _emailove_domeny(dotaz: str, zeme: str) -> list[dict]:
    schranka, _, zacatek = dotaz.strip().rpartition("@")
    domeny = [d for d in emaily.naseptavac_domeny(zeme) if d.startswith(zacatek.lower())][:7]
    return [{"text": f"{schranka}@{d}" if schranka else d, "domena": d} for d in domeny]


def hledej_v_ciselniku(ciselnik: str, dotaz: str = "", zeme: str = "CZ") -> dict:
    kody = parsuj_zeme(zeme)
    if not dotaz:
        if ciselnik != "banky":
            raise ChybaNastroje("Chybí argument dotaz. Bez něj jde vypsat jen seznam bank.")
        return {"polozky": [b for z in kody for b in iban.seznam_bank(z)]}
    jazyk = hlasky.norm_jazyk(None, kody)
    hledani: dict[str, Callable[[], list[dict]]] = {
        "banky": lambda: iban.najdi_banku(dotaz, kody[0] if len(kody) == 1 else None),
        "zeme": lambda: zeme_sveta.hledej_zemi(dotaz, jazyk=jazyk, i_slovensky="SK" in kody),
        "datovky": lambda: datovky.hledej_datovku(dotaz, zeme=kody),
        "nace": lambda: nace.hledej_nace(dotaz, zeme=kody, jazyk=jazyk),
        "krestni_jmena": lambda: jmena.hledej_jmena(dotaz, "krestni", zeme=kody),
        "prijmeni": lambda: jmena.hledej_jmena(dotaz, "prijmeni", zeme=kody),
        "emailove_domeny": lambda: _emailove_domeny(dotaz, "SK" if kody == ("SK",) else "CZ"),
    }
    return {"polozky": hledani[ciselnik]()}


def _text(popis: str, nejvic: int) -> dict:
    return {"type": "string", "description": popis, "maxLength": nejvic}


_ZEME = {"type": "string", "enum": ["CZ", "SK", "CZ,SK"], "default": "CZ", "description": "Česko, Slovensko, nebo obojí"}
_JEDNA_ZEME = {**_ZEME, "enum": ["CZ", "SK"], "description": "Česko, nebo Slovensko"}
_UDAJE = {
    "adresa": _text("Ulice, číslo a obec. `ok` je true, jen když sedí na jedinou skutečnou adresu, a null, když chybí databáze.", 120),
    "email": _text("E-mailová adresa", 200),
    "domena": _text("Doména nebo adresa webu", 255),
    "telefon": _text("Telefon, bez předvolby se bere podle země", 40),
    "ucet": _text("Domácí číslo účtu, třeba 19-2000145399/0800", 40),
    "iban": _text("IBAN", 40),
    "jmeno": _text("Jméno a příjmení, i s tituly", 120),
    "stat": _text("Název státu", 80),
    "dic": _text("DIČ z EU i s kódem země, třeba CZ27082440. U českého s 9 nebo 10 číslicemi (živnostník) kontroluje jen tvar.", 24),
    "datovka": _text("ID datové schránky", 60),
    "nace": _text("Kód oboru CZ-NACE nebo SK NACE", 20),
}


def _nastroj(funkce: Callable[..., dict], titulek: str, popis: str, pole: dict, povinne: list[str], ven: bool) -> dict:
    schema = {"type": "object", "properties": pole, "additionalProperties": False}
    if povinne:
        schema["required"] = povinne
    return {"funkce": funkce, "popis": {
        "name": funkce.__name__, "title": titulek, "description": popis, "inputSchema": schema,
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": ven},
    }}


NASTROJE = {n["popis"]["name"]: n for n in (
    _nastroj(najdi_adresu, "Najít adresu",
             "Najde skutečnou českou nebo slovenskou adresu s PSČ. Snese překlepy, chybějící háčky i zkratky. Když zadání sedí "
             "na jedinou adresu, je v `jista` a můžete ji rovnou použít. Jinak je `jista` prázdná, `upresneni` říká, co doplnit, "
             "a `adresy` je až 7 návrhů na výběr: sami z nich nevybírejte, zeptejte se.",
             {"dotaz": _text("Ulice, číslo a obec, třeba „dlouha 5 praha“", 120), "zeme": _ZEME}, ["dotaz"], False),
    _nastroj(najdi_firmu, "Najít firmu",
             "Najde až 7 firem podle IČO nebo názvu v ARES (Česko) nebo RPO (Slovensko, bez DIČ), se sídlem a stavem. "
             "Dotaz se posílá do registru, neposílejte v něm rodné číslo.",
             {"dotaz": _text("IČO nebo název firmy", 120), "zeme": _ZEME}, ["dotaz"], True),
    _nastroj(zkontroluj_udaje, "Zkontrolovat údaje",
             "Zkontroluje jeden nebo víc údajů jednoho člověka či firmy, nebo přes `radky` celou tabulku najednou. U každého údaje "
             "vrátí `ok` a podle potřeby `chyba`, `navrh`, `oprava`, `varovani` a `format`. U e-mailu ověřuje doménu v DNS, "
             "ne to, jestli schránka existuje.",
             {
                 **_UDAJE,
                 "radky": {"type": "array", "minItems": 1, "maxItems": NEJVIC_RADKU,
                           "description": f"Místo jednotlivých údajů až {NEJVIC_RADKU} záznamů se stejnými poli, prázdná se přeskočí. "
                                          "Delší seznam pošlete po částech.",
                           "items": {"type": "object", "additionalProperties": False, "minProperties": 1,
                                     "properties": {k: {"type": "string", "maxLength": p["maxLength"]} for k, p in _UDAJE.items()}}},
                 "overit_vies": {"type": "boolean", "default": False, "description": "Ověřit DIČ živě v registru EU VIES"},
                 "zeme": {**_ZEME, "description": "Podle pravidel které země kontrolovat"},
             }, [], True),
    _nastroj(ucet_na_iban, "Převést účet na IBAN",
             "Převede české nebo slovenské číslo účtu na IBAN a doplní banku a BIC.",
             {"ucet": _text("Číslo účtu s kódem banky, třeba 19-2000145399/0800", 40), "zeme": _JEDNA_ZEME}, ["ucet"], False),
    _nastroj(hledej_v_ciselniku, "Hledat v číselníku",
             "Najde až 7 položek v číselníku: banky (kód, BIC), země světa (ISO kódy, předvolby), datové schránky úřadů, "
             "obory NACE, křestní jména, příjmení nebo známé e-mailové domény (doplní i rozepsaný e-mail). "
             "Banky bez `dotaz` vrátí celý seznam.",
             {"ciselnik": {"type": "string",
                           "enum": ["banky", "zeme", "datovky", "nace", "krestni_jmena", "prijmeni", "emailove_domeny"]},
              "dotaz": _text("Název, jeho začátek nebo kód, u e-mailu třeba „jan@sez“", 120), "zeme": _ZEME}, ["ciselnik"], False),
)}


def over_argumenty(schema: dict, argumenty: object, kde: str = "") -> dict:
    """Ta část JSON Schema, kterou nástroje používají. Hlášky jmenují pole, nikdy ne hodnotu."""
    if not isinstance(argumenty, dict):
        raise ChybaNastroje(f"{kde.rstrip('.') or 'Argumenty'}: musí to být objekt.")
    if len(argumenty) < schema.get("minProperties", 0):
        raise ChybaNastroje(f"{kde.rstrip('.')}: chybí údaje.")
    pole = schema["properties"]
    if set(argumenty) - set(pole):
        raise ChybaNastroje(f"Neznámý argument{' v ' + kde.rstrip('.') if kde else ''}. Povolené jsou: {', '.join(pole)}.")
    for jmeno in schema.get("required", []):
        if jmeno not in argumenty:
            raise ChybaNastroje(f"Chybí argument {jmeno}.")
    for jmeno, hodnota in argumenty.items():
        p = pole[jmeno]
        jmeno = kde + jmeno
        if p["type"] == "boolean":
            if not isinstance(hodnota, bool):
                raise ChybaNastroje(f"Argument {jmeno} musí být true nebo false.")
            continue
        if p["type"] == "array":
            if not isinstance(hodnota, list) or not p["minItems"] <= len(hodnota) <= p["maxItems"]:
                raise ChybaNastroje(f"Argument {jmeno} musí být seznam s {p['minItems']} až {p['maxItems']} položkami.")
            for i, polozka in enumerate(hodnota, 1):
                over_argumenty(p["items"], polozka, f"{jmeno}[{i}].")
            continue
        if not isinstance(hodnota, str) or not (hodnota.strip() or kde):  # v tabulce bývají prázdné buňky
            raise ChybaNastroje(f"Argument {jmeno} musí být neprázdný text.")
        if len(hodnota) > p.get("maxLength", len(hodnota)):
            raise ChybaNastroje(f"Argument {jmeno} může mít nejvýš {p['maxLength']} znaků.")
        if "enum" in p and hodnota not in p["enum"]:
            raise ChybaNastroje(f"Argument {jmeno} musí být jedna z hodnot: {' | '.join(p['enum'])}.")
    return argumenty


def zavolej(parametry: dict) -> dict:
    jmeno = parametry.get("name")
    n = NASTROJE.get(jmeno) if isinstance(jmeno, str) else None
    if n is None:
        raise ChybaProtokolu(-32602, "Neznámý nástroj")
    try:
        data = n["funkce"](**over_argumenty(n["popis"]["inputSchema"], parametry.get("arguments", {})))
    except ChybaNastroje as e:
        return {"content": [{"type": "text", "text": str(e)}], "isError": True}
    except Exception as e:  # noqa: BLE001
        print(f"chyba {jmeno}: {type(e).__name__}", file=sys.stderr, flush=True)  # bez textu, mohl by v něm být dotaz
        return {"content": [{"type": "text", "text": "Interní chyba nástroje."}], "isError": True}
    return {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}], "structuredContent": data, "isError": False}


class Mcp:
    def __init__(self) -> None:
        self.navazano = False  # starší klient začal přes `initialize`, jeho další dotazy verzi nenesou

    def _vyrid(self, metoda: str, parametry: object) -> dict:
        if not isinstance(parametry, dict):
            raise ChybaProtokolu(-32602, "params musí být objekt")
        if metoda == "initialize":
            self.navazano = True
            chce = parametry.get("protocolVersion")
            return {"protocolVersion": chce if chce in VERZE_STARSI else VERZE_STARSI[0], "capabilities": {"tools": {}},
                    "serverInfo": INFO, "instructions": POKYNY}
        meta = parametry.get("_meta")
        meta = meta if isinstance(meta, dict) else {}
        verze = meta.get(PREDPONA + "protocolVersion")
        novy = verze is not None or not self.navazano
        if novy:
            if not isinstance(verze, str):
                raise ChybaProtokolu(-32602, f"V _meta chybí {PREDPONA}protocolVersion, starší klient začíná přes initialize")
            if verze not in VERZE_NOVE:
                raise ChybaProtokolu(-32022, "Unsupported protocol version", {"supported": list(VERZE_NOVE), "requested": verze})
            if not isinstance(meta.get(PREDPONA + "clientCapabilities"), dict):
                raise ChybaProtokolu(-32602, f"V _meta chybí {PREDPONA}clientCapabilities")
        cache = {"ttlMs": 3_600_000, "cacheScope": "public"} if novy else {}
        if metoda == "tools/list":
            vysledek = {"tools": [n["popis"] for n in NASTROJE.values()], **cache}
        elif metoda == "tools/call":
            vysledek = zavolej(parametry)
        elif metoda == "server/discover" and novy:
            vysledek = {"supportedVersions": list(VERZE_NOVE), "capabilities": {"tools": {}}, "instructions": POKYNY, **cache}
        elif metoda == "ping" and not novy:
            vysledek = {}
        else:
            raise ChybaProtokolu(-32601, "Neznámá metoda")
        return {"resultType": "complete", **vysledek, "_meta": {PREDPONA + "serverInfo": INFO}} if novy else vysledek

    def zprava(self, z: object) -> dict | None:
        """Jedna zpráva JSON-RPC na odpověď. Oznámení (bez id) odpověď nemá."""
        id_ = z.get("id") if isinstance(z, dict) else None
        ma_id = isinstance(id_, (str, int)) and not isinstance(id_, bool)
        if (not isinstance(z, dict) or z.get("jsonrpc") != "2.0" or not isinstance(z.get("method"), str)
                or ("id" in z and not ma_id)):
            return {"jsonrpc": "2.0", **({"id": id_} if ma_id else {}), "error": {"code": -32600, "message": "Neplatná zpráva"}}
        if "id" not in z:
            return None
        try:
            return {"jsonrpc": "2.0", "id": id_, "result": self._vyrid(z["method"], z.get("params", {}))}
        except ChybaProtokolu as e:
            return {"jsonrpc": "2.0", "id": id_, "error": e.chyba}

    def obsluhuj(self, vstup: BinaryIO, vystup: BinaryIO) -> None:
        """Jeden řádek je jedna zpráva. Konec vstupu znamená, že klient skončil."""
        for radek in vstup:
            if not radek.strip():
                continue
            try:
                z = json.loads(radek)
            except (ValueError, RecursionError):
                odpoved = {"jsonrpc": "2.0", "error": {"code": -32700, "message": "Zpráva není platný JSON"}}
            else:
                odpoved = self.zprava(z)
            if odpoved is not None:
                vystup.write(json.dumps(odpoved).encode("ascii") + b"\n")
                vystup.flush()


def main() -> None:
    global STAHOVANI
    vystup = sys.stdout.buffer
    sys.stdout = sys.stderr  # na stdout smí jen protokol, hlášky ostatních modulů by ho rozbily
    data = slozka_dat(Path(__file__).resolve().parent)
    if "RUIAN_DB" not in os.environ:
        server.DB_CESTA = str(data / "ruian.sqlite")
    if "SK_DB" not in os.environ:
        server.DB_SK_CESTA = str(data / "ra_sk.sqlite")
    sk = "--stahni-sk" in sys.argv[1:] or os.environ.get("STAHNI_SK", "").lower() in ("1", "true")
    STAHOVANI = Stahovani((*(("CZ",) if "--stahni" in sys.argv[1:] else ()), *(("SK",) if sk else ())))
    for z in STAHOVANI.zeme:
        STAHOVANI.spust(z)
    if STAHOVANI.zeme and sys.stdin.isatty():  # pustil to člověk v terminálu, ne asistent
        chybi = [z for z in STAHOVANI.zeme if not (STAHOVANI.pockej(z) and (server.hledac() if z == "CZ" else server.hledac_sk()))]
        if chybi:
            sys.exit(f"Adresy se nepodařilo připravit ({', '.join(chybi)}), zkuste to znovu.")
        print(f"Adresy jsou připravené ve složce {data}. Teď server přidejte do asistenta, návod je v README.")
        return
    try:
        Mcp().obsluhuj(sys.stdin.buffer, vystup)
    except (KeyboardInterrupt, BrokenPipeError):
        pass


if __name__ == "__main__":
    main()
