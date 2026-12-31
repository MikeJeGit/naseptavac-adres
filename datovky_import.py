#!/usr/bin/env python3
"""Obnoví datovky_ovm.json z otevřeného seznamu datových schránek OVM (DIA / ISDS).

Vyřazuje podtyp 15 a všechny záznamy se jménem fyzické osoby, aby soubor obsahoval jen veřejné instituce
(úřady, soudy, obce, ministerstva, školy) a firmy s jejich pravomocí. Seznam má u zástupců exekutorů a hostujících
správců jméno člověka jen v názvu schránky, proto se kontroluje i ten.
"""
from __future__ import annotations

import gzip
import io
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import stazeni

OVM_URL = "https://www.datovka.gov.cz/sds/datafile?format=xml&service=seznam_ds_ovm_gov"
NS = {"ds": "http://seznam.gov.cz/ovm/datafile/seznam_ds/v1"}
NEJVIC = 100 * 2**20
_PROFESE = re.compile(r"\bsoudní\s+exekutor|\bzástupce\s+(?:SE\b|JUDr|Mgr)|\bhostující\s+insolvenční\s+správce", re.IGNORECASE)
_TITUL_NA_ZACATKU = re.compile(r"^(?:judr|mudr|mvdr|phdr|rndr|paeddr|thdr|mgr|ing|bc|doc|prof|dr)\b", re.IGNORECASE)
_SPRAVCE = re.compile(r"\binsolvenční\s+správ(?:ce|kyně)\b", re.IGNORECASE)
_FIRMA = re.compile(r"\ba\s+spol\b|\bspol\.|\bv\.\s*o\.\s*s\b|\bs\.\s*r\.\s*o\b|\bk\.\s*s\b|\ba\.\s*s\b", re.IGNORECASE)


def je_osoba(nazev: str) -> bool:
    """Pozná schránku vedenou na člověka podle názvu. Společnosti („Vzorová a spol.“) zůstávají."""
    if _PROFESE.search(nazev):
        return True
    return bool(_TITUL_NA_ZACATKU.match(nazev) or _SPRAVCE.search(nazev)) and not _FIRMA.search(nazev)


def nacti_ovm() -> list[list[str]]:
    xml_data = stazeni.stahni(OVM_URL, {"www.datovka.gov.cz"}, NEJVIC)
    if xml_data[:2] == b"\x1f\x8b":
        with gzip.open(io.BytesIO(xml_data)) as f:
            xml_data = f.read(NEJVIC + 1)
        if len(xml_data) > NEJVIC:
            raise stazeni.Odmitnuto("Rozbalený seznam OVM je podezřele velký, import končí.")
    koren = ET.fromstring(xml_data)
    polozky: list[list[str]] = []
    for box in koren.findall("ds:box", NS):
        podtyp = (box.findtext("ds:subtype", "", NS) or "").strip()
        jmeno = (box.findtext("ds:name/ds:person/ds:firstName", "", NS) or "").strip()
        prijmeni = (box.findtext("ds:name/ds:person/ds:lastName", "", NS) or "").strip()
        # Fyzické osoby (notáři, exekutoři, insolvenční správci FO) vynecháme
        if podtyp == "15" or jmeno or prijmeni:
            continue
        id_ds = (box.findtext("ds:id", "", NS) or "").strip().lower()
        nazev = " ".join((box.findtext("ds:name/ds:tradeName", "", NS) or "").split())
        ico = (box.findtext("ds:ico", "", NS) or "").strip()
        obec = " ".join((box.findtext("ds:address/ds:city", "", NS) or "").split())
        psc = (box.findtext("ds:address/ds:zip", "", NS) or "").strip()
        if id_ds and nazev and not je_osoba(nazev):
            polozky.append([id_ds, ico, nazev, obec, psc])
    if len(polozky) < 5000:
        raise SystemExit("Seznam OVM vypadá neúplně, datovky_ovm.json zůstává beze změny.")
    polozky.sort(key=lambda x: (x[2].lower(), x[0]))
    return polozky


def main(cesta: Path | None = None) -> None:
    cil = cesta or (Path(__file__).resolve().parent / "datovky_ovm.json")
    data = nacti_ovm()
    stazeni.zapis(cil, json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n")
    velikost_mb = cil.stat().st_size / (1024 * 1024)
    print(f"hotovo: {len(data)} datových schránek OVM ({velikost_mb:.2f} MB) -> {cil.name}")


if __name__ == "__main__":
    main()
