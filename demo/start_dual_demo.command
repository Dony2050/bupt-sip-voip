#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

echo "[1/3] 清理旧客户端窗口..."
pkill -9 -x BUPT-SipPhone 2>/dev/null || true
sleep 0.5

echo "[2/3] 启动本地 SIP 呼叫中心 (5060) 与 coturn STUN/TURN (3478)..."
"$ROOT/server/start_testbed.sh"

echo "[3/3] 启动预配双分机 3001 (:5062) 与 3002 (:5064)..."
nohup "$ROOT/client/build/BUPT-SipPhone" --data-dir "$ROOT/demo/profiles" --profile 3001 >/tmp/bupt_3001.log 2>&1 &
sleep 1
nohup "$ROOT/client/build/BUPT-SipPhone" --data-dir "$ROOT/demo/profiles" --profile 3002 >/tmp/bupt_3002.log 2>&1 &

echo ""
echo "=============================================="
echo "  双分机演示环境已启动！"
echo "  - 窗口 1：分机 3001 (端口 5062，真摄像头+麦克风)"
echo "  - 窗口 2：分机 3002 (端口 5064，Studio Cam测试画面)"
echo "  直接在窗口 1 拨打 3002 即可双向视频通话！"
echo "  结束演示运行：\"$ROOT/demo/stop_demo.command\""
echo "=============================================="
