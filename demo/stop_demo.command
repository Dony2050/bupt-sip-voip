#!/bin/bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if command -v prlctl >/dev/null 2>&1; then
  win_vm="$(prlctl list -o status,name 2>/dev/null | awk 'tolower($1)=="running" && tolower($0) ~ /windows/ {$1=""; sub(/^ +/,""); print; exit}')"
  if [[ -n "${win_vm:-}" ]]; then
    prlctl exec "$win_vm" -- powershell.exe -NoProfile -NonInteractive -Command "Stop-Process -Name 'BUPT-SipPhone' -Force -ErrorAction SilentlyContinue" >/dev/null 2>&1 || true
  fi
fi
exec python3 "$root/server/testbed.py" stop-demo "$@"
