"""Kontrola nové verze na veřejném GitHub API (jen upozorní, nic nestahuje)."""

from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

REPO = "naseptavac-adres"
API_URL = f"https://api.github.com/repos/MikeJeGit/{REPO}/releases/latest"
ENV_NAZEV = "KONTROLA_VERZE"
INTERVAL_SEKUND = 86400
TIMEOUT_SEKUND = 3.0
MAX_BAJTU = 65536
VYCHOZI_VERZE = "0.1.0"

_VERZE_RE = re.compile(r"^v?(\d{1,5})\.(\d{1,5})\.(\d{1,5})$")
_ODKAZ_RE = re.compile(r"^https://github\.com/MikeJeGit/" + re.escape(REPO) + r"/releases/[A-Za-z0-9._~/%+-]+$")
_ZDE = Path(__file__).resolve().parent


@dataclass(frozen=True)
class NovaVerze:
    aktualni: str
    nova: str
    odkaz: str
    aktualizace: str

    def zprava(self) -> str:
        return (
            f"Vyšla nová verze {self.nova} (máte {self.aktualni}). "
            f"Vydání: {self.odkaz} | Jak aktualizovat: {self.aktualizace}"
        )


def aktualni_verze(cesta: Path | None = None) -> str:
    soubor = cesta or (_ZDE / "VERSION")
    try:
        text = soubor.read_text(encoding="utf-8").strip()
        if rozparsuj_verzi(text) is not None:
            return text.lstrip("v")
    except OSError:
        pass
    return VYCHOZI_VERZE


def rozparsuj_verzi(text: object) -> tuple[int, int, int] | None:
    if not isinstance(text, str):
        return None
    m = _VERZE_RE.fullmatch(text.strip())
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def formatuj_verzi(verze: tuple[int, int, int]) -> str:
    return f"{verze[0]}.{verze[1]}.{verze[2]}"


def je_novejsi(kandidat: str, aktualni: str) -> bool:
    k = rozparsuj_verzi(kandidat)
    a = rozparsuj_verzi(aktualni)
    if k is None or a is None:
        return False
    return k > a


def over_odkaz(url: object) -> str | None:
    if not isinstance(url, str):
        return None
    cisty = url.strip()
    if not _ODKAZ_RE.fullmatch(cisty):
        return None
    parsed = urllib.parse.urlsplit(cisty)
    if parsed.scheme != "https" or parsed.netloc != "github.com":
        return None
    if parsed.username is not None or parsed.password is not None:
        return None
    if not parsed.path.startswith(f"/MikeJeGit/{REPO}/releases/"):
        return None
    if ".." in parsed.path.split("/"):
        return None
    return cisty


def je_povolena(povoleno: bool | None = None, env: dict[str, str] | None = None) -> bool:
    zdroj = os.environ if env is None else env
    raw = zdroj.get(ENV_NAZEV)
    if raw is not None and raw.strip() != "":
        hodnota = raw.strip().lower()
        if hodnota in ("0", "false", "ne", "off", "no"):
            return False
        if hodnota in ("1", "true", "ano", "on", "yes"):
            return True
    if povoleno is not None:
        return bool(povoleno)
    return True


def _bezpecny_etag(raw: object) -> str | None:
    if not isinstance(raw, str):
        return None
    cisty = raw.strip()
    if not cisty or len(cisty) > 200 or "\r" in cisty or "\n" in cisty:
        return None
    return cisty


