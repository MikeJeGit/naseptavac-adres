#!/usr/bin/env python3
"""MCP server: stejná data a kontroly jako HTTP API, ale pro AI asistenty (Claude a další). Jen standardní knihovna.

Běží lokálně, asistent si ho spouští sám a mluví s ním přes stdin a stdout:

    claude mcp add naseptavac-adres -- /cesta/.venv/bin/python /cesta/mcp_server.py

Umí protokol MCP 2026-07-28 (bez navazování spojení) i starší 2025-11-25 a 2025-06-18 (s `initialize`).
Dotazy se neukládají ani nelogují, na stderr jde při chybě jen její druh. Co asistent pošle a dostane, vidí i jeho
poskytovatel, proto DIČ s rodným číslem odmítáme na vstupu a škrtáme z výsledků.
"""
from __future__ import annotations

import json
import re
import sys
from collections.abc import Callable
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
from hledani import hledej_vice, parsuj_zeme
from kontrola_verze import aktualni_verze

VERZE_NOVE = ("2026-07-28",)
VERZE_STARSI = ("2025-11-25", "2025-06-18")  # od nejnovější
PREDPONA = "io.modelcontextprotocol/"
INFO = {"name": "naseptavac-adres", "title": "Našeptávač adres", "version": aktualni_verze()}
POKYNY = (
    "České a slovenské adresy, firmy a kontroly údajů z formulářů. Výchozí země je Česko, za Slovensko pošlete zeme=SK. "
    "Neposílejte rodná čísla ani DIČ živnostníka s 9 nebo 10 číslicemi, server je odmítne. "
    "Když adresy nebo slovenské firmy zobrazujete, uveďte zdroj z pole `zdroj`."
)
ZDROJ_ADRES = {"CZ": "RÚIAN, ČÚZK, CC BY 4.0", "SK": "Register adries, MV SR, CC0 1.0"}
ZDROJ_FIREM = {"CZ": "ARES, MF ČR", "SK": "Register právnických osôb, ŠÚ SR, CC BY 4.0"}
IMPORT = {"CZ": "ruian_import.py data/ruian.sqlite", "SK": "sk_adresy_import.py data/ra_sk.sqlite"}


class ChybaNastroje(Exception):
    """Chyba, kterou má asistent vidět a může podle ní dotaz opravit. Text nesmí obsahovat zadané údaje."""


class ChybaProtokolu(Exception):
    def __init__(self, kod: int, text: str, data: dict | None = None):
        super().__init__(text)
        self.chyba = {"code": kod, "message": text, **({"data": data} if data else {})}


def muze_byt_rodne_cislo(hodnota: str) -> bool:
    """České DIČ živnostníka nebo samotné rodné číslo, i s lomítkem a mezerami."""
    return bool(re.fullmatch(r"(?:CZ)?[0-9]{9,10}", re.sub(r"[\s./-]", "", hodnota).upper()))


def _odmitni_rodne_cislo(hodnota: str) -> None:
    if muze_byt_rodne_cislo(hodnota):
        raise ChybaNastroje("Údaj s 9 nebo 10 číslicemi může být rodné číslo, proto ho tu nekontrolujeme. Firmu hledejte podle IČO.")


def najdi_adresu(dotaz: str, zeme: str = "CZ") -> dict:
    kody = parsuj_zeme(zeme)
    hledace = {z: server.hledac() if z == "CZ" else server.hledac_sk() for z in kody}
    chybi = [z for z in kody if hledace[z] is None]
    navod = "; ".join(f"{z}: python3 {IMPORT[z]}" for z in chybi)
    if len(chybi) == len(kody):
        raise ChybaNastroje(f"Chybí databáze adres nebo nejde otevřít. Sestavíte ji ve složce projektu příkazem {navod}")
    vysledek = {
        "adresy": hledej_vice(hledace, dotaz, zeme=kody, vzdy_zeme=True),
        "zdroj": "; ".join(ZDROJ_ADRES[z] for z in kody if z not in chybi),
    }
    if chybi:
        vysledek["varovani"] = f"Prohledala se jen část, chybí databáze adres ({navod})."
    return vysledek


