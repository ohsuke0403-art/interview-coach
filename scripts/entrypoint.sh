#!/usr/bin/env bash
set -euo pipefail

# app.py の変数 app（FastAPI）を、コンテナの内側だけに公開する
uvicorn app:app --host 127.0.0.1 --port 8000 &
API_PID=$!

sleep 2
if ! kill -0 "$API_PID" 2>/dev/null; then
  echo "FastAPI failed to start" >&2
  exit 1
fi

# ui/api_client.py の api_base() がこの値を読む
export COACH_API_BASE="${COACH_API_BASE:-http://127.0.0.1:8000}"

PORT="${PORT:-8501}"
exec streamlit run streamlit_app.py \
  --server.address=0.0.0.0 \
  --server.port="$PORT" \
  --browser.gatherUsageStats=false 