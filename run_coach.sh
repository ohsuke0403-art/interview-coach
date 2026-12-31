#!/usr/bin/env bash
# 就活プロジェクトの .venv（Python 3.11）で graph/coach.py を実行する
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"
exec "$ROOT/.venv/bin/python" "$ROOT/graph/coach.py"
