import streamlit as st
from ui.api_client import put_profile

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

st.title("プロフィール")
st.write("ここでプロフィールを入力します。")

mode = st.radio("練習するES",["志望動機", "エピソード"], horizontal=True)
with st.form(key="profile_form"):
    company = st.text_input("志望企業")
    job = st.text_input("志望職種")
    label = "志望動機" if mode == "志望動機" else "エピソード"
    es = st.text_area(label, height=200)
    weekly = st.number_input("週あたり使える時間(分)", min_value=0, value=30, step=30)
    interview = st.date_input("面接日(未定なら空でも可)", value=None)

    submit_button = st.form_submit_button("保存して練習に進む")

    if submit_button:
        if not company.strip():
            st.error("企業名が空です。")
        elif not job.strip():
            st.error("志望職種が空です。")
        elif not es.strip():
            st.error("ESが空です。")
        else:
            mode_key = "motivation" if mode == "志望動機" else "episode"
            body = {
                "company_name": company.strip(),
                "job_title": job.strip(),
                "mode": mode_key,
                # 選んだモードに合わせて motivation_text か episode_text に入れる
                f"{mode_key}_text": es.strip(),
                "weekly_minutes": int(weekly),
                "interview_date": interview.isoformat() if interview else None,
            }
            try:
                res = put_profile(body)
                st.session_state["profile_id"] = res["profile_id"]
                st.switch_page("pages/2_面接練習.py")
            except Exception as e:
                st.error(str(e))