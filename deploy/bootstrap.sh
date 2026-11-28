#!/usr/bin/env bash
# Restore the minimal environment without executing business scripts.
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
VENV="$ROOT/.venv"
if command -v uv >/dev/null 2>&1; then
  if [[ ! -x "$VENV/bin/python" ]]; then
    uv venv "$VENV" --python python3
  fi
  uv pip install --python "$VENV/bin/python" -r "$ROOT/deploy/requirements.lock.txt"
else
  if [[ ! -x "$VENV/bin/python" ]]; then
    python3 -m venv "$VENV"
  fi
  "$VENV/bin/python" -m pip install -r "$ROOT/deploy/requirements.lock.txt"
fi
chmod +x "$ROOT/bin/xiachen"
"$ROOT/bin/xiachen" check
"$ROOT/bin/xiachen" status
