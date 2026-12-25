#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SIP_SCRIPT="$SCRIPT_DIR/sip_server/bupt_sip_server.py"
TURN_CONF="$SCRIPT_DIR/turn_server/turnserver.conf"
RUN_DIR="$SCRIPT_DIR/run"
LOG_DIR="$SCRIPT_DIR/logs"

SIP_HOST="0.0.0.0"
SIP_PORT="5060"
ADVERTISED_IP=""
TURN_PORT="3478"
LAN_IP=""
ACCOUNTS_FILE=""
START_TURN=1
EXTRA_SIP_ARGS=()

usage() {
  cat <<EOF
Usage: $(basename "$0") [options]

Starts the BUPT SIP Call Center Server (bupt_sip_server.py) and coturn STUN/TURN server.

Options:
  --sip-host <ip>         SIP server bind IP (default: 0.0.0.0)
  --sip-port <port>       SIP server UDP/TCP port (default: 5060)
  --advertised-ip <ip>    Explicit SIP advertised IP for Via/Record-Route/SDP
  --turn-port <port>      coturn STUN/TURN port (default: 3478)
  --lan-ip <ip>           Optional LAN IP override for coturn listening/relay IP
  --accounts-file <path>  Optional JSON accounts file for SIP server
  --log-dir <dir>         Log directory (default: server/logs)
  --no-turn               Do not start coturn STUN/TURN server
  -h, --help              Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --sip-host)
      SIP_HOST="$2"; shift 2 ;;
    --sip-port)
      SIP_PORT="$2"; shift 2 ;;
    --advertised-ip)
      ADVERTISED_IP="$2"; shift 2 ;;
    --turn-port)
      TURN_PORT="$2"; shift 2 ;;
    --lan-ip)
      LAN_IP="$2"; shift 2 ;;
    --accounts-file)
      ACCOUNTS_FILE="$2"; shift 2 ;;
    --log-dir)
      LOG_DIR="$2"; shift 2 ;;
    --no-turn)
      START_TURN=0; shift ;;
    -h|--help)
      usage; exit 0 ;;
    *)
      EXTRA_SIP_ARGS+=("$1"); shift ;;
  esac
done

mkdir -p "$RUN_DIR" "$LOG_DIR"

SIP_PID_FILE="$RUN_DIR/sip_server.pid"
TURN_PID_FILE="$RUN_DIR/turnserver.pid"
SIP_LOG_FILE="$LOG_DIR/sip_server.log"
TURN_LOG_FILE="$LOG_DIR/turnserver.log"

is_running() {
  local pid_file="$1"
  if [[ -f "$pid_file" ]]; then
    local pid
    pid="$(cat "$pid_file" 2>/dev/null || true)"
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      return 0
    fi
  fi
  return 1
}

# 1. Start BUPT SIP Server
if is_running "$SIP_PID_FILE"; then
  echo "[SIP] Already running (PID $(cat "$SIP_PID_FILE"))."
