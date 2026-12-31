"""LangGraph コーチグラフ（10/2: CoachState + passthrough_init のみ）。"""

from __future__ import annotations

from typing import Any, TypedDict
from langgraph.graph import END, START, StateGraph
from typing_extensions import NotRequired
from schemas_coach import AxisScores, AnswerScore
from coach_scoring import calculate_overall_score
from graph.verify import check_evidence_in_answer, check_episode_id
from providers import scoring_provider



_BLOCKING_RISK_FLAGS = frozenset({
    "quote_mismatch",
    "episode_unknown",
    "motivation_drift",
    "unsupported_claim",
})


class CoachState(TypedDict):
    status: str
    questions: NotRequired[list[Any]]
    current_q_index: NotRequired[int]
    user_answer: NotRequired[str]
    claims: NotRequired[list[Any]]
    draft_score: NotRequired[Any]
    loop_count: NotRequired[int]
    max_loops: NotRequired[int]
    verification: NotRequired[Any]
    risk_flags: NotRequired[list[str]]
    motivation_text: NotRequired[str]
    episode: NotRequired[Any]
    question_text: NotRequired[str]
    es_text: NotRequired[str]
    company_name: NotRequired[str]
    job_title: NotRequired[str]
    history_text: NotRequired[str]
    model_id: NotRequired[str]


def coach_uses_mock() -> bool:
    """Gemini も OpenAI も無い、または FORCE_MOCK のとき mock 採点にする。"""
    return scoring_provider() == "mock"

def mock_decompose_claims(state: CoachState) -> dict:
    return {"claims": [{"text": "固定の主張1件", "episode_id": "ep1"}]}

def decompose_claims(state: CoachState) -> dict:
    if coach_uses_mock():
        return mock_decompose_claims(state)
    try:
        from graph.coach_llm import llm_decompose_claims
        episode = dict(state.get("episode") or {})
        if state.get("es_text"):
            episode["es_text"] = state["es_text"]
        out, model = llm_decompose_claims(state.get("user_answer") or "", episode)
        return {"claims": [c.model_dump() for c in out.claims], "model_id": model}
    except Exception:
        return mock_decompose_claims(state)



def passthrough_init(state: CoachState) -> dict:
    """グラフ起動時にセッションを running にする。"""
    _ = state
    return {"status": "running"}

def mock_score_rubric(state: CoachState) -> dict:
    scores = AxisScores(
        structure=3,
        specific=4,
        logic=3,
        job_fit=4,
        credibility=3,
        delivery=3,
    )
    overall = calculate_overall_score(scores)
    """テスト用: 存在しないテキストXYZ を返すか、メンバー10人の勉強会を月2回開催しました。を返す。"""
    evidence = ["存在しないテキストXYZ"]
    if not state.get("force_unsupported_claim"):
        evidence = ["メンバー10人の勉強会を月2回開催しました。"]

    draft = AnswerScore(
        scores=scores,
        overall=overall,
        evidence=evidence,
        risk_flags=[],
        micro_feedback="mock",
    )
    return {"draft_score": draft.model_dump()}

def score_rubric(state: CoachState) -> dict:
    if coach_uses_mock():
        out = mock_score_rubric(state)
        out["model_id"] = "mock"
        return out
    from graph.coach_llm import llm_score_rubric
    episode = state.get("episode") or {}
    episode_text = episode.get("es_text") or "" if isinstance(episode, dict) else ""
    parsed, model = llm_score_rubric(
        state.get("user_answer") or "",
        state.get("motivation_text") or "",
        state.get("question_text") or "",
        episode_text,
        state.get("history_text") or "",
        state.get("es_text") or "",
        company_name=state.get("company_name") or "",
        job_title=state.get("job_title") or "",
    )
    scores = AxisScores(
        structure=parsed.structure,
        specific=parsed.specific,
        logic=parsed.logic,
        job_fit=parsed.job_fit,
        credibility=parsed.credibility,
        delivery=parsed.delivery,
    )
    overall = calculate_overall_score(scores)
    draft = AnswerScore(
        scores=scores,
        overall=overall,
        evidence=parsed.evidence,
        risk_flags=[],
        micro_feedback=parsed.micro_feedback,
    )
    return {"draft_score": draft.model_dump(), "model_id": model}

