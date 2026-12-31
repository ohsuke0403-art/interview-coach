"""本質問4問と深掘りで進む面接セッション。外側で index を進め、本質問1問ごとに採点グラフを呼ぶ。"""

from __future__ import annotations

from datetime import date

from schemas_coach import Profile
from graph.coach import build_coach_graph
from graph.score_unit import history_text, unit_answer_text, unit_question_text
from graph.schedule import due_date
from graph.chain_questions import episode_fixed_turns, maybe_episode_deep_turn, motivation_fixed_turns, maybe_motivation_deep_turn  



# type → title。先に書いたものほど優先して並べる。
_TASK_TITLES: dict[str, str] = {
    "retry_question": "同じ問で再回答する",
    "outline_episode": "エピソードの数字を足す",
    "motivation_hook": "志望動機に企業名を入れ直す",
    "drill_short": "1分自己紹介（200字）",
    "reverse_question_prep": "逆質問を2本書く",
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

def _is_deep(row: dict) -> bool:
    """深掘りの質問・回答なら True。"""
    return str(row["question_id"]).endswith("-d")


def _turn(question: dict, answer: str) -> dict:
    """質問と回答を、graph/score_unit.py の採点単位で使える形にする。"""
    return {
        "question": question["text"],
        "answer": answer,
    }


def _units_before(session: dict, index: int) -> list[dict]:
    """index より前に終わったやり取りを、本質問ごとの採点単位にして返す。"""
    units: list[dict] = []
    for question, answer in zip(session["questions"][:index], session["answers"]):
        turn = _turn(question, answer["text"])
        if _is_deep(answer):
            units[-1]["deep"] = turn
        else:
            units.append({"base": turn, "deep": None})
    return units


def scored_answers(session: dict) -> list[dict]:
    """点数が付いた回答だけを返す。点数は本質問1問につき1つ。"""
    return [row for row in session["answers"] if row.get("result")]


def _maybe_deep_question(
    session: dict, question: dict, user_answer: str, history: str = ""
) -> dict | None:
    """本質問の回答に欠陥があれば、画面用の深掘り質問を返す。今の回答を保存する前に呼ぶ。"""
    profile = session["profile"]
    question_id = question["question_id"]
    prior = [row["text"] for row in session["answers"] if not _is_deep(row)]
    if profile.mode == "episode":
        deep = maybe_episode_deep_turn(
            question_id,
            profile.es_text,
            user_answer,
            prior,
            question["text"],
            history,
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
            history,
            company_name=profile.company_name,
            job_title=profile.job_title,
        )
    if not deep:
        return None
    return {
        "question_id": deep["question_id"],
        "text": deep["question"],
    }

def _score_unit(profile: Profile, unit: dict, history: str) -> dict:
    """本質問1問分（深掘りがあればそれも含む）を1回で採点する。"""
    state = {
        "status": "",
        "loop_count": 0,
        "max_loops": 3,
        "user_answer": unit_answer_text(unit),
        "question_text": unit_question_text(unit),
        "history_text": history,
        "es_text": profile.es_text,
        "company_name": profile.company_name,
        "job_title": profile.job_title,
    }
    return build_coach_graph().invoke(state)


def submit_answer(session: dict, user_answer: str) -> dict | None:
    """1問分の回答を受け取り、index を進める。100字未満は拒否。

    深掘りが出るときは採点を後回しにして None を返す。
    深掘りの回答が来たら本回答とまとめて採点し、結果は本回答の行に保存する。
    """
    if len(user_answer) < 100:
        raise ValueError("回答は100文字以上で入力してください")

    index = session["index"]
    question = session["questions"][index]
    profile = session["profile"]
    row = {"question_id": question["question_id"], "text": user_answer, "result": None}
    turn = _turn(question, user_answer)

    # LLM の呼び出しが失敗しても途中の状態が残らないよう、セッションは最後に更新する
    if _is_deep(question):
        base_row = session["answers"][index - 1]
        unit = {
            "base": _turn(session["questions"][index - 1], base_row["text"]),
            "deep": turn,
        }
        history = history_text(_units_before(session, index - 1))
        result = _score_unit(profile, unit, history)
        base_row["result"] = result
    else:
        history = history_text(_units_before(session, index))
        deep_question = _maybe_deep_question(session, question, user_answer, history)
        if deep_question is not None:
            result = None
            session["questions"].insert(index + 1, deep_question)
        else:
            result = _score_unit(profile, {"base": turn, "deep": None}, history)
            row["result"] = result

    session["answers"].append(row)
    session["index"] += 1
    return result


def _make_task(
    task_type: str,
    today: date,
    *,
    question_id: str | None = None,
) -> dict:
    """1件の宿題辞書を組み立てる。"""
    title = _TASK_TITLES[task_type]
    if task_type == "retry_question" and question_id:
        number = question_id.removeprefix("q").removesuffix("-d")
        title = f"質問{number} にもう一度回答する"
    task = {
        "type": task_type,
        "title": title,
        "due_date": due_date(task_type, today).isoformat(),
    }
    if question_id is not None:
        task["question_id"] = question_id
    return task


def _build_candidate_tasks(
    session: dict,
    today: date,
) -> list[dict]:
    """弱い軸とルールから宿題を3〜4件作り、優先度順に並べる。"""
    answers = scored_answers(session)
    types_added: set[str] = set()
    candidates: list[dict] = []

    # needs_human_review の問は最優先で再挑戦
    for answer in answers:
        if answer["result"].get("status") != "needs_human_review":
            continue
        qid = answer["question_id"]
        candidates.append(
            _make_task("retry_question", today, question_id=qid)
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
        candidates.append(_make_task("outline_episode", today))
        types_added.add("outline_episode")

    if min_fit <= min_cred and "motivation_hook" not in types_added:
        candidates.append(_make_task("motivation_hook", today))
        types_added.add("motivation_hook")

    # drill_short はいつも入れる
    if "drill_short" not in types_added:
        candidates.append(_make_task("drill_short", today))
        types_added.add("drill_short")

    # 3件未満ならルール上の type を足す（ダミー文字列は作らない）
    for task_type in _FILL_ORDER:
        if len(candidates) >= 3:
            break
        if task_type in types_added:
            continue
        candidates.append(_make_task(task_type, today))
        types_added.add(task_type)

    order = list(_TASK_TITLES)
    return sorted(candidates, key=lambda t: order.index(t["type"]))


def close_session(
    session: dict,
    today: date,
) -> tuple[dict, list[dict]]:
    """全回答の終了後に summary と tasks を返す。"""
    answers = scored_answers(session)
    overalls = [answer["result"]["draft_score"]["overall"] for answer in answers]
    axis_values = [answer["result"]["draft_score"]["scores"] for answer in answers]
    summary = {
        "overalls": overalls,
        "average": sum(overalls) / len(overalls),
        "axis_values": axis_values,
    }

    tasks = _build_candidate_tasks(session, today)
    return summary, tasks


def question_results(session: dict) -> list[dict]:
    """結果画面に出す、本質問ごとの質問文と採点を返す。"""
    texts = {q["question_id"]: q["text"] for q in session["questions"]}
    return [
        {
            **answer["result"]["draft_score"],
            "question": texts.get(answer["question_id"], ""),
            "has_followup": f"{answer['question_id']}-d" in texts,
        }
        for answer in scored_answers(session)
    ]
