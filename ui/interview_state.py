"""面接画面と結果画面で共有する状態の操作。"""

import streamlit as st


def clear_interview_state() -> None:
    """前の面接の進み具合と、結果画面が保持している結果を消す。"""
    for key in (
        "session_id",
        "question_id",
        "question",
        "interview_finished",
        "sending",
        # pages/3_結果とタスク.py が保存するキー
        "completed_once",
        "summary",
        "tasks",
        "results",
        "question_ids",
    ):
        st.session_state.pop(key, None)


def show_back_to_profile() -> None:
    """業界や ES を変えるとき、プロフィール入力へ戻る。"""
    if st.button("プロフィールの設定に戻る"):
        clear_interview_state()
        st.switch_page("pages/1_プロフィール入力.py")
