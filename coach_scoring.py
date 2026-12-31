"""6 軸スコアから overall（0〜100）を Python のみで計算する。"""

from __future__ import annotations

from schemas_coach import AxisScores

# 要件 §4.4（重みの和は 1.0）
AXIS_WEIGHTS = {
    "structure": 0.15,
    "specific": 0.20,
    "logic": 0.15,
    "job_fit": 0.20,
    "credibility": 0.20,
    "delivery": 0.10,
}


def calculate_overall_score(scores: AxisScores) -> int:
    """各軸 1〜5 の加重平均に 20 を掛け、整数の overall を返す。"""
    weighted = (
        scores.structure * AXIS_WEIGHTS["structure"]
        + scores.specific * AXIS_WEIGHTS["specific"]
        + scores.logic * AXIS_WEIGHTS["logic"]
        + scores.job_fit * AXIS_WEIGHTS["job_fit"]
        + scores.credibility * AXIS_WEIGHTS["credibility"]
        + scores.delivery * AXIS_WEIGHTS["delivery"]
    )
    return int(round(weighted * 20))