def najdi_firmu(dotaz: str, zeme: str = "CZ") -> dict:
    _odmitni_rodne_cislo(dotaz)
    kody = parsuj_zeme(zeme)
    try:
        nalez = firmy.hledej_firmy(dotaz, zeme=kody, ares=server.ARES, rpo=server.RPO)
    except firmy.Nedostupne:
        klic = "firmy_nedostupne_oba" if len(kody) > 1 else f"firmy_nedostupne_{kody[0].lower()}"
        raise ChybaNastroje(hlasky.text_hlasky(klic)) from None
    # ARES vrací u živnostníků DIČ s rodným číslem. Položky jsou sdílené s pamětí, proto se mění jen kopie.
    bez_rc = [{**f, "dic": "", "dic_skryto": True} if muze_byt_rodne_cislo(f["dic"]) else f for f in nalez]
    return {"firmy": bez_rc, "zdroj": "; ".join(ZDROJ_FIREM[z] for z in kody)}


def zkontroluj_udaje(zeme: str = "CZ", overit_vies: bool = False, **udaje: str) -> dict:
    if not udaje:
        raise ChybaNastroje("Pošlete aspoň jeden údaj ke kontrole.")
    if "dic" in udaje:
        _odmitni_rodne_cislo(udaje["dic"])
    kody = parsuj_zeme(zeme)
    spol = {"zeme": kody, "jazyk": hlasky.norm_jazyk(None, kody)}
    jazyk = spol["jazyk"]

    def dns() -> bool:
        return server.DNS_LIMIT.povoleno("mcp")

    kontrola: dict[str, Callable[[str], dict]] = {
        "email": lambda h: emaily.kontrola_emailu_api(h, povoleno_dns=dns, jazyk=jazyk),
        "domena": lambda h: emaily.kontrola_domeny(h, povoleno_dns=dns, jazyk=jazyk),
        "telefon": lambda h: kontroly.kontrola_telefonu(h, **spol),
        "ucet": lambda h: kontroly.kontrola_uctu(h, **spol),
        "iban": lambda h: iban.kontrola_iban(h, jazyk=jazyk),
        "jmeno": lambda h: jmena.kontrola_jmena(h, **spol),
        "stat": lambda h: zeme_sveta.kontrola_zeme_api(h, jazyk=jazyk, i_slovensky="SK" in kody),
        "dic": lambda h: dic.kontrola_dic(h, overit_vies=overit_vies, jazyk=jazyk),
        "datovka": lambda h: datovky.kontrola_id_ds(h, **spol),
        "nace": lambda h: nace.kontrola_nace(h, **spol),
    }
    return {k: kontrola[k](h) for k, h in udaje.items()}


def ucet_na_iban(ucet: str, zeme: str = "CZ") -> dict:
    return iban.ucet_na_iban(ucet, zeme, jazyk=hlasky.norm_jazyk(None, (zeme,)))


def hledej_v_ciselniku(ciselnik: str, dotaz: str, zeme: str = "CZ") -> dict:
    kody = parsuj_zeme(zeme)
    jazyk = hlasky.norm_jazyk(None, kody)
    hledani: dict[str, Callable[[], list[dict]]] = {
        "banky": lambda: iban.najdi_banku(dotaz, kody[0] if len(kody) == 1 else None),
        "zeme": lambda: zeme_sveta.hledej_zemi(dotaz, jazyk=jazyk, i_slovensky="SK" in kody),
        "datovky": lambda: datovky.hledej_datovku(dotaz, zeme=kody),
        "nace": lambda: nace.hledej_nace(dotaz, zeme=kody, jazyk=jazyk),
        "krestni_jmena": lambda: jmena.hledej_jmena(dotaz, "krestni", zeme=kody),
        "prijmeni": lambda: jmena.hledej_jmena(dotaz, "prijmeni", zeme=kody),
    }
    return {"polozky": hledani[ciselnik]()}


def _text(popis: str, nejvic: int) -> dict:
    return {"type": "string", "description": popis, "maxLength": nejvic}


