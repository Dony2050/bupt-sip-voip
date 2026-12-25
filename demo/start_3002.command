#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
"$ROOT/server/start_testbed.sh"
exec "$ROOT/client/build/BUPT-SipPhone" \
  --data-dir "$ROOT/demo/profiles" \
  --profile 3002
