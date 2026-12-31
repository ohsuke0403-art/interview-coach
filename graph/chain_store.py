from __future__ import annotations
from pathlib import Path
import json
from graph.coach import build_coach_graph

# 比較用の採点は、本質問4問を単位にする。
BASE_QUESTION_IDS = ("q1", "q2", "q3", "q4")


def question_text(question: dict) -> str:
    """下書きの question と、保存後の text のどちらからでも質問文を取る。"""
    return str(question.get("text") or question.get("question") or "")


def score_units(turns: list[dict]) -> list[dict]:
    """本質問ごとに、深掘りがあればそれを足した採点単位を返す。"""
    by_id = {str(turn.get("question_id")): turn for turn in turns}
    units = []
    for base_id in BASE_QUESTION_IDS:
        base = by_id.get(base_id)
        if base is None or not str(base.get("answer") or "").strip():
            raise ValueError(f"{base_id} の回答が無い")
        deep = by_id.get(f"{base_id}-d")
        if deep is not None and not str(deep.get("answer") or "").strip():
            deep = None
        units.append({"base": base, "deep": deep})
    return units


def unit_question_text(unit: dict) -> str:
    """採点に渡す質問文。深掘りがあるときは本質問のあとに足す。"""
    text = question_text(unit["base"])
    deep = unit.get("deep")
    if deep:
        text += "\n深掘り: " + question_text(deep)
    return text


def unit_answer_text(unit: dict) -> str:
    """採点に渡す回答文。深掘りがあるときは本回答のあとに足す。"""
    text = str(unit["base"].get("answer") or "").strip()
    deep = unit.get("deep")
    if deep:
        text += "\n" + str(deep.get("answer") or "").strip()
    return text


def history_text(units: list[dict]) -> str:
    """2問目以降の採点が参照する、これまでの質問と回答。"""
    if not units:
        return ""
    blocks = []
    for index, unit in enumerate(units, start=1):
        lines = [
            f"問{index} 質問: {question_text(unit['base'])}",
            f"問{index} 回答: {str(unit['base'].get('answer') or '').strip()}",
        ]
        deep = unit.get("deep")
        if deep:
            lines.append(f"問{index} 深掘り質問: {question_text(deep)}")
            lines.append(f"問{index} 深掘り回答: {str(deep.get('answer') or '').strip()}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


# 人が点を付ける欄は、採点対象の文と深掘りのあとに置く。
CHAIN_ANSWER_KEY_ORDER = (
    "question_id",
    "question",
    "span",
    "span_from",
    "attempts",
    "answer",
    "defect",
    "model_id",
    "scored_question",
    "scored_answer",
    "followup",
    "sub_item_scores",
    "parent_scores",
)


def order_chain_answer(row: dict) -> dict:
    """回答1件のキーを、読む順に並べ直す。"""
    ordered = {}
    for key in CHAIN_ANSWER_KEY_ORDER:
        if key in row:
            ordered[key] = row[key]
    for key, value in row.items():
        if key == "draft_score":
            continue
        if key not in ordered:
            ordered[key] = value
    return ordered


def chain_store(question: dict, answer: str, score_result: dict) -> dict:
    """1問分の回答を受け取り、スコア結果を保存する。"""
    if not question.get("accepted", True):
        raise ValueError("不採用の質問には回答をつけない")
    row = {
        "question_id": question["question_id"],
        "question": question_text(question),
        "span": question.get("span") or "",
        "span_from": question.get("span_from") or "",
        "attempts": question.get("attempts", 1),
        "answer": answer.strip(),
        "model_id": score_result.get("model_id", "mock"),
        "sub_item_scores": None,
    }
    if question.get("defect"):
        row["defect"] = question["defect"]
    return order_chain_answer(row)


def chain_store_unit(unit: dict, score_result: dict) -> dict:
    """本質問1件分。深掘りがあるときは followup に残し、点はまとめて付ける。"""
    base = unit["base"]
    row = chain_store(base, str(base.get("answer") or ""), score_result)
    row["scored_question"] = unit_question_text(unit)
    row["scored_answer"] = unit_answer_text(unit)
    deep = unit.get("deep")
    if deep:
        row["followup"] = {
            "question_id": deep.get("question_id"),
            "question": question_text(deep),
            "span": deep.get("span") or "",
            "span_from": deep.get("span_from") or "",
            "answer": str(deep.get("answer") or "").strip(),
            "defect": deep.get("defect") or "",
        }
    return order_chain_answer(row)


def save_chain(directory: Path, es: dict, answers: list[dict]) -> Path:
    """ES 1本の回答を1ファイルにする。途中保存は1〜4件、完成は本質問4件。"""
    if not answers or len(answers) > 4:
        raise ValueError("回答は本質問4件まで")
    directory.mkdir(parents=True, exist_ok=True)
    body = {
        "es_id": es["id"],
        "mode": es["mode"],
        "answers": [order_chain_answer(answer) for answer in answers],
    }
    path = directory / f"{es['id']}.json"
    path.write_text(json.dumps(body, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def score_chain_answer(
    es: dict,
    question: dict,
    answer: str,
    history: str = "",
) -> dict:
    """今の採点グラフを1回だけ呼び、model_id を含む結果を返す。"""
    if es["mode"] == "motivation":
        motivation_text = es["text"]
        episode = {"id": es["id"], "es_text": "この連鎖の正本は志望動機である。"}
    else:
        motivation_text = "この連鎖の正本はエピソードである。"
        episode = {"id": es["id"], "es_text": es["text"]}
    state = {
        "status": "",
        "loop_count": 0,
        "max_loops": 3,
        "user_answer": answer,
        "question_text": str(question.get("scored_question") or question_text(question)),
        "motivation_text": motivation_text,
        "episode": episode,
        "es_text": es["text"],
        "history_text": history,
    }
    return build_coach_graph().invoke(state)
