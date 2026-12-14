#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
if [[ "${EUID}" -eq 0 ]]; then
  echo "Run update.sh as the regular account that owns WiFiScope X, not with sudo." >&2
  exit 1
fi
DATA_HOME="${XDG_DATA_HOME:-${HOME}/.local/share}"
VENV="${DATA_HOME}/wifiscope-x/venv"
if [[ ! -x "$VENV/bin/python" ]]; then
  echo "WiFiScope X virtual environment not found at $VENV; run install.sh first." >&2
  exit 1
fi

was_running=0
restart_needed=0
if "$ROOT/scripts/control.sh" status >/dev/null 2>&1; then was_running=1; fi
if ((was_running)); then
  "$ROOT/scripts/control.sh" stop
  restart_needed=1
fi

restart_on_failure() {
  local status=$?
  if ((restart_needed)); then
    restart_needed=0
    if ! "$ROOT/scripts/control.sh" start; then
      echo "Update failed and the previous service could not be restarted; inspect its log before retrying." >&2
    fi
  fi
  exit "$status"
}
trap restart_on_failure EXIT

if git -C "$ROOT" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  upstream="$(git -C "$ROOT" rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null || true)"
  if [[ -n "$upstream" ]]; then
    echo "Updating the current branch from its configured upstream ($upstream)."
    git -C "$ROOT" pull --ff-only
  else
    echo "No Git upstream is configured; installing the current local checkout."
  fi
fi

"$VENV/bin/python" -m pip install --upgrade --editable "$ROOT"
"$VENV/bin/wifiscope" doctor
if ((restart_needed)); then
  restart_needed=0
  "$ROOT/scripts/control.sh" start
fi
trap - EXIT
