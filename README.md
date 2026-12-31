# 面接コーチ

ブラウザで面接を練習できるアプリです。志望企業と志望職種を入力し、「志望動機」か「エピソード」のどちらかを選んで ES を登録すると、そのモードの**本質問4問**で面接が始まります。

- 回答に矛盾や具体性の不足があるときは、その質問の**深掘り**が1回だけ出ます。
- 回答するたびに、6つの観点（構成、具体性、論理、職種・志望合致、経歴との一致、伝え方）の点数と短い講評が返ります。
- 面接が終わると、期限付きの宿題が3〜5件出ます。

API キーがなくても、mock（固定の採点）で最後まで動きます。mock では、句点「。」を含まない回答をしたときに深掘りが出ます。

API キーがあるときは Gemini を優先して使い、回答の内容を見て採点と深掘りをします。採点は Gemini、OpenAI、mock の順に選ばれます。深掘りの判定には Gemini を使います（[環境変数](#環境変数)を参照）。

## セットアップ

Python 3.11 以上が必要です。以下のコマンドは、この README があるフォルダで実行してください。

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp -n .env.example .env
```

`python3.11` が見つからない場合は、[uv](https://docs.astral.sh/uv/) でも準備できます。

```bash
uv venv --python 3.11
source .venv/bin/activate
uv pip install -r requirements.txt
cp -n .env.example .env
```

`cp -n` は、すでにある `.env` を上書きしません。キーなしで試すだけなら、`.env` のキーは空のままで構いません。

## 起動

API（FastAPI）と画面（Streamlit）の両方を起動します。画面だけではプロフィールを保存できません。

1つ目のターミナルで API を起動します。

```bash
source .venv/bin/activate
uvicorn app:app --host 127.0.0.1 --port 8000
```

`.env` にキーを入れたまま mock で試したいときは、`FORCE_MOCK=1 uvicorn app:app --host 127.0.0.1 --port 8000` で起動します。

2つ目のターミナルで画面を起動します。

```bash
source .venv/bin/activate
streamlit run streamlit_app.py
```

ブラウザで <http://localhost:8501> を開きます。終了するときは、それぞれのターミナルで `Ctrl+C` を押します。

## 使い方

1. 「プロフィールへ」を押し、「志望動機」か「エピソード」を選びます。
2. 志望企業、志望職種、ES を入力して「保存して練習に進む」を押します。週あたり使える時間は宿題の数に、面接日は一部の宿題の期限に使われます。
3. 「面接を開始する」を押し、「質問を読み上げる」で質問を聞きます。質問文は画面に表示されません。
4. 100文字以上で回答し、「送信して採点」を押します。必要に応じて深掘りが入ります。
5. 本質問4問が終わったら「結果とタスクへ」を押し、点数と宿題を確認します。

## テスト

API キーもサーバーの起動も不要です。

```bash
source .venv/bin/activate
FORCE_MOCK=1 python -m unittest discover -s . -p "test_*.py"
```

最後に `OK` と表示されれば成功です。

## 環境変数

`.env` に設定します。変更したら API を起動し直してください。

| 変数 | 用途 |
| --- | --- |
| `GEMINI_API_KEY` | Gemini の API キー。採点と深掘りに使います |
| `GEMINI_MODEL` | Gemini のモデル。省略時は `gemini-3.1-flash-lite` |
| `OPENAI_API_KEY` | Gemini のキーがないときに採点で使います |
| `OPENAI_MODEL` | OpenAI のモデル。省略時は `gpt-4.1-nano` |
| `FORCE_MOCK` | `1` にすると、キーがあっても mock で動きます |

`GEMINI_API_KEY` が空のときは `GOOGLE_API_KEY` も読みます。

実際の LLM で使うときは `GEMINI_API_KEY` を設定してください。深掘りの判定は Gemini 専用のため、`OPENAI_API_KEY` だけを設定すると、回答のたびに再試行で数分待たされます。

## コミットしないもの

- `.env`：API キーが入るため、コミットしないでください。共有するのはキーが空の `.env.example` だけです。
- `data/`：入力したプロフィール、ES、回答、宿題が保存されます。個人の情報が含まれるので、コミットしないでください。

どちらも `.gitignore` と `.dockerignore` で除外してあります。

## API から試す

画面を使わずに、API を直接呼ぶこともできます。API の起動中は <http://127.0.0.1:8000/docs> から各エンドポイントを試せます。

| メソッド | パス | 説明 |
| --- | --- | --- |
| `GET` | `/health` | 起動を確認する |
| `PUT` | `/coach/profile` | プロフィールを保存し、`profile_id` を受け取る |
| `POST` | `/coach/sessions` | 面接を始め、`session_id` と最初の質問を受け取る |
| `POST` | `/coach/sessions/{session_id}/answers` | 今の質問に答え、点数と次の質問を受け取る |
| `POST` | `/coach/sessions/{session_id}/complete` | 面接を終え、点数のまとめと宿題を受け取る |
| `GET` | `/coach/profiles/{profile_id}/tasks` | 宿題の一覧を受け取る |
| `PATCH` | `/coach/tasks/{task_id}` | 宿題を完了にする |

起動の確認は次のコマンドで行います。`{"status":"ok"}` が返れば成功です。

```bash
curl -sS http://127.0.0.1:8000/health
```

回答するときは、直前のレスポンスで返ってきた `question_id` を送り、`done` が `true` になるまで繰り返します。深掘りが入ると次の ID は `q1-d` のようになるため、ID を決め打ちしないでください。回答は100文字以上必要です。

次の例は、mock で起動した API に対して面接を最後まで進めます。仮想環境を有効にした別のターミナルで実行してください。

```bash
python - <<'EOF'
import httpx

api = httpx.Client(base_url="http://127.0.0.1:8000/coach", timeout=120)

def call(method, path, body=None):
    res = api.request(method, path, json=body)
    res.raise_for_status()
    return res.json()

profile = call("PUT", "/profile", {
    "company_name": "例株式会社",
    "job_title": "データアナリスト",
    "mode": "motivation",
    "motivation_text": "統計で現場の判断を早くしたい。",
})
turn = call("POST", "/sessions", {"profile_id": profile["profile_id"]})
session_id = turn["session_id"]

# mock で深掘りを出さないよう、句点を含む回答にする
answer = "売上データを集計して、店舗の在庫を減らす提案をしました。" * 4

while not turn["done"]:
    print(turn["question_id"], turn["question"])
    turn = call("POST", f"/sessions/{session_id}/answers", {
        "question_id": turn["question_id"],
        "answer": answer,
    })

result = call("POST", f"/sessions/{session_id}/complete")
print("平均点:", result["summary"]["average"])
for task in result["tasks"]:
    print(task["due_date"], task["title"])
EOF
```

エピソードを試すときは、`mode` を `episode` にし、`motivation_text` の代わりに `episode_text` を送ります。

## Docker で起動する

Docker を使うと、API と画面が1つのコンテナで起動します。

```bash
docker build -t job-coach .
docker run --rm -p 8501:8501 -e FORCE_MOCK=1 job-coach
```

ブラウザで <http://127.0.0.1:8501> を開きます。実際の LLM を使うときは、`-e FORCE_MOCK=1` を `--env-file .env` に置き換えます。

## 主なファイル

| ファイル | 役割 |
| --- | --- |
| `app.py`、`routers/coach.py` | API の入口と各エンドポイント |
| `schemas_coach.py` | API の入出力の型 |
| `graph/session.py` | 面接の進行と宿題の作成 |
| `graph/chain_questions.py` | 本質問と深掘りの判定 |
| `graph/coach.py`、`graph/coach_llm.py` | 回答の採点 |
| `providers.py` | 使う LLM の選択 |
| `streamlit_app.py`、`pages/`、`ui/` | 画面 |
| `test_*.py` | テスト |
