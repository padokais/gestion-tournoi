#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"
PYTHON_BIN="${PYTHON_BIN:-python3}"
if [[ -x .venv/bin/python && -z "${PYTHON_BIN_EXPLICIT:-}" ]]; then
    PYTHON_BIN=.venv/bin/python
fi
"$PYTHON_BIN" -m PyInstaller --noconfirm --clean tournoi.spec

echo "Bundle créé : dist/TournoiJeuxInsolites/TournoiJeuxInsolites"
