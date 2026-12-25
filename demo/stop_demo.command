#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
pkill -9 -x BUPT-SipPhone 2>/dev/null || true
"$ROOT/server/stop_testbed.sh"
echo "已关闭全部演示窗口与本地 SIP/STUN/TURN 服务。"
