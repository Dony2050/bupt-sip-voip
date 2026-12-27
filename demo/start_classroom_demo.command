#!/bin/bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
python3 "$root/server/testbed.py" stop-demo >/dev/null 2>&1 || true
python3 "$root/server/testbed.py" stop >/dev/null 2>&1 || true
exec python3 "$root/server/testbed.py" demo --lan "$@"
