#!/usr/bin/env bash
# Start/reuse the loopback dashboard, open it, then run guarded board inspections.
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"
PYTHON="$ROOT/local/host-env/bin/python"
CONFIG="$ROOT/config/portable-link.json"
URL="http://127.0.0.1:8088"
DASHBOARD_PID=""

fail() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
[[ -x "$PYTHON" ]] || fail "Host environment missing. Complete MAC_TESTING.md setup first (expected $PYTHON)."
[[ -f "$CONFIG" ]] || fail "Private board profile missing: $CONFIG (see config/portable-link.example.json)."

# TCP alone can succeed against the Mac itself if Wi-Fi shares the board IP.
BOARD_IP="$("$PYTHON" -B - "$CONFIG" <<'PY'
import json
import sys

sys.path.insert(0, 'deployment/portable-v1/tools/analysis')
from portable_network import resolve_link

try:
    with open(sys.argv[1]) as profile:
        link = resolve_link(json.load(profile)['board']['host'])
except (KeyError, OSError, ValueError) as error:
    sys.exit(f'Private Ethernet check failed: {error}')
print(link['board_ip'])
PY
)" || fail "Check your Ethernet settings and turn off Wi-Fi if it conflicts with the board subnet."
/usr/bin/nc -z -G 2 "$BOARD_IP" 22 || fail "SiMa board $BOARD_IP is not reachable on SSH/22. Check Ethernet/link and profile."
[[ -t 0 ]] || fail "Run this script in Terminal so the board password can be entered securely."

dashboard_ready() {
  curl --noproxy '*' --silent --fail --max-time 1 "$URL/bridge/status.json" |
    "$PYTHON" -c 'import json, sys; data = json.load(sys.stdin); sys.exit(not (isinstance(data.get("receiver_available"), bool) and "supervisor_state" in data))' 2>/dev/null
}

cleanup() {
  if [[ -n "$DASHBOARD_PID" ]]; then
    kill -TERM "$DASHBOARD_PID" 2>/dev/null || true
    wait "$DASHBOARD_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT

if dashboard_ready; then
  echo "Reusing dashboard already serving at $URL"
else
  # Do not take over a port occupied by an unrelated service.
  if /usr/bin/nc -z -G 1 127.0.0.1 8088; then
    fail "Port 8088 is occupied but is not serving this dashboard; refusing to replace it."
  fi
  "$PYTHON" -B frontend/serve.py --port 8088 >local/dashboard-8088.log 2>&1 &
  DASHBOARD_PID=$!
  for _ in {1..40}; do
    if dashboard_ready; then break; fi
    if ! kill -0 "$DASHBOARD_PID" 2>/dev/null; then
      tail -40 local/dashboard-8088.log >&2 || true
      fail "Dashboard failed to start."
    fi
    sleep 0.25
  done
  dashboard_ready || fail "Dashboard did not become ready. See local/dashboard-8088.log."
  echo "Started dashboard (PID $DASHBOARD_PID) at $URL"
fi

/usr/bin/open "$URL" || echo "Open $URL in your browser."
echo "Starting guarded continuous inspections. Enter the board SSH password when prompted."
echo "Select Settings → Data source → Live receiver in the dashboard if needed."
echo "Press Ctrl+C here to request cleanup of this run; do not start another camera/inspection process."
"$PYTHON" -B run-continuous.py --config "$CONFIG" --ask-password
