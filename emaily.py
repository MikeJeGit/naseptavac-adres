"""Kontrola e-mailu a domén: tvar, koncovky podle IANA, překlepy u světových i českých serverů, jednorázové schránky a DNS.

Datové soubory vedle tohoto modulu:
- postovni_servery.json: 75+ světových i českých/slovenských e-mailových služeb a jejich domény (ověření: postovni_servery_overeni.py)
- tld.txt: úplný seznam koncovek domén od IANA (obnova: tld_import.py)
- jednorazove.txt: seznam jednorázových e-mailových domén (CC0)

Poznámka k DNS: NXDOMAIN znamená, že doména není v provozu (nemá aktivní zónu v DNS), ne nutně, že není registrovaná.
Ven ze serveru jde jen samotná doména (nikdy celý e-mail ani cesta URL) a dotazy se nelogují.
"""
from __future__ import annotations

import ipaddress
import json
import os
import re
import sys
import threading
import time
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

from hlasky import text_hlasky

ZDE = Path(__file__).resolve().parent
sys.path.insert(0, str(ZDE / "vendor"))
try:
    import dns.exception
    import dns.resolver
except ImportError:  # bez dnspython se existence domény neověřuje
    dns = None

DNS_KONTROLA = os.environ.get("DNS_KONTROLA", "1") == "1"

# Jednoznačné překlepy neexistujících koncovek (žádný klíč nesmí být platná IANA TLD).
# .kz (Kazachstán) a další skutečné TLD (.co, .cm, .om, .cy, .cx, .cv, .ne) se nikdy nepřepisují.
OPRAVY_TLD: dict[str, str] = {
    "con": "com", "cmo": "com", "ocm": "com", "vom": "com", "xom": "com", "comm": "com", "c0m": "com",
    "coom": "com", "copm": "com", "cpm": "com", "clm": "com", "ckm": "com", "cim": "com", "comn": "com",
    "comp": "com", "cok": "com",
    "czz": "cz", "czx": "cz", "czc": "cz", "czs": "cz", "caz": "cz", "zc": "cz",
    "ner": "net", "nte": "net", "nett": "net", "netn": "net", "nrt": "net", "neet": "net",
    "rog": "org", "ogr": "org", "orgg": "org",
    "skk": "sk",
    "euu": "eu",
    "dee": "de",
    "edd": "edu",
    "gvo": "gov",
    "inof": "info", "ifno": "info",
}

# Existující koncovky, které vypadají jako překlep jiných koncovek: nikdy se nepřepisují samy,
# jen nabídnou návrh ke kliknutí, když je název známá poštovní schránka (.kz se neřeší vůbec).
PODOBNE_TLD: dict[str, frozenset[str]] = {
    "com": frozenset({"co", "cm", "om"}),
    "cz": frozenset({"cy", "cx", "cv"}),
    "net": frozenset({"ne"}),
}

# Jedinečné značky schránek, kde uživatelé v ČR běžně zamění .cz/.com/.sk (např. gmail.cz -> gmail.com, seznam.com -> seznam.cz).
_ZNACKY_JINA_TLD: frozenset[str] = frozenset({
    "gmail.com", "seznam.cz", "centrum.cz", "volny.cz", "tiscali.cz",
    "outlook.com", "hotmail.com", "icloud.com", "yahoo.com",
    "proton.me", "protonmail.com", "azet.sk", "zoznam.sk",
})
_ZAMENITELNE_TLD: frozenset[str] = frozenset({"cz", "com", "sk"})

# Vícedílné veřejné koncovky běžné u poštovních serverů (pro správné dělení yahoo.co.uk, uol.com.br apod.).
_VICEDILNE_TLD: tuple[str, ...] = (
    "co.uk", "co.jp", "co.in", "co.nz", "co.za", "co.kr", "co.id", "co.il", "co.th",
    "com.br", "com.au", "com.ar", "com.mx", "com.tr", "com.tw", "com.sg", "com.hk",
    "com.co", "com.my", "com.pe", "com.ph", "com.ve", "com.vn", "com.gr", "com.pt",
    "net.au", "ne.jp",
)

# Vyhrazené nebo vnitřní koncovky, které se nikdy nesmí posílat do veřejného DNS (RFC 2606 / 6761 / 6762 / 8375).
_VNITRNI_TLD: frozenset[str] = frozenset({
    "local", "localhost", "internal", "lan", "home", "arpa", "corp",
    "intranet", "localdomain", "private", "test", "example", "invalid",
})

_MISTNI = re.compile(r"[^\s@.]+(\.[^\s@.]+)*")
_STITEK_ASCII = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_TLD_ASCII = re.compile(r"^(?:[a-z]{2,}|xn--[a-z0-9-]{2,})$")

_VYCHOZI_CZ = [
    "gmail.com", "seznam.cz", "email.cz", "post.cz", "centrum.cz", "volny.cz", "atlas.cz", "tiscali.cz",
    "outlook.com", "outlook.cz", "hotmail.com", "live.com", "icloud.com", "me.com", "yahoo.com",
    "proton.me", "protonmail.com", "azet.sk", "zoznam.sk", "post.sk", "centrum.sk", "gmx.com", "quick.cz",
    "o2active.cz",
]


