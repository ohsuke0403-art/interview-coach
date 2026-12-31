from __future__ import annotations
import os
from pathlib import Path
from coach_scoring import calculate_overall_score
from graph.coach import coach_uses_mock
from schemas_coach import AxisScores
from scipy.stats import wilcoxon

ROOT = Path(__file__).parent

def load_fixture(name: str) -> str:
    path = ROOT /"eval_fixtures" / f"answer_{name}.txt"
    return path.read_text(encoding="utf-8").strip()

def prompt_text(version: str) -> str:
    base = "面接回答を6軸(各1~5の整数)で採点し、JSONだけを返してください。"
    if version == "B":
        return base + "各軸の根拠は回答からの引用だけ。引用できない主張は credibility を1にしてください。"
    return base

def mock_overall(version: str) -> int:
    """AとBで点をずらす。同じ点だと次の検定が落ちることがある"""
    return 72 if version == "A" else 58

def overall_for_prompt(user_answer: str, version: str) -> int:
    "1回答を1採点し、overallだけ返す"
    if version not in {"A", "B"}:
        raise ValueError("versionはAかB")
    if coach_uses_mock():
        return mock_overall(version)
    from graph.coach_llm import _client, _model_name
    from schemas_coach import ScoreRubricLLMOutput

    resp = _client().beta.chat.completions.parse(
        model=_model_name(),
        messages=[{
            "role": "user",
            "content": prompt_text(version) + "\n【回答】\n" + user_answer
        }],
        response_format=ScoreRubricLLMOutput,
    )
    parsed = resp.choices[0].message.parsed
    if parsed is None:
        raise ValueError("採点のバースに失敗")
    scores = AxisScores(
        structure=parsed.structure,
        specific=parsed.specific,
        logic=parsed.logic,
        job_fit=parsed.job_fit,
        credibility=parsed.credibility,
        delivery=parsed.delivery,
    )
    return calculate_overall_score(scores)

def collect_overalls(repeats: int = 5) -> tuple[list[int], list[int]]:
    """3ファイル×repeats回。それぞれAとBで採点したoverallを返す。"""
    names = ("strong", "mid", "weak")
    overalls_a: list[int] = []
    overalls_b: list[int] = []
    for name in names:
        answer = load_fixture(name)
        for _ in range(repeats):
            overalls_a.append(overall_for_prompt(answer, "A"))
            overalls_b.append(overall_for_prompt(answer, "B"))
    return overalls_a, overalls_b

def wilcoxon_pvalue(overall_a: list[int], overall_b: list[int]) -> float:
    """AとBを同じ順でペアにし、符号順位検定のp値を返す。"""
    if len(overall_a) != len(overall_b) or len(overall_a) < 1:
        raise ValueError("overall_aとoverall_bは同じ長さで、1個以上")
    result = wilcoxon(overall_a, overall_b)
    return float(result.pvalue)