else
  SIP_CMD=(
    python3 "$SIP_SCRIPT"
    --host "$SIP_HOST"
    --port "$SIP_PORT"
    --log-file "$SIP_LOG_FILE"
  )
  if [[ -n "$ADVERTISED_IP" ]]; then
    SIP_CMD+=(--advertised-ip "$ADVERTISED_IP")
  fi
  if [[ -n "$ACCOUNTS_FILE" ]]; then
    SIP_CMD+=(--accounts-file "$ACCOUNTS_FILE")
  fi
  if [[ ${#EXTRA_SIP_ARGS[@]} -gt 0 ]]; then
    SIP_CMD+=("${EXTRA_SIP_ARGS[@]}")
  fi

  echo "[SIP] Starting bupt_sip_server.py on ${SIP_HOST}:${SIP_PORT}..."
  nohup "${SIP_CMD[@]}" >/dev/null 2>>"$LOG_DIR/sip_stderr.log" &
  SIP_PID=$!
  echo "$SIP_PID" > "$SIP_PID_FILE"

  # Health check: send real RFC 3261 OPTIONS probe over UDP
  SIP_HEALTHY=0
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    if ! kill -0 "$SIP_PID" 2>/dev/null; then
      echo "[SIP] ERROR: SIP server exited unexpectedly. Check $SIP_LOG_FILE and $LOG_DIR/sip_stderr.log" >&2
      rm -f "$SIP_PID_FILE"
      exit 1
    fi
    if python3 - "$SIP_PORT" <<'PYEOF'
import socket, sys
port = int(sys.argv[1])
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.settimeout(0.5)
msg = (
    f"OPTIONS sip:127.0.0.1:{port} SIP/2.0\r\n"
    f"Via: SIP/2.0/UDP 127.0.0.1:0;rport;branch=z9hG4bK-healthcheck\r\n"
    f"Max-Forwards: 70\r\n"
    f"From: <sip:health@127.0.0.1>;tag=hc1\r\n"
    f"To: <sip:127.0.0.1:{port}>\r\n"
    f"Call-ID: healthcheck-bupt\r\n"
    f"CSeq: 1 OPTIONS\r\n"
    f"Content-Length: 0\r\n\r\n"
).encode("utf-8")
try:
    s.sendto(msg, ("127.0.0.1", port))
    data, _ = s.recvfrom(4096)
    sys.exit(0 if b"SIP/2.0 200" in data else 1)
except Exception:
    sys.exit(1)
finally:
    s.close()
PYEOF
    then
      SIP_HEALTHY=1
      break
    fi
    sleep 0.25
  done

  if [[ "$SIP_HEALTHY" -eq 1 ]]; then
    echo "[SIP] Healthy (PID $SIP_PID) | UDP+TCP port $SIP_PORT | Log: $SIP_LOG_FILE"
  else
    echo "[SIP] WARNING: Server process running (PID $SIP_PID) but OPTIONS probe did not reply in time." >&2
  fi
fi

# 2. Start coturn STUN/TURN Server (if available and enabled)
if [[ "$START_TURN" -eq 1 ]]; then
  TURN_BIN=""
  for candidate in "$(command -v turnserver 2>/dev/null || true)" \
                   "/opt/homebrew/bin/turnserver" \
                   "/usr/local/bin/turnserver"; do
    if [[ -n "$candidate" && -x "$candidate" ]]; then
      TURN_BIN="$candidate"
      break
    fi
  done

  if [[ -z "$TURN_BIN" ]]; then
    echo "[TURN] coturn (turnserver) not found; skipping STUN/TURN startup."
    echo "[TURN] Install on macOS with: brew install coturn"
  elif is_running "$TURN_PID_FILE"; then
    echo "[TURN] Already running (PID $(cat "$TURN_PID_FILE"))."
  else
    TURN_CMD=(
      "$TURN_BIN"
      -c "$TURN_CONF"
      -p "$TURN_PORT"
      --log-file stdout
    )
    if [[ -n "$LAN_IP" ]]; then
      TURN_CMD+=(--listening-ip "$LAN_IP" --relay-ip "$LAN_IP")
    fi

    echo "[TURN] Starting coturn on port ${TURN_PORT}..."
    nohup "${TURN_CMD[@]}" >>"$TURN_LOG_FILE" 2>&1 &
    TURN_PID=$!
    echo "$TURN_PID" > "$TURN_PID_FILE"

    # Health check: send real RFC 5389 STUN Binding Request over UDP
    TURN_HEALTHY=0
    for _ in 1 2 3 4 5 6 7 8 9 10; do
      if ! kill -0 "$TURN_PID" 2>/dev/null; then
        echo "[TURN] WARNING: turnserver exited unexpectedly. Check $TURN_LOG_FILE" >&2
        rm -f "$TURN_PID_FILE"
        break
      fi
      if python3 - "$TURN_PORT" <<'PYEOF'
import os, socket, struct, sys
port = int(sys.argv[1])
txid = os.urandom(12)
# RFC 5389 STUN Binding Request: type=0x0001, len=0, magic=0x2112A442, txid
pkt = struct.pack("!HHI", 0x0001, 0, 0x2112A442) + txid
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.settimeout(0.5)
try:
    s.sendto(pkt, ("127.0.0.1", port))
    data, _ = s.recvfrom(2048)
    if len(data) >= 20:
        msg_type, _, magic = struct.unpack("!HHI", data[:8])
        if msg_type == 0x0101 and magic == 0x2112A442 and data[8:20] == txid:
            sys.exit(0)
    sys.exit(1)
except Exception:
    sys.exit(1)
finally:
    s.close()
PYEOF
      then
        TURN_HEALTHY=1
        break
      fi
      sleep 0.25
    done

    if [[ "$TURN_HEALTHY" -eq 1 ]]; then
      echo "[TURN] Healthy (PID $TURN_PID) | STUN/TURN UDP+TCP port $TURN_PORT | realm=bupt-voip.local | user=bupt"
    elif [[ -f "$TURN_PID_FILE" ]]; then
      echo "[TURN] WARNING: turnserver running (PID $TURN_PID) but STUN Binding probe timed out." >&2
    fi
  fi
fi

echo ""
echo "=== BUPT VoIP/SIP Testbed Ready ==="
echo "  SIP Registrar/Proxy : 127.0.0.1:${SIP_PORT} (realm=bupt-voip, IVR=12345)"
echo "  Default Accounts    : 3001/bupt3001, 3002/bupt3002, 3003/bupt3003, alice/bupt1234, bob/bupt1234"
echo "  STUN/TURN Server    : 127.0.0.1:${TURN_PORT} (user=bupt, pass=bupt2026)"
echo "  Stop Testbed        : \"$SCRIPT_DIR/stop_testbed.sh\""