def _nacti_servery_ze_souboru(koren: Path) -> tuple[list[str], frozenset[str], frozenset[str], list[str]]:
    cesta = koren / "postovni_servery.json"
    if not cesta.is_file():
        return list(_VYCHOZI_CZ), frozenset(), frozenset(), list(_VYCHOZI_CZ)
    data = json.loads(cesta.read_text(encoding="utf-8"))
    cz = [d.lower() for d in data.get("cz_poradi", [])]
    aktivni_poradi: list[str] = []
    videne: set[str] = set()
    for d in cz:
        if d not in videne:
            aktivni_poradi.append(d)
            videne.add(d)
    vsechny_aktivni: list[str] = list(aktivni_poradi)
    zrusene: set[str] = set()
    for p in data.get("poskytovatele", []):
        for d in p.get("domeny", []):
            dl = d.lower()
            if dl not in videne:
                vsechny_aktivni.append(dl)
                videne.add(dl)
        for d in p.get("zrusene", []):
            zrusene.add(d.lower())
    zrusene -= videne
    skutecne = frozenset(d for d in vsechny_aktivni if d not in set(cz))
    return cz, skutecne, frozenset(zrusene), vsechny_aktivni


DOMENY, SKUTECNE, ZRUSENE, VSECHNY_PORADI = _nacti_servery_ze_souboru(ZDE)
VSECHNY_ZNAME: frozenset[str] = frozenset(VSECHNY_PORADI)
_BEZ_TECEK: dict[str, str] = {}
for _d in VSECHNY_PORADI:
    _k = _d.replace(".", "")
    if _k not in _BEZ_TECEK:
        _BEZ_TECEK[_k] = _d


def _rozdel_domenu(domena: str) -> tuple[str, str]:
    """Rozdělí doménu na (název, koncovka) se zohledněním vícedílných koncovek jako co.uk nebo com.br."""
    for s in _VICEDILNE_TLD:
        if domena.endswith("." + s) and len(domena) > len(s) + 1:
            return domena[: -(len(s) + 1)], s
    nazev, _, koncovka = domena.rpartition(".")
    return nazev, koncovka


# Předpočítané páry (doména, název, koncovka) v pořadí priority (nejdřív ČR/SK, pak svět).
_KANDIDATI: list[tuple[str, str, str]] = [(d, *_rozdel_domenu(d)) for d in VSECHNY_PORADI]
_PRIORITNI_NOVE: frozenset[str] = frozenset(DOMENY) | frozenset({
    "yahoo.co.uk", "yahoo.de", "yahoo.fr", "yahoo.it", "yahoo.es", "yahoo.co.jp", "yahoo.ca", "yahoo.com.br",
    "hotmail.co.uk", "hotmail.fr", "hotmail.de", "hotmail.it", "hotmail.es", "hotmail.cz", "hotmail.sk",
    "outlook.de", "outlook.fr", "outlook.sk", "outlook.at", "outlook.it", "outlook.es",
    "live.co.uk", "live.nl", "live.fr", "live.de", "live.it", "live.ca",
    "googlemail.com", "ymail.com", "rocketmail.com", "mac.com",
    "gmx.net", "gmx.at", "gmx.ch", "freenet.de", "arcor.de", "posteo.de", "mailbox.org",
    "orange.fr", "wanadoo.fr", "free.fr", "sfr.fr", "laposte.net",
    "libero.it", "virgilio.it", "tiscali.it", "alice.it",
    "mail.ru", "yandex.ru", "yandex.com", "rambler.ru",
    "uol.com.br", "bol.com.br", "terra.com.br", "rediffmail.com",
    "naver.com", "daum.net", "hanmail.net", "kakao.com", "foxmail.com", "aliyun.com", "sina.com", "sohu.com",
    "comcast.net", "verizon.net", "sbcglobal.net", "bellsouth.net", "charter.net", "spectrum.net",
    "earthlink.net", "optonline.net", "frontier.com", "btinternet.com", "virginmedia.com", "talktalk.net",
    "interia.pl", "gazeta.pl", "bluewin.ch", "ziggo.nl", "kpnmail.nl", "telenet.be", "proximus.be",
    "freemail.hu", "citromail.hu", "tutanota.com", "fastmail.com", "startmail.com", "zohomail.com",
    "bigpond.com", "optusnet.com.au", "sympatico.ca", "rogers.com", "telia.com",
    "worldonline.cz", "spoluzaci.cz", "stonline.sk", "inmail.sk", "t-email.cz", "nextra.cz",
})


_SK_PREDNOST: tuple[str, ...] = (
    "gmail.com", "azet.sk", "zoznam.sk", "post.sk", "centrum.sk", "pobox.sk", "atlas.sk",
    "stonline.sk", "szm.sk", "inmail.sk", "outlook.com", "outlook.sk", "hotmail.com", "hotmail.sk",
    "icloud.com", "yahoo.com", "proton.me", "seznam.cz", "email.cz",
)


