"""採点結果を日本語で表示する。"""

from __future__ import annotations

import streamlit as st

from sub_item_scoring import PARENT_MAX_POINTS

PARENT_LABELS = {
    "response": "受け答え",
    "logic": "論理的思考力",
    "continuity": "継続性",
    "reproducibility": "再現性",
}

SUB_ITEM_LABELS = {
    "intent": "意図理解",
    "adaptive": "臨機応変",
    "contradiction": "矛盾がない",
    "sequence": "順を追った説明",
    "clarity_order": "わかりやすい順番",
    "motivation_link": "志望動機",
    "reason_to_continue": "志望理由",
    "initiative": "熱意・積極性",
    "action": "行動の特定",
    "change": "結果の変化",
    "transfer": "転用の条件",
}


def question_label(question_id: str) -> str:
    """q1 のような ID を「質問1」にする。"""
    return f"質問{str(question_id).removeprefix('q').removesuffix('-d')}"


def is_mock(result: dict) -> bool:
    """graph/coach.py の mock 採点が返した結果かどうか。"""
    return result.get("micro_feedback") == "mock"


def show_mock_notice() -> None:
    st.info("お試しモードのため、点数は固定の値です。")


_MARKS = {1: "×", 2: "△", 3: "○"}


def sub_item_mark(score: int) -> str:
    """子項目の点（1〜3）を ×・△・○ にする。"""
    return _MARKS.get(score, "")


def _format_points(value: float) -> str:
    """点を、整数なら小数なし、そうでなければ小数1桁で書く。"""
    return f"{value:.1f}".removesuffix(".0")


def _show_points(points: dict, maxima: dict) -> None:
    """親項目を、満点つきのバーで並べる。"""
    items = [
        (PARENT_LABELS[key], float(points[key]), maxima[key])
        for key in PARENT_LABELS
        if key in points
    ]
    if not items:
        return
    columns = st.columns(len(items))
    for column, (label, value, maximum) in zip(columns, items):
        column.metric(label, f"{_format_points(value)} / {_format_points(maximum)}")
        column.progress(min(max(value / maximum, 0.0), 1.0))


def show_parent_scores(parent_scores: dict) -> None:
    """1問分の親項目を並べる。"""
    _show_points(parent_scores, PARENT_MAX_POINTS)


def show_parent_totals(parent_totals: dict) -> None:
    """4問分を足した親項目の合計を並べる。"""
    _show_points(parent_totals, {key: value * 4 for key, value in PARENT_MAX_POINTS.items()})


def show_sub_item_scores(result: dict) -> None:
    """子項目の点と助言を並べる。"""
    scores = result.get("sub_item_scores") or {}
    advice = result.get("sub_item_advice") or {}
    mock = is_mock(result)
    for key, label in SUB_ITEM_LABELS.items():
        if key not in scores:
            continue
        st.write(f"**{label}**　{sub_item_mark(scores[key])}")
        note = "" if mock else str(advice.get(key) or "").strip()
        if note:
            st.caption(note)


def show_question_result(result: dict) -> None:
    """1問分の親項目、講評、子項目、助言を表示する。"""
    st.metric("この質問の点", f"{_format_points(float(result.get('overall') or 0))} / 25")
    show_parent_scores(result.get("parent_scores") or {})
    mock = is_mock(result)
    if not mock and result.get("micro_feedback"):
        st.write(result["micro_feedback"])
    show_sub_item_scores(result)
    evidence = [] if mock else result.get("evidence") or []
    if evidence:
        with st.expander("採点の根拠になった回答の部分"):
            for quote in evidence:
                st.write(f"「{quote}」")
