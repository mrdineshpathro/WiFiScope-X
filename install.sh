#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
DATA_HOME="${XDG_DATA_HOME:-${HOME}/.local/share}"
BIN_HOME="${HOME}/.local/bin"
APP_HOME="${DATA_HOME}/wifiscope-x"
VENV="${APP_HOME}/venv"

if [[ "${EUID}" -eq 0 ]]; then
  echo "Run install.sh as your regular administrator account, not with sudo. It will request sudo only if apt packages are missing." >&2
  exit 1
fi

confirm() {
  local prompt="$1" answer
  [[ -t 0 ]] || { echo "Cannot request approval without an interactive terminal." >&2; return 1; }
  read -r -p "$prompt [y/N] " answer
  [[ "$answer" == "y" || "$answer" == "Y" || "$answer" == "yes" || "$answer" == "YES" ]]
}

if [[ -r /etc/os-release ]]; then
  # shellcheck disable=SC1091
  . /etc/os-release
else
  ID="unknown"
  PRETTY_NAME="unknown Linux"
fi
if [[ "${ID:-}" != "kali" ]]; then
  echo "Notice: this installer targets Kali Linux; detected ${PRETTY_NAME:-unknown OS}."
fi

missing=()
command -v python3 >/dev/null 2>&1 || missing+=("python3")
if command -v python3 >/dev/null 2>&1 && ! python3 -c 'import venv' >/dev/null 2>&1; then
  missing+=("python3-venv")
fi
if ((${#missing[@]})); then
  packages=(python3 python3-venv python3-pip)
  command -v ip >/dev/null 2>&1 || packages+=(iproute2)
  if command -v apt-get >/dev/null 2>&1; then
    echo "Missing runtime dependencies: ${missing[*]}"
    if confirm "Install ${packages[*]} using apt (administrator approval required)?"; then
      if [[ "${EUID}" -eq 0 ]]; then
        apt-get update
        apt-get install -y --no-install-recommends "${packages[@]}"
      else
        sudo apt-get update
        sudo apt-get install -y --no-install-recommends "${packages[@]}"
      fi
    else
      echo "Install cancelled. No system packages were changed." >&2
      exit 1
    fi
  else
    echo "Required commands are missing (${missing[*]}) and apt-get is unavailable." >&2
    exit 1
  fi
fi
if ! command -v ip >/dev/null 2>&1; then
  echo "Notice: iproute2 is not installed; WiFiScope will use its passive sysfs fallback and route details may be limited."
fi

mkdir -p "$APP_HOME" "$BIN_HOME"
chmod 700 "$APP_HOME"
python3 -m venv "$VENV"
"$VENV/bin/python" -m pip install --upgrade pip setuptools
"$VENV/bin/python" -m pip install --editable "$ROOT"
cat > "$BIN_HOME/wifiscope" <<EOF
#!/usr/bin/env bash
exec "$VENV/bin/wifiscope" "\$@"
EOF
chmod 700 "$BIN_HOME/wifiscope"
"$BIN_HOME/wifiscope" doctor

for script in start.sh stop.sh restart.sh status.sh logs.sh backup.sh restore.sh doctor.sh update.sh uninstall.sh; do
  chmod 700 "$ROOT/$script"
done

echo
echo "WiFiScope X 2.0.0 installed. Ensure $BIN_HOME is on PATH."
echo "Browser UI: http://127.0.0.1:8080"
echo "Start the backend with ./start.sh; terminal use is limited to lifecycle, status, diagnostics, backup/restore and logs."