class _BezPresmerovani(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _opener_pro(url: str) -> urllib.request.OpenerDirector:
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    handlers: list[urllib.request.BaseHandler] = [_BezPresmerovani()]
    if host in ("127.0.0.1", "localhost", "::1"):
        handlers.append(urllib.request.ProxyHandler({}))
    return urllib.request.build_opener(*handlers)


def _zpracuj_vydani(data: object) -> tuple[str, str] | None:
    if not isinstance(data, dict):
        return None
    if data.get("draft") or data.get("prerelease"):
        return None
    verze_tuple = rozparsuj_verzi(data.get("tag_name"))
    if verze_tuple is None:
        return None
    odkaz = over_odkaz(data.get("html_url"))
    if odkaz is None:
        return None
    return (formatuj_verzi(verze_tuple), odkaz)


class KontrolaVerze:
    """Kontrola posledního vydání na GitHubu s mezipamětí 24 h a ETag."""

    def __init__(
        self,
        *,
        verze: str | None = None,
        api_url: str = API_URL,
        timeout: float = TIMEOUT_SEKUND,
        interval: float = INTERVAL_SEKUND,
        povoleno: bool | None = None,
        cache_cesta: Path | str | None = None,
        casovac: Callable[[], float] | None = None,
    ) -> None:
        self.verze = verze or aktualni_verze()
        self.api_url = api_url
        self.timeout = timeout
        self.interval = interval
        self.povoleno = povoleno
        self.cache_cesta = Path(cache_cesta) if cache_cesta else None
        self._cas = casovac or time.time
        self._zamek = threading.Lock()
        self._stav: dict[str, object] = {}
        self._vysledek: NovaVerze | None = None
        self._stop = threading.Event()
        self._vlakno: threading.Thread | None = None

    def _nacti_cache(self) -> dict[str, object]:
        if self._stav:
            return dict(self._stav)
        if self.cache_cesta is None:
            return {}
        try:
            raw = json.loads(self.cache_cesta.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self._stav = raw
                return dict(raw)
        except (OSError, json.JSONDecodeError, ValueError):
            pass
        return {}

    def _uloz_cache(self, stav: dict[str, object]) -> None:
        self._stav = dict(stav)
        if self.cache_cesta is None:
            return
        try:
            self.cache_cesta.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self.cache_cesta.parent, prefix=self.cache_cesta.name, suffix=".tmp")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    json.dump(stav, f, ensure_ascii=False)
                os.replace(tmp, self.cache_cesta)
            except BaseException:
                os.unlink(tmp)
                raise
        except OSError:
            pass

    def _vyhodnot_stav(self, stav: dict[str, object]) -> NovaVerze | None:
        nova = stav.get("latest_version")
        odkaz = over_odkaz(stav.get("url"))
        if isinstance(nova, str) and odkaz and je_novejsi(nova, self.verze):
            return NovaVerze(
                aktualni=self.verze,
                nova=nova,
                odkaz=odkaz,
                aktualizace="stáhněte novou verzi (git pull nebo nový obraz) a restartujte službu",
            )
        return None

    def je_nova_verze(self) -> bool:
        with self._zamek:
            return self._vysledek is not None

    def posledni_vysledek(self) -> NovaVerze | None:
        with self._zamek:
            return self._vysledek

    def zkontroluj(self, *, vynutit: bool = False) -> NovaVerze | None:
        if not je_povolena(self.povoleno):
            with self._zamek:
                self._vysledek = None
            return None

        ted = self._cas()
        with self._zamek:
            stav = self._nacti_cache()
            posledni_cas = stav.get("checked_at")
            if (
                not vynutit
                and isinstance(posledni_cas, (int, float))
                and 0 <= ted - float(posledni_cas) < self.interval
            ):
                vysledek = self._vyhodnot_stav(stav)
                self._vysledek = vysledek
                return vysledek
            etag = _bezpecny_etag(stav.get("etag"))

        hlavicky = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": f"{REPO}/{self.verze}",
        }
        if etag:
            hlavicky["If-None-Match"] = etag

        # Dokud nepřijde nová odpověď, platí poslední známé vydání (výpadek sítě ani 304 ho nesmí smazat).
        novy_stav: dict[str, object] = {k: stav[k] for k in ("latest_version", "url") if k in stav}
        novy_stav["checked_at"] = ted
        if etag:
            novy_stav["etag"] = etag

        req = urllib.request.Request(self.api_url, headers=hlavicky, method="GET")
        opener = _opener_pro(self.api_url)
        try:
            with opener.open(req, timeout=self.timeout) as resp:
                telo = resp.read(MAX_BAJTU + 1)
                if len(telo) <= MAX_BAJTU:
                    data = json.loads(telo.decode("utf-8"))
                    novy_etag = _bezpecny_etag(resp.headers.get("ETag"))
                    novy_stav = {"checked_at": ted, **({"etag": novy_etag} if novy_etag else {})}
                    vydani = _zpracuj_vydani(data)
                    if vydani is not None:
                        novy_stav["latest_version"], novy_stav["url"] = vydani
        except urllib.error.HTTPError as e:
            try:
                if e.code == 304:
                    novy_etag = _bezpecny_etag(e.headers.get("ETag")) if e.headers else None
                    if novy_etag:
                        novy_stav["etag"] = novy_etag
            finally:
                e.close()
        except Exception:
            pass

        with self._zamek:
            self._uloz_cache(novy_stav)
            vysledek = self._vyhodnot_stav(novy_stav)
            self._vysledek = vysledek
            return vysledek

    def spust_na_pozadi(
        self,
        *,
        cache_cesta: Path | str | None = None,
        oznam: Callable[[str], None] | None = None,
    ) -> None:
        if cache_cesta is not None:
            self.cache_cesta = Path(cache_cesta)
        if not je_povolena(self.povoleno):
            return
        if self._vlakno is not None and self._vlakno.is_alive():
            return
        vypis = oznam or (lambda msg: print(msg, flush=True))

        def _smycka() -> None:
            while not self._stop.is_set():
                vysledek = self.zkontroluj()
                if vysledek is not None:
                    vypis(vysledek.zprava())
                if self._stop.wait(self.interval):
                    break

        self._stop.clear()
        self._vlakno = threading.Thread(target=_smycka, name="naseptavac-kontrola-verze", daemon=True)
        self._vlakno.start()

    def zastav(self) -> None:
        self._stop.set()
        if self._vlakno is not None and self._vlakno.is_alive():
            self._vlakno.join(timeout=1.0)
