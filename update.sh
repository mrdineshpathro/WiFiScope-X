#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
if [[ "${EUID}" -eq 0 ]]; then
  echo "Run update.sh as the regular account that owns the WiFiScope X virtual environment, not with sudo." >&2
  exit 1
fi
DATA_HOME="${XDG_DATA_HOME:-${HOME}/.local/share}"
VENV="${DATA_HOME}/wifiscope-x/venv"
if [[ ! -x "$VENV/bin/python" ]]; then
  echo "WiFiScope X virtual environment not found at $VENV; run install.sh first." >&2
  exit 1
fi
"$VENV/bin/python" -m pip install --upgrade --editable "$ROOT"
"$VENV/bin/wifiscope" db init
"$VENV/bin/wifiscope" doctor
