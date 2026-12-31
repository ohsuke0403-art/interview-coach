"""確定した chain_drafts を本質問4問ずつ採点し、eval_fixtures/chains に保存する。"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT))

from graph.chain_store import (
    chain_store_unit,
    history_text,
    save_chain,
    score_chain_answer,
    score_units,
    unit_answer_text,
    unit_question_text,
)
from providers import force_mock, scoring_provider

DRAFTS = ROOT / "eval_fixtures" / "chain_drafts"
CHAINS = ROOT / "eval_fixtures" / "chains"
ES = ROOT / "eval_fixtures" / "es"
LEDGER = ROOT / "eval_fixtures" / "es_ids.json"
PROGRESS = ROOT / "eval_fixtures" / "chain_score_progress.jsonl"

# 1問のグラフは LLM を複数回呼ぶ。無料枠の1分制限に当たりにくくする。
PAUSE_SECONDS = 4
MAX_TRIES = 6
BASE_IDS = ("q1", "q2", "q3", "q4")


def _load_json(path: Path) -> dict:
    """JSON ファイルを辞書として読む。"""
    return json.loads(path.read_text(encoding="utf-8"))


def _existing_answers(es_id: str) -> dict[str, dict]:
    """途中まで保存した chains を、question_id で引けるようにする。"""
    path = CHAINS / f"{es_id}.json"
    if not path.exists():
        return {}
    body = _load_json(path)
    answers = body.get("answers") or []
    ids = [str(row.get("question_id")) for row in answers]
    # 深掘りを別件で採点した古いファイルは使わない。
    if any(question_id.endswith("-d") for question_id in ids):
        return {}
    found = {}
    for row in answers:
        found[str(row.get("question_id"))] = row
    return found


def _already_scored(saved: dict | None, unit: dict) -> bool:
    """同じ採点文で、model_id が残っていれば採点済みとみなす。"""
    if not saved:
        return False
    if str(saved.get("scored_answer") or "").strip() != unit_answer_text(unit):
        return False
    return bool(saved.get("model_id"))


def _score_one(es: dict, unit: dict, history: str) -> dict:
    """本質問1件を採点する。深掘りがあるときはまとめて渡す。"""
    last_error: Exception | None = None
    question = {
        "question_id": unit["base"]["question_id"],
        "scored_question": unit_question_text(unit),
        "accepted": unit["base"].get("accepted", True),
    }
    answer = unit_answer_text(unit)
    for attempt in range(1, MAX_TRIES + 1):
        try:
            result = score_chain_answer(es, question, answer, history)
            model_id = str(result.get("model_id") or "")
            if not force_mock() and (not model_id or model_id == "mock"):
                raise RuntimeError("採点が mock に落ちた")
            return chain_store_unit(unit, result)
        except Exception as exc:
            last_error = exc
            wait = min(90, 10 * attempt)
            print(
                f"  採点失敗 {attempt}/{MAX_TRIES}: {exc}。{wait}秒待ってやり直します。",
                flush=True,
            )
            time.sleep(wait)
    raise RuntimeError(f"{unit['base'].get('question_id')} の採点に失敗: {last_error}")


def _append_progress(es_id: str, question_id: str, model_id: str) -> None:
    """裏で回している進捗を1行ずつ残す。"""
    PROGRESS.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(
        {"es_id": es_id, "question_id": question_id, "model_id": model_id},
        ensure_ascii=False,
    )
    with PROGRESS.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")


def score_draft(es_id: str) -> Path:
    """下書き1本を本質問4件で採点し、途中経過も含めて chains に書く。"""
    draft_path = DRAFTS / f"{es_id}.json"
    es_path = ES / f"{es_id}.json"
    if not draft_path.exists():
        raise FileNotFoundError(f"下書きが無い: {es_id}")
    draft = _load_json(draft_path)
    es = _load_json(es_path)
    units = score_units(draft.get("turns") or [])

    saved = _existing_answers(es_id)
    answers: list[dict] = []
    done_units: list[dict] = []
    for unit in units:
        question_id = str(unit["base"].get("question_id"))
        previous = saved.get(question_id)
        history = history_text(done_units)
        if _already_scored(previous, unit):
            print(f"{es_id} {question_id} は採点済みなので飛ばす", flush=True)
            answers.append(previous)
            done_units.append(unit)
            continue
        print(f"{es_id} {question_id} を採点する", flush=True)
        row = _score_one(es, unit, history)
        answers.append(row)
        done_units.append(unit)
        save_chain(CHAINS, es, answers)
        _append_progress(es_id, question_id, str(row.get("model_id")))
        time.sleep(PAUSE_SECONDS)
    if [row.get("question_id") for row in answers] != list(BASE_IDS):
        raise RuntimeError(f"{es_id} の採点が本質問4件になっていない")
    return save_chain(CHAINS, es, answers)


def main() -> None:
    load_dotenv(ROOT / ".env")
    if scoring_provider() == "mock" and not force_mock():
        raise SystemExit("採点キーが無いので mock にはしない")

    ledger = _load_json(LEDGER)
    # 比較用の採点は、下書きがある調整用だけを対象にする。
    allowed = list(ledger["adjust"])
    wanted = sys.argv[1:] or allowed
    unknown = [es_id for es_id in wanted if es_id not in allowed]
    if unknown:
        raise SystemExit(f"調整用以外は開かない: {', '.join(unknown)}")

    print(
        f"採点を始める。provider={scoring_provider()} 対象={', '.join(wanted)}",
        flush=True,
    )
    for es_id in wanted:
        path = score_draft(es_id)
        print(f"保存した: {path}", flush=True)
    print("採点が終わった", flush=True)


if __name__ == "__main__":
    main()
