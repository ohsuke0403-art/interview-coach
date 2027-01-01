# 面接コーチ

ブラウザで面接を練習できるアプリです。志望業界と志望職種を入力し、「志望動機」か「エピソード」のどちらかを選んで ES を登録すると、そのモードの**本質問4問**で面接が始まります。

- 回答に矛盾や具体性の不足があるときは、その質問の**深掘り**が1回だけ出ます。
- 本質問1問ごとに、子項目8個を ○・△・× で採点し、親項目3つ（受け答え7.5点、論理的思考力7.5点、志望動機なら継続性10点、エピソードなら再現性10点）を出します。4問分を足すと、受け答え30点、論理的思考力30点、継続性または再現性40点の合計100点になります。深掘りが出たときは、深掘りに答えたあとで本質問の回答と合わせて採点します。
- 面接中は点数を出さず、終わったあとに親項目、総評、各問の子項目と助言、次にやることが優先度順で3件出ます。

API キーがなくても、mock（固定の採点）で最後まで動きます。mock では、句点「。」を含まない回答をしたときに深掘りが出ます。

`GEMINI_API_KEY` があるときは、Gemini が回答の内容を見て採点と深掘りをします（[環境変数](#環境変数)を参照）。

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

次のコマンドで、API(FastAPI)と画面(streamlit)が同時に起動します。

```bash
./scripts/run_local.sh
```

`.env` にキーを入れたまま mock で試したいときは、`FORCE_MOCK=1 ./scripts/run_local.sh` で起動します。

ブラウザで <http://localhost:8501> を開きます。終了するときは、それぞれのターミナルで `Ctrl+C` を押します。

## 使い方

1. 「プロフィールへ」を押し、「志望動機」か「エピソード」を選びます。
2. 志望業界、志望職種、ES を入力して「保存して練習に進む」を押します。
3. 「面接を開始する」を押すと、質問文が表示されます。「質問を読み上げる」を押すと音声でも聞けます。
4. 100文字以上で回答し、「送信する」を押します。必要に応じて深掘りが入ります。点数は面接中には出ません。
5. 本質問4問が終わったら「結果とタスクへ」を押し、親項目、総評、子項目、次にやることを確認します。「面接画面に戻る」から、同じプロフィールでもう一度練習できます。業界や ES を変えるときは「プロフィールの設定に戻る」を押します。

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
| `FORCE_MOCK` | `1` にすると、キーがあっても mock で動きます |
| `COACH_PASSCODE` | 画面の合言葉。空なら合言葉なしで使えます。合言葉を作って設定することもできます |

`GEMINI_API_KEY` が空のときは `GOOGLE_API_KEY` も読みます。キーが無いときは mock で動きます。

合言葉を使うときは、`.env` の `COACH_PASSCODE` に好きな文字列を書いて起動し直します。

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
| `POST` | `/coach/sessions/{session_id}/answers` | 今の質問に答え、次の質問を受け取る。点数は返さない |
| `POST` | `/coach/sessions/{session_id}/complete` | 採点が終わるまで待ち、点数のまとめと宿題を受け取る |
| `GET` | `/coach/profiles/{profile_id}/tasks` | 宿題の一覧を受け取る |
| `PATCH` | `/coach/tasks/{task_id}` | 宿題を完了にする |

起動の確認は次のコマンドで行います。`{"status":"ok"}` が返れば成功です。

```bash
curl -sS http://127.0.0.1:8000/health
```

回答するときは、直前のレスポンスで返ってきた `question_id` を送り、`done` が `true` になるまで繰り返します。深掘りが入ると次の ID は `q1-d` のようになるため、ID を決め打ちしないでください。送信の応答では `scores` はいつも `null` です。点数は complete のときにまとめて返ります。回答は100文字以上必要です。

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
    "industry_name": "情報通信",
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
    print(task["title"])
EOF
```

エピソードを試すときは、`mode` を `episode` にし、`motivation_text` の代わりに `episode_text` を送ります。

## Docker で起動する

Docker を使うと、API と画面が1つのコンテナで起動します。

```bash
docker build -t job-coach .
docker run --rm -p 8501:8501 -e FORCE_MOCK=1 job-coach
```

ブラウザで <http://127.0.0.1:8501> を開きます。実際の LLM を使うときは、`-e FORCE_MOCK=1` を `--env-file .env` に置き換えます。このとき `.env` に `COACH_PASSCODE` も書いてください。キーだけがあって合言葉が空だと、Docker は起動しません。

## 主なファイル

| ファイル | 役割 |
| --- | --- |
| `app.py`、`routers/coach.py` | API の入口と各エンドポイント |
| `schemas_coach.py` | API の入出力の型 |
| `graph/session.py` | 面接の進行と、総評・タスクの作成 |
| `graph/chain_questions.py` | 本質問と深掘りの判定 |
| `graph/score_unit.py` | 本質問と深掘りの回答をまとめる処理 |
| `graph/coach.py`、`graph/coach_llm.py` | 回答の採点 |
| `sub_item_scoring.py` | 子項目から親項目を計算する |
| `providers.py` | 使う LLM の選択 |
| `streamlit_app.py`、`pages/`、`ui/` | 画面 |
| `test_*.py` | テスト |