def naseptavac_domeny(zeme: str = "CZ") -> list[str]:
    """Seznam domén pro našeptávání při psaní, seřazený podle četnosti v ČR/SR a následně světových služeb."""
    if zeme.strip().upper() == "SK":
        pred = [d for d in _SK_PREDNOST if d in VSECHNY_ZNAME]
        pred_set = set(pred)
        return pred + [d for d in VSECHNY_PORADI if d not in pred_set]
    return list(VSECHNY_PORADI)


def _bez_diakritiky(text: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch))


def _na_ascii_domenu(domena: str) -> str | None:
    """Převede doménu (včetně IDN s háčky a čárkami) na ASCII tvar (punycode). Při neplatném tvaru vrátí None."""
    if not domena or len(domena) > 253 or domena.startswith(".") or domena.endswith(".") or ".." in domena:
        return None
    if domena.isascii():
        vysledek = domena.lower()
    else:
        try:
            vysledek = domena.encode("idna").decode("ascii").lower()
        except UnicodeError:
            return None
    if len(vysledek) > 253 or "." not in vysledek:
        return None
    stitky = vysledek.split(".")
    if any(not _STITEK_ASCII.fullmatch(s) for s in stitky[:-1]):
        return None
    if not _TLD_ASCII.fullmatch(stitky[-1]):
        return None
    return vysledek


def vzdalenost(a: str, b: str) -> int:
    """Damerau-Levenshtein (prohození sousedních písmen = 1 chyba, typické „gmial“)."""
    d = [[i] + [0] * len(b) for i in range(len(a) + 1)]
    d[0] = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] != b[j - 1]))
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[len(a)][len(b)]


def _je_prohozeni(a: str, b: str) -> bool:
    """True, když se dva stejně dlouhé řetězce liší přesně jedním prohozením sousedních znaků."""
    if len(a) != len(b) or a == b:
        return False
    rozdily = [i for i in range(len(a)) if a[i] != b[i]]
    return len(rozdily) == 2 and rozdily[1] == rozdily[0] + 1 and a[rozdily[0]] == b[rozdily[1]] and a[rozdily[1]] == b[rozdily[0]]


def _je_zdvojeni(delsi: str, kratsi: str) -> bool:
    """True, když delší řetězec vznikl z kratšího zdvojením jednoho znaku (např. emaill z email)."""
    if len(delsi) != len(kratsi) + 1:
        return False
    for i in range(len(delsi)):
        if (i > 0 and delsi[i] == delsi[i - 1]) or (i + 1 < len(delsi) and delsi[i] == delsi[i + 1]):
            if delsi[:i] + delsi[i + 1 :] == kratsi:
                return True
    return False


def navrh_domeny(domena: str) -> str | None:
    """Známá doména, když ta zadaná vypadá jako její překlep.

    Skutečné domény z postovni_servery.json se nikdy neopravují. České domény mají při shodě přednost.
    """
    if domena in VSECHNY_ZNAME or domena in ZRUSENE or "." not in domena:
        return None
    nazev, koncovka = _rozdel_domenu(domena)
    if not nazev or "." in nazev:
        return None  # subdomény firem a škol (např. fit.cvut.cz) se neopravují na cizí freemaily
    nej, nej_v = None, 99.0
    for d, d_nazev, d_koncovka in _KANDIDATI:
        if "." in d_nazev:
            continue
        jina_koncovka = koncovka != d_koncovka
        if jina_koncovka:
            podobna_tld = koncovka in PODOBNE_TLD.get(d_koncovka, ())
            znacka_jina = d in _ZNACKY_JINA_TLD and koncovka in _ZAMENITELNE_TLD
            if not podobna_tld and not znacka_jina:
                continue
        else:
            if d not in _PRIORITNI_NOVE:
                continue
        chyb = vzdalenost(nazev, d_nazev)
        if chyb == 0:
            smi = jina_koncovka
        elif chyb == 1:
            if jina_koncovka:
                # Překlep v názvu i jiná TLD dohromady povol jen u hlavních značek (gamil.cz -> gmail.com, seznma.com -> seznam.cz)
                smi = len(d_nazev) >= 5 and (d in _ZNACKY_JINA_TLD or koncovka in PODOBNE_TLD.get(d_koncovka, ()))
            elif len(d_nazev) >= 6:
                smi = True
            elif len(d_nazev) == 5:
                smi = d in _PRIORITNI_NOVE and (
                    d_nazev in ("gmail", "yahoo", "ymail", "naver", "kakao")
                    or _je_prohozeni(nazev, d_nazev)
                    or len(nazev) == len(d_nazev) - 1  # vynechané písmeno (emal.cz, voln.cz, atls.cz, quik.cz)
                    or _je_zdvojeni(nazev, d_nazev)  # zdvojené písmeno (emaill.cz, volnny.cz, atlass.cz), bez kolize s emaily.cz
                )
            elif len(d_nazev) == 4:
                smi = _je_prohozeni(nazev, d_nazev)  # azte.sk -> azet.sk, psot.cz -> post.cz, bez kolize s host.cz / mall.cz
            else:
                smi = False
        elif chyb == 2:
            # Dvě chyby jen u delších hlavních domén se stejnou koncovkou a stejným začátkem (seznamka.cz ani senat.cz nejsou překlep).
            stejny_zacatek = bool(nazev and d_nazev and (nazev[0] == d_nazev[0] or nazev[:2] == d_nazev[1::-1]))
            max_rozdil_delky = 0 if len(d_nazev) == 6 else 1
            smi = (
                not jina_koncovka
                and d in _PRIORITNI_NOVE
                and len(d_nazev) >= 6
                and abs(len(nazev) - len(d_nazev)) <= max_rozdil_delky
                and stejny_zacatek
            )
        else:
            smi = False
        v = chyb + 0.5 * jina_koncovka
        if smi and v < nej_v:
            nej, nej_v = d, v
    return nej


