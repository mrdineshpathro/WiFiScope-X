#!/usr/bin/env bash
set -euo pipefail
DATA_HOME="${XDG_DATA_HOME:-${HOME}/.local/share}"
APP_HOME="${DATA_HOME}/wifiscope-x"
BIN_HOME="${HOME}/.local/bin"
if [[ "${EUID}" -eq 0 ]]; then
  echo "Run uninstall.sh as the regular account that owns WiFiScope X, not with sudo." >&2
  exit 1
fi
PURGE=0
if [[ "${1:-}" == "--purge" ]]; then PURGE=1; fi

if [[ -e "$APP_HOME/venv" ]]; then rm -rf -- "$APP_HOME/venv"; fi
if [[ -e "$BIN_HOME/wifiscope" ]]; then rm -f -- "$BIN_HOME/wifiscope"; fi
if ((PURGE)); then
  if [[ -t 0 ]]; then
    read -r -p "Permanently remove WiFiScope X database and saved state? [y/N] " answer
    if [[ "$answer" == "y" || "$answer" == "Y" || "$answer" == "yes" ]]; then rm -rf -- "$APP_HOME"; else echo "Saved state retained at $APP_HOME"; fi
  else
    echo "Refusing non-interactive purge; rerun with a terminal to approve database deletion." >&2
    exit 2
  fi
else
  echo "Database and saved state retained at $APP_HOME. Use --purge interactively to remove them."
fi
echo "WiFiScope X application files removed."
