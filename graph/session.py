"""本質問4問と深掘りで進む面接セッション。外側で index を進め、1問ごとに採点グラフを呼ぶ。"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from schemas_coach import Profile
from graph.coach import build_coach_graph
from graph.schedule import due_date
from graph.chain_questions import episode_fixed_turns, maybe_episode_deep_turn, motivation_fixed_turns, maybe_motivation_deep_turn  



# type → (title, priority, estimated_minutes)。priority は小さいほど優先。
_TASK_DEFS: dict[str, tuple[str, int, int]] = {
    "retry_question": ("同じ問で再回答する", 1, 40),
    "outline_episode": ("エピソードの数字を足す", 2, 40),
    "motivation_hook": ("志望動機に企業名を入れ直す", 3, 30),
    "drill_short": ("1分自己紹介（200字）", 4, 20),
    "reverse_question_prep": ("逆質問を2本書く", 5, 30),
}

# 3件未満のとき、この順で足りない type を足す
_FILL_ORDER = (
    "outline_episode",
    "motivation_hook",
    "drill_short",
    "reverse_question_prep",
)


def start_session(profile: Profile) -> dict:
    """選んだモードの本質問4問で、セッションを始める。"""
    if profile.mode == "episode":
        turns = episode_fixed_turns(profile.es_text)
    elif profile.mode == "motivation":
        turns = motivation_fixed_turns(profile.es_text)
    else:
        raise ValueError("modeが不明です")
    return {
        "profile": profile,
        "questions": [
            {"question_id": turn["question_id"], "text": turn["question"]}
            for turn in turns
        ],
        "index": 0,
        "answers": [],
    }

def _maybe_deep_question(session: dict, question: dict, user_answer: str) -> dict | None:
    """本質問の回答に欠陥があれば、画面用の深掘り質問を返す。"""
    profile = session["profile"]
    question_id = question["question_id"]
    prior = [
        row["text"]
        for row in session["answers"]
        if not str(row["question_id"]).endswith("-d")
    ]
    if profile.mode == "episode":
        deep = maybe_episode_deep_turn(
            question_id,
            profile.es_text,
            user_answer,
            prior,
            question["text"],
            company_name=profile.company_name,
            job_title=profile.job_title,
        )
    else:
        deep = maybe_motivation_deep_turn(
            question_id,
            profile.es_text,
            user_answer,
            prior,
            question["text"],
            company_name=profile.company_name,
            job_title=profile.job_title,
        )
    if not deep:
        return None
    return {
        "question_id": deep["question_id"],
        "text": deep["question"],
    }

def submit_answer(session: dict, user_answer: str) -> dict:
    """1問分の回答を採点し、必要なら深掘りを差し込んで index を進める。100字未満は拒否。"""
    if len(user_answer) < 100:
        raise ValueError("回答は100文字以上で入力してください")

    question = session["questions"][session["index"]]
    profile = session["profile"]
    state = {
        "status": "",
        "loop_count": 0,
        "max_loops": 3,
        "user_answer": user_answer,
        "question_text": question["text"],
        "es_text": profile.es_text,
        "company_name": profile.company_name,
        "job_title": profile.job_title,
    }
    result = build_coach_graph().invoke(state)
    session["answers"].append(
        {
            "question_id": question["question_id"],
            "text": user_answer,
            "result": result,
        }
    )
    deep_question = _maybe_deep_question(session, question, user_answer)
    if deep_question is not None:
        session["questions"].insert(session["index"] + 1, deep_question)
    session["index"] += 1
    return result


def trim_tasks(tasks: list[dict], weekly_minutes: int) -> list[dict]:
    """優先度順に残し、週の分数を超える分は3件確保後に捨てる。最大5件。"""
    ranked = sorted(tasks, key=lambda t: t["priority"])
    kept: list[dict] = []
    used = 0
    for task in ranked:
        minutes = task["estimated_minutes"]
        if used + minutes > weekly_minutes and len(kept) >= 3:
            continue
        if len(kept) >= 5:
            break
        kept.append(task)
        used += minutes
    return kept


def _make_task(
    task_type: str,
    today: date,
    interview: date | None,
    *,
    question_id: str | None = None,
) -> dict:
    """1件の宿題辞書を組み立てる。"""
    title, priority, estimated_minutes = _TASK_DEFS[task_type]
    if task_type == "retry_question" and question_id:
        title = f"{question_id} を同じ問で再回答する"
    task = {
        "type": task_type,
        "title": title,
        "priority": priority,
        "estimated_minutes": estimated_minutes,
        "due_date": due_date(task_type, today, interview).isoformat(),
    }
    if question_id is not None:
        task["question_id"] = question_id
    return task


def _build_candidate_tasks(
    session: dict,
    profile: Profile,
    today: date,
) -> list[dict]:
    """弱い軸とルールから宿題候補を最大5件まで作る。"""
    interview: date | None = None
    if profile.interview_date:
        interview = date.fromisoformat(profile.interview_date)

    answers = session["answers"]
    types_added: set[str] = set()
    candidates: list[dict] = []

    # needs_human_review の問は最優先で再挑戦
    for answer in answers:
        if answer["result"].get("status") != "needs_human_review":
            continue
        qid = answer["question_id"]
        candidates.append(
            _make_task("retry_question", today, interview, question_id=qid)
        )
        types_added.add("retry_question")
        break

    # 全回答の軸スコアを見て、弱い軸から宿題を決める
    creds = [
        a["result"]["draft_score"]["scores"]["credibility"] for a in answers
    ]
    fits = [a["result"]["draft_score"]["scores"]["job_fit"] for a in answers]
    min_cred = min(creds)
    min_fit = min(fits)

    if min_cred <= min_fit and "outline_episode" not in types_added:
        candidates.append(_make_task("outline_episode", today, interview))
        types_added.add("outline_episode")

    if min_fit <= min_cred and "motivation_hook" not in types_added:
        candidates.append(_make_task("motivation_hook", today, interview))
        types_added.add("motivation_hook")

    # drill_short はいつも入れる
    if "drill_short" not in types_added:
        candidates.append(_make_task("drill_short", today, interview))
        types_added.add("drill_short")

    # 3件未満ならルール上の type を足す（ダミー文字列は作らない）
    for task_type in _FILL_ORDER:
        if len(candidates) >= 3:
            break
        if task_type in types_added:
            continue
        candidates.append(_make_task(task_type, today, interview))
        types_added.add(task_type)

    # 週キャパ削減のテスト用に、まだ空いている type で最大5件まで埋める
    for task_type in _FILL_ORDER:
        if len(candidates) >= 5:
            break
        if task_type in types_added:
            continue
        candidates.append(_make_task(task_type, today, interview))
        types_added.add(task_type)

    return candidates

def close_session(
    session: dict,
    profile: Profile,
    today: date,
) -> tuple[dict, list[dict]]:
    """全回答の終了後に summary と週キャパ内の tasks を返す。"""
    overalls = [
        answer["result"]["draft_score"]["overall"]
        for answer in session["answers"]
    ]
    axis_values = [
        answer["result"]["draft_score"]["scores"]
        for answer in session["answers"]
    ]
    summary = {
        "overalls": overalls,
        "average": sum(overalls) / len(overalls),
        "axis_values": axis_values,
    }

    candidates = _build_candidate_tasks(session, profile, today)
    tasks = trim_tasks(candidates, profile.weekly_minutes)

    return summary, tasks
