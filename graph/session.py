"""本質問4問と深掘りで進む面接セッション。外側で index を進め、本質問1問ごとに採点グラフを呼ぶ。"""

from __future__ import annotations

from schemas_coach import Profile
from graph.coach import build_coach_graph, coach_uses_mock
from graph.score_unit import history_text, unit_answer_text, unit_question_text
from graph.chain_questions import episode_fixed_turns, maybe_episode_deep_turn, motivation_fixed_turns, maybe_motivation_deep_turn
from sub_item_scoring import parents_for_mode

# mock と、総評 LLM が失敗したときに使う固定タスク。上が優先。
_FALLBACK_TASKS = (
    "いちばん弱い子項目を1つ選び、同じ質問にもう一度答える",
    "回答に数字か具体的な行動を1つ足す",
    "1分で話せる自己紹介を200字で書く",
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


def _profile(session: dict) -> Profile:
    """セッションのプロフィールを Profile にする。"""
    profile = session["profile"]
    if isinstance(profile, Profile):
        return profile
    return Profile.model_validate(profile)


def scored_answers(session: dict) -> list[dict]:
    """点数が付いた回答だけを返す。点数は本質問1問につき1つ。"""
    return [row for row in session["answers"] if row.get("result")]


def scoring_units_ready(session: dict) -> list[str]:
    """採点できる本質問の ID を返す。深掘りの回答待ちは含めない。"""
    ready: list[str] = []
    questions = session["questions"]
    answers = session["answers"]
    for index, question in enumerate(questions):
        if str(question["question_id"]).endswith("-d"):
            continue
        if index >= len(answers):
            continue
        row = answers[index]
        if row.get("result") or row.get("scoring_status") in {"scored", "failed"}:
            continue
        next_is_deep = (
            index + 1 < len(questions)
            and str(questions[index + 1]["question_id"]).endswith("-d")
        )
        if next_is_deep and index + 1 >= len(answers):
            continue
        ready.append(question["question_id"])
    return ready


def scoring_failed_ids(session: dict) -> list[str]:
    """採点に失敗した本質問の ID を返す。"""
    return [
        row["question_id"]
        for row in session["answers"]
        if row.get("scoring_status") == "failed"
    ]


def scoring_unfinished(session: dict) -> bool:
    """まだ採点が終わっていない本質問があるか。"""
    if scoring_units_ready(session):
        return True
    return any(row.get("scoring_status") == "scoring" for row in session["answers"])


def _maybe_deep_question(
    session: dict, question: dict, user_answer: str, history: str = ""
) -> dict | None:
    """本質問の回答に欠陥があれば、画面用の深掘り質問を返す。今の回答を保存する前に呼ぶ。"""
    profile = _profile(session)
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
            industry_name=profile.industry_name,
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
            industry_name=profile.industry_name,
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
        "industry_name": profile.industry_name,
        "job_title": profile.job_title,
        "mode": profile.mode,
        "motivation_text": profile.motivation_text,
        "episode": {"es_text": profile.episode_text},
    }
    return build_coach_graph().invoke(state)


def _unit_for_base(session: dict, base_index: int) -> tuple[dict, str]:
    """本質問1問分の採点単位と、それより前のやり取りを返す。"""
    base_question = session["questions"][base_index]
    base_answer = session["answers"][base_index]
    unit = {"base": _turn(base_question, base_answer["text"]), "deep": None}
    next_index = base_index + 1
    if (
        next_index < len(session["questions"])
        and str(session["questions"][next_index]["question_id"]).endswith("-d")
        and next_index < len(session["answers"])
    ):
        unit["deep"] = _turn(
            session["questions"][next_index],
            session["answers"][next_index]["text"],
        )
    return unit, history_text(_units_before(session, base_index))


