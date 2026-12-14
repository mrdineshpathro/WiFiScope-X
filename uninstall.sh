#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
DATA_HOME="${XDG_DATA_HOME:-${HOME}/.local/share}"
STATE_HOME="${XDG_STATE_HOME:-${HOME}/.local/state}"
APP_HOME="${DATA_HOME}/wifiscope-x"
STATE_DIR="${STATE_HOME}/wifiscope-x"
BIN_HOME="${HOME}/.local/bin"
if [[ "${EUID}" -eq 0 ]]; then
  echo "Run uninstall.sh as the regular account that owns WiFiScope X, not with sudo." >&2
  exit 1
fi

PURGE=0
if [[ "${1:-}" == "--purge" ]]; then PURGE=1; elif (($# > 0)); then echo "Usage: uninstall.sh [--purge]" >&2; exit 2; fi
if [[ -x "$ROOT/scripts/control.sh" ]]; then "$ROOT/scripts/control.sh" stop || true; fi
rm -rf -- "$APP_HOME/venv"
rm -f -- "$BIN_HOME/wifiscope"

if ((PURGE)); then
  if [[ -t 0 ]]; then
    read -r -p "Permanently remove WiFiScope X database, backups and logs from $STATE_DIR? [y/N] " answer
    if [[ "$answer" == "y" || "$answer" == "Y" || "$answer" == "yes" || "$answer" == "YES" ]]; then
      rm -rf -- "$STATE_DIR"
      rm -rf -- "$APP_HOME"
    else
      echo "Saved state retained at $STATE_DIR"
    fi
  else
    echo "Refusing non-interactive data purge; rerun with a terminal to approve database deletion." >&2
    exit 2
  fi
else
  echo "Database, backups and logs retained at $STATE_DIR. Use --purge interactively to remove saved state."
fi
echo "WiFiScope X application files removed."
