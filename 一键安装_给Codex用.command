#!/bin/bash
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

# 按优先级寻找 Mac 上可用的 Python 3.10+（兼容 Apple Silicon Homebrew / 官方安装包 / Conda / 系统路径）
find_python310() {
  local cand
  for cand in \
    python3.12 python3.11 python3.13 python3.10 \
    /opt/homebrew/bin/python3.12 /opt/homebrew/bin/python3.11 /opt/homebrew/bin/python3.13 /opt/homebrew/bin/python3 \
    /Library/Frameworks/Python.framework/Versions/3.12/bin/python3 \
    /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 \
    /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 \
    /Library/Frameworks/Python.framework/Versions/3.10/bin/python3 \
    /usr/local/bin/python3.12 /usr/local/bin/python3.11 /usr/local/bin/python3 \
    python3; do
    if command -v "$cand" >/dev/null 2>&1; then
      if "$cand" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1; then
        command -v "$cand"
        return 0
      fi
    elif [ -x "$cand" ]; then
      if "$cand" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1; then
        echo "$cand"
        return 0
      fi
    fi
  done
  return 1
}

PY="$(find_python310 || true)"
if [ -z "$PY" ]; then
  echo "============================================================"
  echo "未检测到 Python 3.10 或更高版本（macOS 自带默认 python3 为 3.9，无法直接运行）。"
  echo "请先执行以下任一方式安装 Python 3.12（M1/M2/M3 芯片通用）："
  echo "  方式 A（Homebrew）：brew install python@3.12"
  echo "  方式 B（官网安装包）：https://www.python.org/downloads/macos/"
  echo "安装完成后重新运行：bash \"$0\""
  echo "============================================================"
  exit 1
fi

echo "使用 Python：$PY ($("$PY" --version))"
"$PY" "$DIR/install_for_codex_mac.py" "$@"
