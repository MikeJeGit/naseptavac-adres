#!/usr/bin/env python3
"""Ověří přes DNS (MX záznamy), zda aktivní domény v postovni_servery.json přijímají poštu a zrušené skutečně nemají MX.

Spuštění:
    python3 postovni_servery_overeni.py               # jen kontrola a výpis
    python3 postovni_servery_overeni.py --aktualizuj  # zapíše datum ověření do postovni_servery.json
"""
from __future__ import annotations

import concurrent.futures
import datetime
import json
import sys
from pathlib import Path

ZDE = Path(__file__).resolve().parent
sys.path.insert(0, str(ZDE / "vendor"))
import dns.exception  # noqa: E402
import dns.resolver  # noqa: E402


def zkontroluj_mx(domena: str) -> tuple[str, str]:
    """Vrátí (stav, detail): 'ok' (platný MX), 'bez_mx' (null MX nebo bez MX), 'neexistuje', 'chyba'."""
    r = dns.resolver.Resolver()
    r.lifetime = 3.0
    r.timeout = 2.0
    try:
        ans = r.resolve(domena, "MX")
        exchanges = [str(x.exchange).rstrip(".") for x in ans]
        if any(exchanges):
            return ("ok", exchanges[0])
        return ("bez_mx", "null MX (RFC 7505)")
    except dns.resolver.NXDOMAIN:
        return ("neexistuje", "NXDOMAIN")
    except dns.resolver.NoAnswer:
        return ("bez_mx", "bez MX")
    except dns.exception.DNSException as e:
        return ("chyba", type(e).__name__)


def main() -> None:
    cesta = ZDE / "postovni_servery.json"
    data = json.loads(cesta.read_text(encoding="utf-8"))
    aktivni = sorted({d for p in data["poskytovatele"] for d in p.get("domeny", [])})
    zrusene = sorted({d for p in data["poskytovatele"] for d in p.get("zrusene", [])})
    vsechny = sorted(set(aktivni) | set(zrusene))

    vysledky: dict[str, tuple[str, str]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=24) as pool:
        for d, res in zip(vsechny, pool.map(zkontroluj_mx, vsechny)):
            vysledky[d] = res

    aktivni_ok = [d for d in aktivni if vysledky[d][0] == "ok"]
    aktivni_mrtve = [(d, *vysledky[d]) for d in aktivni if vysledky[d][0] in ("bez_mx", "neexistuje")]
    aktivni_chyby = [(d, *vysledky[d]) for d in aktivni if vysledky[d][0] == "chyba"]
    zrusene_ozily = [(d, *vysledky[d]) for d in zrusene if vysledky[d][0] == "ok"]

    print(
        f"Poskytovatelé: {len(data['poskytovatele'])} | Aktivní: {len(aktivni_ok)}/{len(aktivni)} MX OK | "
        f"Mrtvé v aktivních: {len(aktivni_mrtve)} | Chyby: {len(aktivni_chyby)} | "
        f"Zrušené: {len(zrusene)} (oživlé: {len(zrusene_ozily)})"
    )
    for d, s, det in aktivni_mrtve:
        print(f"  MRTVÁ AKTIVNÍ {d}: {s} ({det})")
    for d, s, det in aktivni_chyby:
        print(f"  CHYBA {d}: {s} ({det})")
    for d, s, det in zrusene_ozily:
        print(f"  OŽIVLÁ ZRUŠENÁ {d}: {s} ({det})")

    if "--aktualizuj" in sys.argv[1:] and not aktivni_mrtve:
        data["overeno_dns"] = datetime.date.today().isoformat()
        cesta.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Aktualizováno overeno_dns: {data['overeno_dns']}")


if __name__ == "__main__":
    main()
