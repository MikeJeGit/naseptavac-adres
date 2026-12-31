#!/bin/sh
# Připraví prostředí, při prvním spuštění stáhne adresy z ČÚZK (asi 63 MB) a spustí službu.
set -e
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/python -m pip install -q --disable-pip-version-check -r requirements.txt
exec .venv/bin/python server.py --stahni "$@"