def score_ready_units(session: dict) -> list[str]:
    """採点できる本質問を採点し、結果は本回答の行に保存する。"""
    profile = _profile(session)
    scored_ids: list[str] = []
    for question_id in scoring_units_ready(session):
        base_index = next(
            index
            for index, question in enumerate(session["questions"])
            if question["question_id"] == question_id
        )
        row = session["answers"][base_index]
        row["scoring_status"] = "scoring"
        unit, history = _unit_for_base(session, base_index)
        try:
            result = _score_unit(profile, unit, history)
        except Exception as exc:
            row["scoring_status"] = "failed"
            row["scoring_error"] = str(exc)
            continue
        row["result"] = result
        row["scoring_status"] = "scored"
        row["prompt_version"] = "sub_item_v1"
        row["model_id"] = result.get("model_id", "mock")
        row["loop_count"] = result.get("loop_count", 0)
        scored_ids.append(question_id)
    return scored_ids


def submit_answer(session: dict, user_answer: str) -> None:
    """1問分の回答を受け取り、index を進める。100字未満は拒否。

    採点はここでは行わない。深掘りが出るときは次の質問だけを足す。
    """
    if len(user_answer) < 100:
        raise ValueError("回答は100文字以上で入力してください")

    index = session["index"]
    question = session["questions"][index]
    row = {
        "question_id": question["question_id"],
        "text": user_answer,
        "result": None,
        "scoring_status": "waiting_deep" if not _is_deep(question) else None,
    }

    # 深掘りの判定が失敗しても、途中の状態が残らないよう判定してから保存する
    if not _is_deep(question):
        history = history_text(_units_before(session, index))
        deep_question = _maybe_deep_question(session, question, user_answer, history)
        if deep_question is not None:
            session["questions"].insert(index + 1, deep_question)
        else:
            row["scoring_status"] = "pending"
    else:
        session["answers"][index - 1]["scoring_status"] = "pending"

    session["answers"].append(row)
    session["index"] += 1


def _task_dicts(titles: list[str] | tuple[str, ...]) -> list[dict]:
    """優先度順のタスク文を、保存用の辞書にする。"""
    return [{"title": title} for title in titles]


def close_session(session: dict) -> tuple[dict, list[dict]]:
    """全回答の終了後に summary と tasks を返す。"""
    answers = scored_answers(session)
    profile = _profile(session)
    overalls = [answer["result"]["draft_score"]["overall"] for answer in answers]
    parent_values = [answer["result"]["draft_score"]["parent_scores"] for answer in answers]
    # 親項目ごとに4問分を足すと、30点・30点・40点満点の合計になる
    parent_totals = {
        parent: sum(row[parent] for row in parent_values)
        for parent in parents_for_mode(profile.mode)
    }
    review, titles = _overall_review_and_tasks(profile.mode, answers, parent_totals)
    summary = {
        "overalls": overalls,
        "average": sum(parent_totals.values()),
        "parent_totals": parent_totals,
        "parent_values": parent_values,
        "review": review,
    }
    return summary, _task_dicts(titles)


def _overall_review_and_tasks(
    mode: str, answers: list[dict], parent_totals: dict[str, float]
) -> tuple[str, list[str]]:
    """各問の点と講評から、総評と優先度順のタスク3件を返す。"""
    fallback_review = "お試しモードのため、総評は固定の文です。各問の子項目を見て、弱いところから直してください。"
    if coach_uses_mock():
        return fallback_review, list(_FALLBACK_TASKS)
    from graph.coach_llm import llm_overall_review

    results = [answer["result"]["draft_score"] for answer in answers]
    try:
        review, tasks, _model = llm_overall_review(mode, results, parent_totals)
    except Exception:
        return "総評を作れませんでした。各問の講評と子項目を確認してください。", list(_FALLBACK_TASKS)
    if not review:
        review = "総評を作れませんでした。各問の講評と子項目を確認してください。"
    return review, tasks


def question_results(session: dict) -> list[dict]:
    """結果画面に出す、本質問ごとの質問文と採点を返す。"""
    texts = {q["question_id"]: q["text"] for q in session["questions"]}
    return [
        {
            **answer["result"]["draft_score"],
            "question": texts.get(answer["question_id"], ""),
            "has_followup": f"{answer['question_id']}-d" in texts,
            "answer": answer.get("text", ""),
        }
        for answer in scored_answers(session)
    ]