def verify_deterministic(state: CoachState) -> dict:
    flags: list[str] = list(state.get("risk_flags") or [])
    verification: dict[str, str] = {}

    draft = state.get("draft_score") or {}
    evidence = draft.get("evidence") or []
    user_answer = state.get("user_answer") or ""

    if not check_evidence_in_answer(evidence, user_answer):
        flags.append("quote_mismatch")
        verification["evidence"] = "引用が回答に含まれません。"
    return {"verification": verification, "risk_flags": flags}

def verify_judge(state: CoachState) -> dict:
    flags = list(state.get("risk_flags") or [])
    if state.get("force_unsupported_claim"):
        if "unsupported_claim" not in flags:
            flags.append("unsupported_claim")
        return {"risk_flags": flags}
    if coach_uses_mock():
        return {"risk_flags": flags}
    try:
        from graph.coach_llm import llm_verify_judge
        verdict, _model = llm_verify_judge(
            state.get("user_answer") or "",
            state.get("claims") or [],
            state.get("draft_score") or {},
            state.get("history_text") or "",
            state.get("es_text") or "",
            # 志望先は渡さない。合っていない回答まで矛盾と判定され、再採点が繰り返されるため
        )
        if verdict.unsupported_claim:
            flags.append("unsupported_claim")
        if verdict.contradiction and "motivation_drift" not in flags:
            flags.append("motivation_drift")
    except Exception:
        pass
    return {"risk_flags": flags} 

def should_pass(state: CoachState) -> bool:
    "重大なrisk_flagsが無ければTrue。"
    flags = state.get("risk_flags", [])
    return not any(flag in _BLOCKING_RISK_FLAGS for flag in flags)

def route_after_verify(state: CoachState) -> str:
    """条件エッジの分岐キーを返す（state は変更しない）。"""
    if should_pass(state):
        return "pass"
    loop_count = state.get("loop_count") or 0
    max_loops = state.get("max_loops") or 3
    if loop_count >= max_loops:
        return "human_review"
    return "retry"

def increment_loop_count(state: CoachState) -> dict:
    """検証 fail で再採点に戻る直前に loop_count を +1 する。"""
    loop_count = state.get("loop_count") or 0
    return {"loop_count": loop_count + 1}

def prepare_end(state: CoachState) -> dict:
    """pass 後の終了準備"""
    return {"status": "question_completed"}

def prepare_human_review(state: CoachState) -> dict:
    """ループ上限超過: 人間レビュー待ち（draft_score は state に残る）。"""
    _ = state
    return {"status": "needs_human_review"}

def build_coach_graph():
    builder = StateGraph(CoachState)
    builder.add_node("passthrough_init", passthrough_init)
    builder.add_node("decompose_claims", decompose_claims)
    builder.add_node("score_rubric", score_rubric)
    builder.add_node("verify_deterministic", verify_deterministic)
    builder.add_node("verify_judge", verify_judge)
    builder.add_node("prepare_end", prepare_end)
    builder.add_node("increment_loop_count", increment_loop_count)
    builder.add_node("prepare_human_review", prepare_human_review)
    builder.add_edge(START, "passthrough_init")
    builder.add_edge("passthrough_init", "decompose_claims")
    builder.add_edge("decompose_claims", "score_rubric")
    builder.add_edge("score_rubric", "verify_deterministic")
    builder.add_edge("verify_deterministic", "verify_judge")

    builder.add_conditional_edges(
        "verify_judge",
        route_after_verify,
        {
            "pass": "prepare_end",
            "retry": "increment_loop_count",
            "human_review": "prepare_human_review",
        },
    )
    builder.add_edge("increment_loop_count", "score_rubric")
    builder.add_edge("prepare_end", END)
    builder.add_edge("prepare_human_review", END)
    return builder.compile()


if __name__ == "__main__":
    graph = build_coach_graph()
    initial: CoachState = {
        "status": "",
        "loop_count": 0,
        "max_loops": 3,
        "user_answer": "ユーザーの回答",
        "motivation_text": "フィクスチャ",
        "episode": {"id": "ep1", "title": "サークル代表"},
    }
    print(graph.invoke(initial))