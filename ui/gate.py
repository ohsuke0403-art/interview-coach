"""公開URLの入り口で合言葉を確かめる。"""

from __future__ import annotations
import hmac
import os
import time
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

#画面側はapp.pyを通らないので、ここで環境変数を読み込む。
load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def passcode() -> bool:
    """設定された合言葉を返す。空なら合言葉なしで使える"""
    return (os.getenv("COACH_PASSCODE") or "").strip()

def is_correct(entered: str) -> bool:
    """入力が合言葉と一致するかを返す。"""
    expected = passcode()
    if not expected:
        return False
    return hmac.compare_digest(entered.strip().encode(), expected.encode())

def require_passcode() -> None:
    """合言葉が合うまで入力欄だけを出し、この先の画面を止める。"""
    if not passcode() or st.session_state.get("unlocked"):
        return
    st.title("面接コーチ")
    with st.form("gate"):
        entered = st.text_input("合言葉", type="password")
        submitted = st.form_submit_button("入る")
    if submitted:
        if is_correct(entered):
            st.session_state["unlocked"] = True
            st.rerun()
        st.error("合言葉が間違っています。")
    st.stop()
