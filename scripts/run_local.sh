#!/usr/bin/env bash
# 手元で API と画面を一緒に起動する。.env にキーが無ければ mock で動く。
set -euo pipefail

# どこから実行しても、app.py があるフォルダに移動する
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

# 仮想環境があればその Python を使う
if [ -x "$ROOT/.venv/bin/python" ]; then
  PYTHON="$ROOT/.venv/bin/python"
else
  PYTHON="python3"
fi

# API が応答するかを確かめる
api_ready() {
  curl -fs http://127.0.0.1:8000/health >/dev/null 2>&1
}

if api_ready; then
  echo "ポート 8000 で別の API が動いています。先に止めてください" >&2
  exit 1
fi

# API を裏で起動し、スクリプトが終わるときに一緒に止める
"$PYTHON" -m uvicorn app:app --host 127.0.0.1 --port 8000 &
API_PID=$!
trap 'kill "$API_PID" 2>/dev/null || true' EXIT

# API が応答するまで最大30秒待つ
for _ in $(seq 1 60); do
  if ! kill -0 "$API_PID" 2>/dev/null; then
    echo "API を起動できませんでした" >&2
    exit 1
  fi
  if api_ready; then
    break
  fi
  sleep 0.5
done
if ! api_ready; then
  echo "API が応答しません" >&2
  exit 1
fi

# 画面を前面で起動する。exec を付けないので、終了時に trap が動く
export COACH_API_BASE="http://127.0.0.1:8000"
"$PYTHON" -m streamlit run streamlit_app.py \
  --server.address=127.0.0.1 \
  --server.port=8501 \
  --browser.gatherUsageStats=false