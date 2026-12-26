#!/bin/bash
python3 -B -X utf8 "$(dirname "$0")/preflight.py" "$@"
status=$?
if [[ -t 0 && $# -eq 0 ]]; then
    read -r -p "按回车键关闭窗口。"
fi
exit "$status"
