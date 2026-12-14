#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
DATA_HOME="${XDG_DATA_HOME:-${HOME}/.local/share}"
STATE_HOME="${XDG_STATE_HOME:-${HOME}/.local/state}"
APP_HOME="${DATA_HOME}/wifiscope-x"
STATE_DIR="${STATE_HOME}/wifiscope-x"
VENV="${APP_HOME}/venv"
BIN="${VENV}/bin/wifiscope"
PIDFILE="${STATE_DIR}/wifiscope-v2.pid"
LOGFILE="${STATE_DIR}/wifiscope-v2.log"
HOST="${WIFISCOPE_BIND_HOST:-127.0.0.1}"
PORT="${WIFISCOPE_PORT:-8080}"

if [[ "${EUID}" -eq 0 ]]; then
  echo "Run WiFiScope X lifecycle scripts as the regular account that owns the installation, not with sudo." >&2
  exit 1
fi

usage() {
  echo "Usage: $0 {start|stop|restart|status|logs|backup|restore|doctor} [arguments]" >&2
}

health_url() {
  local host="$HOST"
  if [[ "$host" == "0.0.0.0" || "$host" == "::" || "$host" == "*" ]]; then host="127.0.0.1"; fi
  if [[ "$host" == *:* && "$host" != \[*\] ]]; then host="[$host]"; fi
  printf 'http://%s:%s/api/health' "$host" "$PORT"
}

browser_url() {
  local host="$HOST"
  if [[ "$host" == "0.0.0.0" || "$host" == "::" || "$host" == "*" ]]; then host="127.0.0.1"; fi
  if [[ "$host" == *:* && "$host" != \[*\] ]]; then host="[$host]"; fi
  printf 'http://%s:%s' "$host" "$PORT"
}

is_managed_pid() {
  local pid="$1" cmdline
  [[ "$pid" =~ ^[0-9]+$ && -r "/proc/${pid}/cmdline" ]] || return 1
  cmdline="$(tr '\0' ' ' < "/proc/${pid}/cmdline" 2>/dev/null || true)"
  [[ "$cmdline" == *"${BIN}"* && "$cmdline" == *"serve"* ]]
}

managed_pid() {
  [[ -r "$PIDFILE" ]] || return 1
  local pid
  read -r pid < "$PIDFILE" || return 1
  is_managed_pid "$pid" || return 1
  printf '%s' "$pid"
}

check_health() {
  [[ -x "$VENV/bin/python" ]] || return 1
  "$VENV/bin/python" - "$({ health_url; })" <<'PY' >/dev/null 2>&1
import sys
from urllib.request import urlopen
try:
    with urlopen(sys.argv[1], timeout=1) as response:
        raise SystemExit(0 if response.status == 200 else 1)
except Exception:
    raise SystemExit(1)
PY
}

start_service() {
  local allow_remote=0 arg
  local extra=()
  for arg in "$@"; do
    case "$arg" in
      --allow-remote) allow_remote=1; extra+=("--allow-remote") ;;
      *) echo "Unknown start option: $arg" >&2; usage; exit 2 ;;
    esac
  done
  if [[ ! -x "$BIN" ]]; then
    echo "WiFiScope X V2 is not installed at $VENV. Run ./install.sh first." >&2
    exit 1
  fi
  if managed_pid >/dev/null; then
    if check_health; then echo "WiFiScope X is already running at $(browser_url)"; return 0; fi
    echo "A managed process exists but is not healthy; inspect $LOGFILE before restarting." >&2
    exit 1
  fi
  if [[ -r "$PIDFILE" ]]; then rm -f -- "$PIDFILE"; fi
  mkdir -p "$STATE_DIR"
  chmod 700 "$STATE_DIR"
  touch "$LOGFILE"
  chmod 600 "$LOGFILE"
  umask 077
  WIFISCOPE_BIND_HOST="$HOST" WIFISCOPE_PORT="$PORT" \
    nohup "$BIN" serve --host "$HOST" --port "$PORT" "${extra[@]}" \
    >>"$LOGFILE" 2>&1 </dev/null &
  local pid=$!
  printf '%s\n' "$pid" > "$PIDFILE"
  chmod 600 "$PIDFILE"
  for _ in {1..30}; do
    if check_health; then
      echo "WiFiScope X 2.0.0 is running at $(browser_url)"
      echo "Browser UI: $(browser_url)"
      echo "Log file: $LOGFILE"
      return 0
    fi
    if ! kill -0 "$pid" 2>/dev/null; then
      rm -f -- "$PIDFILE"
      echo "WiFiScope X exited during startup. See $LOGFILE" >&2
      tail -n 30 "$LOGFILE" >&2 || true
      return 1
    fi
    sleep 1
  done
  if is_managed_pid "$pid"; then
    kill -TERM "$pid" 2>/dev/null || true
    for _ in {1..5}; do
      is_managed_pid "$pid" || break
      sleep 1
    done
    if is_managed_pid "$pid"; then kill -KILL "$pid" 2>/dev/null || true; fi
  fi
  rm -f -- "$PIDFILE"
  echo "WiFiScope X did not become healthy within 30 seconds. The startup process was stopped; see $LOGFILE" >&2
  return 1
}

