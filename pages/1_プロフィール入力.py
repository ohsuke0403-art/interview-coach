import streamlit as st
from ui.page_lang import disable_auto_translate
from ui.api_client import put_profile
from ui.gate import require_passcode
from ui.interview_state import clear_interview_state

st.set_page_config(
    page_title="プロフィール入力",
    page_icon="💼",
    layout="centered",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    [data-testid="stSidebar"] {display: none;}
    [data-testid="collapsedControl"] {display: none;}
    section.main > div {max-width: 100%;}
    </style>
    """,
    unsafe_allow_html=True,
)

disable_auto_translate()
require_passcode()
st.title("プロフィール")
st.write("ここでプロフィールを入力します。")

mode = st.radio("練習するES",["志望動機", "エピソード"], horizontal=True)
with st.form(key="profile_form"):
    industry = st.text_input("志望業界")
    job = st.text_input("志望職種")
    label = "志望動機" if mode == "志望動機" else "エピソード"
    es = st.text_area(label, height=200)

    submit_button = st.form_submit_button("保存して練習に進む")

    if submit_button:
        if not industry.strip():
            st.error("志望業界が空です。")
        elif not job.strip():
            st.error("志望職種が空です。")
        elif not es.strip():
            st.error("ESが空です。")
        else:
            mode_key = "motivation" if mode == "志望動機" else "episode"
            body = {
                "industry_name": industry.strip(),
                "job_title": job.strip(),
                "mode": mode_key,
                # 選んだモードに合わせて motivation_text か episode_text に入れる
                f"{mode_key}_text": es.strip(),
            }
            try:
                res = put_profile(body)
                st.session_state["profile_id"] = res["profile_id"]
                # 新しいプロフィールでは、前の面接を続けない
                clear_interview_state()
                st.switch_page("pages/2_面接練習.py")
            except Exception as e:
                st.error(str(e))