@lru_cache(maxsize=1)
def _tld() -> frozenset[str]:
    cesta = ZDE / "tld.txt"
    if not cesta.is_file():
        return frozenset()
    return frozenset(
        r.strip().lower()
        for r in cesta.read_text(encoding="utf-8").splitlines()
        if r.strip() and not r.startswith("#")
    )


@lru_cache(maxsize=1)
def _jednorazove() -> frozenset[str]:
    cesta = ZDE / "jednorazove.txt"
    if not cesta.is_file():
        return frozenset()
    return frozenset(cesta.read_text(encoding="utf-8").split())


def je_jednorazova(domena: str) -> bool:
    casti = domena.split(".")
    return any(".".join(casti[i:]) in _jednorazove() for i in range(len(casti) - 1))


def je_verejna_domena(domena: str) -> bool:
    """True jen pro platnou veřejnou doménu vhodnou k dotazu do DNS (ne localhost, .local, IP adresy, vnitřní názvy)."""
    d = domena.strip().rstrip(".").lower()
    if not d:
        return False
    # Odmítni IPv4 i IPv6 adresy (včetně hranatých závorek)
    bez_zavorek = d[1:-1] if d.startswith("[") and d.endswith("]") else d
    try:
        ipaddress.ip_address(bez_zavorek)
        return False
    except ValueError:
        pass
    ascii_d = _na_ascii_domenu(d)
    if not ascii_d:
        return False
    stitky = ascii_d.split(".")
    if stitky[-1] in _VNITRNI_TLD:
        return False
    if len(stitky) >= 2 and stitky[-2] == "home" and stitky[-1] == "arpa":
        return False
    tld_set = _tld()
    if tld_set and stitky[-1] not in tld_set:
        return False
    return True