_ZEME = {"type": "string", "enum": ["CZ", "SK", "CZ,SK"], "default": "CZ", "description": "Česko, Slovensko, nebo obojí"}
_JEDNA_ZEME = {**_ZEME, "enum": ["CZ", "SK"], "description": "Česko, nebo Slovensko"}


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
             "Najde až 7 skutečných českých nebo slovenských adres s PSČ. Snese překlepy, chybějící háčky i zkratky. "
             "Prázdný seznam znamená, že nic neodpovídá.",
             {"dotaz": _text("Ulice, číslo a obec, třeba „dlouha 5 praha“", 120), "zeme": _ZEME}, ["dotaz"], False),
    _nastroj(najdi_firmu, "Najít firmu",
             "Najde až 7 firem podle IČO nebo názvu v ARES (Česko) nebo RPO (Slovensko, bez DIČ), se sídlem a stavem. "
             "Dotaz se posílá do registru. `dic_skryto` znamená, že DIČ existuje, ale obsahuje rodné číslo.",
             {"dotaz": _text("IČO nebo název firmy", 120), "zeme": _ZEME}, ["dotaz"], True),
    _nastroj(zkontroluj_udaje, "Zkontrolovat údaje",
             "Zkontroluje jeden nebo víc údajů najednou. U každého vrátí `ok` a podle potřeby `chyba`, `navrh`, `oprava`, "
             "`varovani` a `format`. U e-mailu ověřuje doménu v DNS, ne to, jestli schránka existuje.",
             {
                 "email": _text("E-mailová adresa", 200),
                 "domena": _text("Doména nebo adresa webu", 255),
                 "telefon": _text("Telefon, bez předvolby se bere podle země", 40),
                 "ucet": _text("Domácí číslo účtu, třeba 19-2000145399/0800", 40),
                 "iban": _text("IBAN", 40),
                 "jmeno": _text("Jméno a příjmení, i s tituly", 120),
                 "stat": _text("Název státu", 80),
                 "dic": _text("DIČ firmy z EU i s kódem země. České s 9 nebo 10 číslicemi odmítne (rodné číslo).", 24),
                 "datovka": _text("ID datové schránky", 60),
                 "nace": _text("Kód oboru CZ-NACE nebo SK NACE", 20),
                 "overit_vies": {"type": "boolean", "default": False, "description": "Ověřit DIČ živě v registru EU VIES"},
                 "zeme": {**_ZEME, "description": "Podle pravidel které země kontrolovat"},
             }, [], True),
    _nastroj(ucet_na_iban, "Převést účet na IBAN",
             "Převede české nebo slovenské číslo účtu na IBAN a doplní banku a BIC.",
             {"ucet": _text("Číslo účtu s kódem banky, třeba 19-2000145399/0800", 40), "zeme": _JEDNA_ZEME}, ["ucet"], False),
    _nastroj(hledej_v_ciselniku, "Hledat v číselníku",
             "Najde až 7 položek v číselníku: banky (kód, BIC), země světa (ISO kódy, předvolby), datové schránky úřadů, "
             "obory NACE, křestní jména nebo příjmení.",
             {"ciselnik": {"type": "string", "enum": ["banky", "zeme", "datovky", "nace", "krestni_jmena", "prijmeni"]},
              "dotaz": _text("Název, jeho začátek nebo kód", 120), "zeme": _ZEME}, ["ciselnik", "dotaz"], False),
)}


def over_argumenty(schema: dict, argumenty: object) -> dict:
    """Ta část JSON Schema, kterou nástroje používají. Hlášky jmenují pole, nikdy ne hodnotu."""
    if not isinstance(argumenty, dict):
        raise ChybaNastroje("Argumenty musí být objekt.")
    pole = schema["properties"]
    if set(argumenty) - set(pole):
        raise ChybaNastroje(f"Neznámý argument. Povolené jsou: {', '.join(pole)}.")
    for jmeno in schema.get("required", []):
        if jmeno not in argumenty:
            raise ChybaNastroje(f"Chybí argument {jmeno}.")
    for jmeno, hodnota in argumenty.items():
        p = pole[jmeno]
        if p["type"] == "boolean":
            if not isinstance(hodnota, bool):
                raise ChybaNastroje(f"Argument {jmeno} musí být true nebo false.")
            continue
        if not isinstance(hodnota, str) or not hodnota.strip():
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
    vystup = sys.stdout.buffer
    sys.stdout = sys.stderr  # na stdout smí jen protokol, hlášky ostatních modulů by ho rozbily
    try:
        Mcp().obsluhuj(sys.stdin.buffer, vystup)
    except (KeyboardInterrupt, BrokenPipeError):
        pass


if __name__ == "__main__":
    main()