stop_service() {
  local pid
  if ! pid="$(managed_pid)"; then
    if [[ -r "$PIDFILE" ]]; then rm -f -- "$PIDFILE"; fi
    echo "No managed WiFiScope X process is running."
    return 0
  fi
  kill -TERM "$pid"
  for _ in {1..20}; do
    if ! kill -0 "$pid" 2>/dev/null; then
      rm -f -- "$PIDFILE"
      echo "WiFiScope X stopped."
      return 0
    fi
    sleep 1
  done
  if is_managed_pid "$pid"; then
    echo "WiFiScope X did not stop cleanly; sending SIGKILL to the managed process." >&2
    kill -KILL "$pid" 2>/dev/null || true
  fi
  rm -f -- "$PIDFILE"
  echo "WiFiScope X stopped."
}

ACTION="${1:-}"
if [[ -z "$ACTION" ]]; then usage; exit 2; fi
shift
case "$ACTION" in
  start)
    start_service "$@"
    ;;
  stop)
    (($# == 0)) || { usage; exit 2; }
    stop_service
    ;;
  restart)
    stop_service
    start_service "$@"
    ;;
  status)
    (($# == 0)) || { usage; exit 2; }
    if check_health; then
      echo "WiFiScope X is healthy at $(browser_url)"
      if pid="$(managed_pid)"; then echo "Managed PID: $pid"; else echo "Process: managed externally"; fi
      exit 0
    fi
    echo "WiFiScope X is not responding at $(health_url)"
    if [[ -r "$PIDFILE" ]]; then echo "PID file: $PIDFILE"; fi
    exit 1
    ;;
  logs)
    if [[ ! -x "$BIN" ]]; then echo "WiFiScope X is not installed." >&2; exit 1; fi
    exec "$BIN" logs "$@"
    ;;
  backup)
    if [[ ! -x "$BIN" ]]; then echo "WiFiScope X is not installed." >&2; exit 1; fi
    mkdir -p "${STATE_DIR}/backups"
    if (($# == 0)); then set -- "${STATE_DIR}/backups/wifiscope-v2-$(date -u +%Y%m%d-%H%M%S).sqlite3"; fi
    exec "$BIN" backup "$@"
    ;;
  restore)
    if (($# != 1)); then echo "Usage: restore.sh BACKUP.sqlite3" >&2; exit 2; fi
    if [[ ! -x "$BIN" ]]; then echo "WiFiScope X is not installed." >&2; exit 1; fi
    local_was_running=0
    if check_health; then
      if ! managed_pid >/dev/null; then
        echo "Refusing restore while WiFiScope is running outside this lifecycle manager; stop that service first." >&2
        exit 1
      fi
      local_was_running=1
    elif managed_pid >/dev/null; then
      local_was_running=1
    fi
    if ((local_was_running)); then stop_service; fi
    if "$BIN" restore "$1"; then
      restore_status=0
    else
      restore_status=$?
    fi
    if ((local_was_running)); then start_service || exit $?; fi
    exit "$restore_status"
    ;;
  doctor)
    if [[ ! -x "$BIN" ]]; then echo "WiFiScope X is not installed." >&2; exit 1; fi
    exec "$BIN" doctor "$@"
    ;;
  *)
    usage
    exit 2
    ;;
esac