class _DnsPamet:
    """Vlaknově bezpečná paměť pro DNS odpovědi s platností podle TTL (kladné nejvýš den, záporné krátce)."""

    MAX_POLOZEK = 8192
    MAX_KLADNE = 86400  # nejvýš 1 den
    MIN_KLADNE = 60
    MAX_ZAPORNE = 300  # nejvýš 5 minut
    VYCHOZI_ZAPORNE = 120
    CHYBA_TTL = 30

    def __init__(self) -> None:
        self._data: dict[tuple[str, str], tuple[str, float]] = {}
        self._zamek = threading.Lock()

    def ziskej(self, druh: str, domena: str) -> str | None:
        ted = time.monotonic()
        with self._zamek:
            zaznam = self._data.get((druh, domena))
            if zaznam is None:
                return None
            stav, vyprsi = zaznam
            if ted >= vyprsi:
                self._data.pop((druh, domena), None)
                return None
            return stav

    def uloz(self, druh: str, domena: str, stav: str, ttl: int | None) -> None:
        if stav in ("prijima", "existuje"):
            platnost = max(self.MIN_KLADNE, min(ttl if ttl is not None else 3600, self.MAX_KLADNE))
        elif stav in ("neexistuje", "bez_posty"):
            platnost = max(30, min(ttl if ttl is not None else self.VYCHOZI_ZAPORNE, self.MAX_ZAPORNE))
        else:
            platnost = self.CHYBA_TTL
        vyprsi = time.monotonic() + platnost
        with self._zamek:
            if len(self._data) >= self.MAX_POLOZEK:
                ted = time.monotonic()
                self._data = {k: v for k, v in self._data.items() if v[1] > ted}
                if len(self._data) >= self.MAX_POLOZEK:
                    # Vymaž nejstarší čtvrtinu podle expirace
                    k_smazani = sorted(self._data, key=lambda k: self._data[k][1])[: self.MAX_POLOZEK // 4]
                    for k in k_smazani:
                        self._data.pop(k, None)
            self._data[(druh, domena)] = (stav, vyprsi)

    def vymaz(self) -> None:
        with self._zamek:
            self._data.clear()


_DNS_PAMET = _DnsPamet()


def _ttl_z_odpovedi(odpoved) -> int | None:
    rrset = getattr(odpoved, "rrset", None)
    ttl = getattr(rrset, "ttl", None)
    return int(ttl) if isinstance(ttl, (int, float)) and ttl >= 0 else None


def _ttl_ze_soa(vyjimka) -> int | None:
    try:
        resp = vyjimka.response()
        if not resp:
            return None
        for rrset in getattr(resp, "authority", ()):
            if rrset.rdtype == dns.rdatatype.SOA:
                minimum = getattr(rrset[0], "minimum", rrset.ttl)
                return int(min(rrset.ttl, minimum))
    except Exception:  # noqa: BLE001
        return None
    return None


def _dns_over_mail(domena_ascii: str) -> tuple[str, int | None]:
    """Vrátí ('prijima' | 'bez_posty' | 'neexistuje' | 'neovereno', ttl)."""
    r = dns.resolver.Resolver()
    r.lifetime = 1.5
    r.timeout = 1.0
    try:
        ans = r.resolve(domena_ascii, "MX")
        ttl = _ttl_z_odpovedi(ans)
        if any(str(x.exchange) != "." for x in ans):  # „.“ = doména poštu odmítá (RFC 7505)
            return "prijima", ttl
        return "bez_posty", ttl
    except dns.resolver.NXDOMAIN as e:
        return "neexistuje", _ttl_ze_soa(e)
    except dns.resolver.NoAnswer as e:
        # Doména existuje (jinak by přišlo NXDOMAIN), jen nemá MX. Zkus A/AAAA podle RFC 5321.
        for typ in ("A", "AAAA"):
            try:
                ans = r.resolve(domena_ascii, typ)
                return "prijima", _ttl_z_odpovedi(ans)
            except dns.resolver.NoAnswer:
                continue
            except dns.resolver.NXDOMAIN as e2:
                return "neexistuje", _ttl_ze_soa(e2)
            except dns.exception.DNSException:
                return "neovereno", None
        return "bez_posty", _ttl_ze_soa(e)
    except (dns.exception.DNSException, UnicodeError):
        return "neovereno", None


def _dns_over_existenci(domena_ascii: str) -> tuple[str, int | None]:
    """Vrátí ('existuje' | 'neexistuje' | 'neovereno', ttl) pro kontrolu webové domény."""
    r = dns.resolver.Resolver()
    r.lifetime = 1.5
    r.timeout = 1.0
    no_answer = False
    for typ in ("A", "AAAA", "MX", "NS"):
        try:
            ans = r.resolve(domena_ascii, typ)
            return "existuje", _ttl_z_odpovedi(ans)
        except dns.resolver.NXDOMAIN as e:
            return "neexistuje", _ttl_ze_soa(e)
        except dns.resolver.NoAnswer:
            no_answer = True
            continue
        except (dns.exception.DNSException, UnicodeError):
            return "neovereno", None
    return ("existuje", None) if no_answer else ("neovereno", None)


def stav_domeny_mail(domena: str, povoleno_dns: Callable[[], bool] | None = None) -> str:
    """Zjistí stav domény pro příjem pošty: 'prijima', 'bez_posty', 'neexistuje' nebo 'neovereno'."""
    if not dns or not DNS_KONTROLA or not je_verejna_domena(domena):
        return "neovereno"
    ascii_d = _na_ascii_domenu(domena)
    if not ascii_d:
        return "neovereno"
    z_pameti = _DNS_PAMET.ziskej("mail", ascii_d)
    if z_pameti is not None:
        return z_pameti
    if povoleno_dns is not None and not povoleno_dns():
        return "neovereno"
    stav, ttl = _dns_over_mail(ascii_d)
    _DNS_PAMET.uloz("mail", ascii_d, stav, ttl)
    return stav


def stav_domeny_web(domena: str, povoleno_dns: Callable[[], bool] | None = None) -> str:
    """Zjistí existenci domény v DNS pro webovou adresu: 'existuje', 'neexistuje' nebo 'neovereno'."""
    if not dns or not DNS_KONTROLA or not je_verejna_domena(domena):
        return "neovereno"
    ascii_d = _na_ascii_domenu(domena)
    if not ascii_d:
        return "neovereno"
    z_pameti = _DNS_PAMET.ziskej("web", ascii_d)
    if z_pameti is not None:
        return z_pameti
    if povoleno_dns is not None and not povoleno_dns():
        return "neovereno"
    stav, ttl = _dns_over_existenci(ascii_d)
    _DNS_PAMET.uloz("web", ascii_d, stav, ttl)
    return stav


def _prijima_postu_vychozi(domena: str) -> bool | None:
    stav = stav_domeny_mail(domena)
    if stav == "prijima":
        return True
    if stav in ("neexistuje", "bez_posty"):
        return False
    return None


prijima_postu = _prijima_postu_vychozi


def _oprav_tld_v_domene(domena: str) -> tuple[str, str, str] | None:
    """Pokud má doména neexistující koncovku s jednoznačnou opravou, vrátí (nová_doména, z, na)."""
    if "." not in domena:
        return None
    zaklad, _, koncovka = domena.rpartition(".")
    nova = OPRAVY_TLD.get(koncovka)
    if not nova or not zaklad:
        return None
    nova_domena = f"{zaklad}.{nova}"
    if not _na_ascii_domenu(nova_domena):
        return None
    return nova_domena, f".{koncovka}", f".{nova}"


def _zkus_opravit_domenu_zapis(domena: str) -> str | None:
    """Opraví zjevně poškozený zápis domény pro účel návrhu (vrátí jen platnou doménu s existující TLD)."""
    d = domena.lower()
    opr = _oprav_tld_v_domene(d)
    if opr:
        d = opr[0]
    ascii_d = _na_ascii_domenu(d)
    if not ascii_d:
        return None
    tld_set = _tld()
    if tld_set and ascii_d.rsplit(".", 1)[1] not in tld_set:
        return None
    return navrh_domeny(d) or d


def oprava_koncovky(email: str) -> dict | None:
    """Vrátí jednoznačnou automatickou opravu (oprava, oprava_z, oprava_na) pro neexistující koncovku,
    tečku/čárku na konci nebo přilepené „mailto:“. Pro skutečné koncovky (včetně .co, .kz) vrátí None.
    """
    e = email.strip()
    if not e:
        return None
    if e.lower().startswith("mailto:"):
        cisty = e[7:].strip()
        if cisty:
            kontrola = kontrola_emailu(cisty, povoleno_dns=lambda: False)
            cil = kontrola.get("navrh") or (cisty if kontrola.get("ok") else None)
            if cil:
                return {"oprava": cil, "oprava_z": "mailto:", "oprava_na": ""}
        return None
    if e.count("@") != 1 or len(e) > 254 or re.search(r"\s", e):
        return None
    mistni, _, domena_puv = e.partition("@")
    domena = domena_puv.lower()
    if not _MISTNI.fullmatch(mistni):
        return None
    if domena.endswith((".", ",")) and len(domena.rstrip(".,")) >= 3:
        bez_konce = domena.rstrip(".,")
        konec = domena[len(bez_konce):]
        opr = _oprav_tld_v_domene(bez_konce)
        if opr:
            nova_d, z_tld, na_tld = opr
            return {"oprava": f"{mistni}@{nova_d}", "oprava_z": z_tld + konec, "oprava_na": na_tld}
        ascii_d = _na_ascii_domenu(bez_konce)
        tld_set = _tld()
        if ascii_d and (not tld_set or ascii_d.rsplit(".", 1)[1] in tld_set):
            koncovka = bez_konce.rsplit(".", 1)[1]
            return {"oprava": f"{mistni}@{bez_konce}", "oprava_z": f".{koncovka}{konec}", "oprava_na": f".{koncovka}"}
        return None
    if ".." in domena or "," in domena or "." not in domena:
        return None
    opr_tld = _oprav_tld_v_domene(domena)
    if opr_tld:
        nova_d, z_tld, na_tld = opr_tld
        return {"oprava": f"{mistni}@{nova_d}", "oprava_z": z_tld, "oprava_na": na_tld}
    return None


def kontrola_emailu(email: str, povoleno_dns: Callable[[], bool] | None = None, jazyk: str = "cs") -> dict:
    """Vrátí `ok` a podle situace `chyba`, `navrh`, `varovani` nebo `stav_domeny` (zpětně kompatibilní tvar)."""
    e = email.strip()
    if not e:
        return {"ok": True}

    # Přilepené „mailto:“ na začátku e-mailu
    if e.lower().startswith("mailto:"):
        cisty = e[7:].strip()
        if cisty:
            kontrola = kontrola_emailu(cisty, povoleno_dns=povoleno_dns, jazyk=jazyk)
            cil = kontrola.get("navrh") or (cisty if kontrola.get("ok") else None)
            if cil:
                return {"ok": True, "navrh": cil}

    # Dvojí nebo vícenásobný zavináč (jan@@seznam.cz)
    if "@@" in e:
        zjednoduseny = re.sub(r"@{2,}", "@", e)
        if zjednoduseny.count("@") == 1:
            m2, _, d2 = zjednoduseny.partition("@")
            d2_ok = _zkus_opravit_domenu_zapis(d2) if _MISTNI.fullmatch(m2) else None
            if d2_ok:
                return {"ok": False, "chyba": text_hlasky("email_dva_zavinace", jazyk), "navrh": f"{m2}@{d2_ok}"}
        return {"ok": False, "chyba": text_hlasky("email_dva_zavinace", jazyk)}

    # Mezery uvnitř e-mailu (u zavináče nebo tečky nabídneme opravu)
    if re.search(r"\s", e):
        bez_mezer = re.sub(r"\s*([@.])\s*", r"\1", e)
        if not re.search(r"\s", bez_mezer) and bez_mezer.count("@") == 1:
            m2, _, d2 = bez_mezer.partition("@")
            d2_ok = _zkus_opravit_domenu_zapis(d2) if _MISTNI.fullmatch(m2) else None
            if d2_ok:
                return {"ok": False, "chyba": text_hlasky("email_mezera", jazyk), "navrh": f"{m2}@{d2_ok}"}
        return {"ok": False, "chyba": text_hlasky("email_tvar", jazyk)}

    if e.count("@") != 1 or len(e) > 254:
        return {"ok": False, "chyba": text_hlasky("email_tvar", jazyk)}

    mistni, _, domena_puv = e.partition("@")
    domena = domena_puv.lower()

    if not _MISTNI.fullmatch(mistni):
        return {"ok": False, "chyba": text_hlasky("email_tvar", jazyk)}

    # Tečka nebo čárka navíc na konci domény (jan@firma.cz., jan@firma.cz,)
    if domena.endswith((".", ",")) and len(domena.rstrip(".,")) >= 3:
        bez_konce = domena.rstrip(".,")
        opr = _oprav_tld_v_domene(bez_konce)
        if opr:
            nova_d, _, _ = opr
            return {"ok": True, "navrh": f"{mistni}@{nova_d}"}
        ascii_d = _na_ascii_domenu(bez_konce)
        tld_set = _tld()
        if ascii_d and (not tld_set or ascii_d.rsplit(".", 1)[1] in tld_set):
            return {"ok": True, "navrh": f"{mistni}@{bez_konce}"}

    # Dvojitá tečka v doméně (jan@seznam..cz)
    if ".." in domena:
        bez_dvojtecek = re.sub(r"\.{2,}", ".", domena).strip(".")
        d2_ok = _zkus_opravit_domenu_zapis(bez_dvojtecek)
        if d2_ok:
            return {"ok": False, "chyba": text_hlasky("email_dve_tecky", jazyk), "navrh": f"{mistni}@{d2_ok}"}
        return {"ok": False, "chyba": text_hlasky("email_tvar", jazyk)}

    # Čárka místo tečky v doméně (jan@seznam,cz, jan@gmail,com)
    if "," in domena:
        s_teckou = domena.replace(",", ".")
        d2_ok = _zkus_opravit_domenu_zapis(s_teckou)
        if d2_ok:
            return {"ok": False, "chyba": text_hlasky("email_carka", jazyk), "navrh": f"{mistni}@{d2_ok}"}
        return {"ok": False, "chyba": text_hlasky("email_carka", jazyk)}

    # Chybějící tečka u známé schránky (jan@gmailcom, jan@seznamcz)
    if "." not in domena:
        znama = _BEZ_TECEK.get(domena)
        if znama:
            return {"ok": False, "chyba": text_hlasky("email_chybi_tecka", jazyk), "navrh": f"{mistni}@{znama}"}
        return {"ok": False, "chyba": text_hlasky("email_tvar", jazyk)}

    # Přilepené „www.“ před doménou (jan@www.seznam.cz)
    if domena.startswith("www.") and "." in domena[4:]:
        bez_www = domena[4:]
        d2_ok = _zkus_opravit_domenu_zapis(bez_www)
        if d2_ok:
            return {"ok": True, "navrh": f"{mistni}@{d2_ok}"}

    # Háčky a čárky v názvu známé ASCII schránky (volný.cz -> volny.cz, seznám.cz -> seznam.cz);
    # ostatní IDN domény (háčky.cz) se dál zpracují přes punycode a nesmí spadnout.
    if not domena.isascii():
        bez_diak = _bez_diakritiky(domena)
        if bez_diak != domena and bez_diak.isascii():
            if bez_diak in VSECHNY_ZNAME:
                return {"ok": True, "navrh": f"{mistni}@{bez_diak}"}
            navrh_diak = navrh_domeny(bez_diak)
            if navrh_diak:
                return {"ok": True, "navrh": f"{mistni}@{navrh_diak}"}

    # 3a) Neexistující koncovka s jednoznačnou opravou (.con -> .com, .c0m -> .com, .czz -> .cz, .ner -> .net, .rog -> .org...)
    opr_tld = _oprav_tld_v_domene(domena)
    if opr_tld:
        nova_d, _, _ = opr_tld
        return {"ok": True, "navrh": f"{mistni}@{nova_d}"}

    # Kontrola platného tvaru domény (včetně IDN přes punycode)
    domena_ascii = _na_ascii_domenu(domena)
    if not domena_ascii:
        return {"ok": False, "chyba": text_hlasky("email_tvar", jazyk)}

    # 3c) Neexistující koncovka podle IANA bez jednoznačné opravy
    tld_set = _tld()
    koncovka_orig = domena.rsplit(".", 1)[1]
    koncovka_ascii = domena_ascii.rsplit(".", 1)[1]
    if tld_set and koncovka_ascii not in tld_set:
        return {"ok": False, "chyba": text_hlasky("email_koncovka", jazyk, koncovka=koncovka_orig)}

    # Skutečné aktivní domény známých poskytovatelů se nikdy neopravují a nechodí do DNS
    if domena in VSECHNY_ZNAME:
        return {"ok": True}

    # Zrušené poštovní služby (ověřené přes DNS) dostanou varování
    if domena in ZRUSENE:
        return {
            "ok": True, "zrusena": True,
            "varovani": text_hlasky("email_zrusena", jazyk, domena=domena),
        }

    # 2 & 3b) Překlep v doméně nebo existující podobná TLD u známé schránky (gmail.co, seznam.cx, post.cy)
    navrh = navrh_domeny(domena)
    if navrh:
        return {"ok": True, "navrh": f"{mistni}@{navrh}"}

    # Jednorázová schránka
    if je_jednorazova(domena_ascii):
        return {"ok": True, "jednorazovy": True, "varovani": text_hlasky("email_jednorazovy", jazyk)}

    # 4) Ověření existence a příjmu pošty v DNS (respektuje i případný mock prijima_postu v existujících testech)
    if prijima_postu is not _prijima_postu_vychozi:
        if prijima_postu(domena) is False:
            return {"ok": False, "chyba": text_hlasky("email_neprijima", jazyk, domena=domena)}
        return {"ok": True}

    stav = stav_domeny_mail(domena, povoleno_dns=povoleno_dns)
    if stav == "neexistuje":
        return {
            "ok": False, "stav_domeny": "neexistuje",
            "chyba": text_hlasky("email_neexistuje", jazyk, domena=domena),
        }
    if stav == "bez_posty":
        return {
            "ok": False, "stav_domeny": "bez_posty",
            "chyba": text_hlasky("email_bez_posty", jazyk, domena=domena),
        }
    return {"ok": True}


def kontrola_emailu_api(email: str, povoleno_dns: Callable[[], bool] | None = None, jazyk: str = "cs") -> dict:
    """Kontrola e-mailu pro vrstvu API: přidá pole `oprava`, `oprava_z`, `oprava_na` u jednoznačných oprav koncovky."""
    vysledek = kontrola_emailu(email, povoleno_dns=povoleno_dns, jazyk=jazyk)
    if vysledek.get("ok"):
        opr = oprava_koncovky(email)
        if opr:
            return {**vysledek, **opr}
    return vysledek


def kontrola_domeny(hodnota: str, povoleno_dns: Callable[[], bool] | None = None, jazyk: str = "cs") -> dict:
    """Kontrola webové adresy nebo samotné domény (/api/kontrola?domena=).

    Přijme např. „firma.cz“, „www.firma.cz“ i „https://www.firma.cz/stranka“.
    NXDOMAIN znamená, že doména není v provozu (nemá aktivní zónu v DNS), ne nutně, že není registrovaná.
    """
    t = hodnota.strip()
    if not t:
        return {"ok": True}

    # Vytáhni název hostitele z URL nebo prosté domény (cesta a dotaz ven do DNS nejdou)
    pro_rozbor = t if "://" in t else f"http://{t}"
    try:
        casti = urlsplit(pro_rozbor)
        host = (casti.hostname or "").strip().lower()
    except ValueError:
        return {"ok": False, "chyba": text_hlasky("domena_tvar", jazyk)}

    if not host:
        return {"ok": False, "chyba": text_hlasky("domena_tvar", jazyk)}

    # IP adresa nebo vnitřní název se do DNS nikdy neposílá
    bez_zavorek = host[1:-1] if host.startswith("[") and host.endswith("]") else host
    try:
        ipaddress.ip_address(bez_zavorek)
        return {"ok": False, "domena": host, "chyba": text_hlasky("domena_verejna", jazyk)}
    except ValueError:
        pass

    host_bez_tecky = host.rstrip(".")
    if "." not in host_bez_tecky:
        return {"ok": False, "domena": host_bez_tecky, "chyba": text_hlasky("domena_verejna", jazyk)}

    koncovka_raw = host_bez_tecky.rsplit(".", 1)[1]
    if koncovka_raw in _VNITRNI_TLD or host_bez_tecky.endswith(".home.arpa"):
        return {"ok": False, "domena": host_bez_tecky, "chyba": text_hlasky("domena_verejna", jazyk)}

    opr_tld = _oprav_tld_v_domene(host_bez_tecky)
    if opr_tld:
        nova_d, z_tld, na_tld = opr_tld
        return {
            "ok": True, "domena": host_bez_tecky,
            "oprava": nova_d, "oprava_z": z_tld, "oprava_na": na_tld, "navrh": nova_d,
        }

    ascii_d = _na_ascii_domenu(host_bez_tecky)
    if not ascii_d:
        return {"ok": False, "domena": host_bez_tecky, "chyba": text_hlasky("domena_neplatna", jazyk)}

    tld_set = _tld()
    koncovka_ascii = ascii_d.rsplit(".", 1)[1]
    if tld_set and koncovka_ascii not in tld_set:
        return {"ok": False, "domena": host_bez_tecky, "chyba": text_hlasky("email_koncovka", jazyk, koncovka=koncovka_raw)}

    stav = stav_domeny_web(host_bez_tecky, povoleno_dns=povoleno_dns)
    if stav == "neexistuje":
        return {
            "ok": False, "domena": host_bez_tecky, "existuje": False, "stav_domeny": "neexistuje",
            "chyba": text_hlasky("domena_neexistuje", jazyk, domena=host_bez_tecky),
        }
    if stav == "existuje":
        return {"ok": True, "domena": host_bez_tecky, "existuje": True, "stav_domeny": "existuje"}
    return {"ok": True, "domena": host_bez_tecky, "existuje": None, "stav_domeny": "neovereno"}
