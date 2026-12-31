"""採点結果を日本語で表示する。"""

from __future__ import annotations

import streamlit as st

AXIS_LABELS = {
    "structure": "構成",
    "specific": "具体性",
    "logic": "論理",
    "job_fit": "職種・志望合致",
    "credibility": "経歴との一致",
    "delivery": "伝え方",
}


def question_label(question_id: str) -> str:
    """q1 のような ID を「質問1」にする。"""
    return f"質問{str(question_id).removeprefix('q').removesuffix('-d')}"


def is_mock(result: dict) -> bool:
    """graph/coach.py の mock 採点が返した結果かどうか。"""
    return result.get("micro_feedback") == "mock"


def show_mock_notice() -> None:
    st.info("お試しモードのため、点数は固定の値です。")


def show_axis_scores(scores: dict) -> None:
    """6つの観点を、5点満点のバーで3列ずつ並べる。"""
    items = [(label, scores[key]) for key, label in AXIS_LABELS.items() if key in scores]
    for start in range(0, len(items), 3):
        for column, (label, value) in zip(st.columns(3), items[start:start + 3]):
            column.progress(min(max(value / 5, 0.0), 1.0), text=f"{label}　{value} / 5")


def show_score(result: dict) -> None:
    """1問分の総合点、講評、観点ごとの点数、根拠を表示する。"""
    st.metric("総合点", f"{result.get('overall', 0)} / 100")
    # mock の講評と根拠は決まった文なので出さない
    mock = is_mock(result)
    if not mock and result.get("micro_feedback"):
        st.write(result["micro_feedback"])
    show_axis_scores(result.get("scores") or {})
    evidence = [] if mock else result.get("evidence") or []
    if evidence:
        with st.expander("採点の根拠になった回答の部分"):
            for quote in evidence:
                st.write(f"「{quote}」")
