#!/bin/bash
set -e
task_root="$(cd -- "$(dirname -- "$0")" && pwd)"
for task_python in python3.12 python3.13 python3.11 python3.10 python3; do
    if command -v "$task_python" >/dev/null 2>&1 && "$task_python" -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
        exec "$task_python" "$task_root/local.py" factory "$@"
    fi
done
printf '%s\n' '需要 Python 3.10 或更新版本。安装后重新打开本启动器。'
read -r -p '按回车关闭窗口' task_reply
