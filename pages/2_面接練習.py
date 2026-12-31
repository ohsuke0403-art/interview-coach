import streamlit as st
from ui.page_lang import disable_auto_translate
from ui.api_client import ApiError, create_session, post_answer
from ui.interview_state import clear_interview_state
from ui.scores import is_mock, question_label, show_mock_notice, show_score
from ui.speech import (
    apply_mic_transcript,
    mic_bridge_input,
    interview_answer_layout_styles,
    mic_bridge_styles,
    mic_button,
    speak_button,
)
from ui.gate import require_passcode
st.set_page_config(
    page_title="面接練習",
    page_icon="🕴",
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

require_passcode()
# 本質問の数。深掘りは含めない
BASE_QUESTION_COUNT = 4

disable_auto_translate()

st.title("面接練習")

if not st.session_state.get("profile_id"):
    st.warning("先にプロフィールを保存してください。")
    st.stop()

if st.session_state.get("session_id") and st.session_state.get("interview_finished"):
    st.info("面接の採点が完了しています。")
elif st.button("面接を開始する"):
    if not st.session_state.get("session_id"):
        try:
            with st.spinner("セッションを開始しています..."):
                res = create_session({"profile_id": st.session_state["profile_id"]})
        except ApiError as e:
            st.error(str(e))
        else:
            clear_interview_state()
            st.session_state["session_id"] = res["session_id"]
            st.session_state["question_id"] = res["question_id"]
            st.session_state["question"] = res["question"]

if st.session_state.get("session_id") and not st.session_state.get("interview_finished"):
    qid = str(st.session_state["question_id"])
    question = st.session_state.get("question", "")
    # 深掘りで回答数が増えても、進捗は本質問の番号（q2 や q2-d なら 2）で数える
    number = int(qid.removesuffix("-d").removeprefix("q"))
    st.progress(min(number / BASE_QUESTION_COUNT, 1.0))
    if qid.endswith("-d"):
        st.subheader(f"{question_label(qid)}の深掘り")
        st.caption("深掘りに答えると、直前の回答と合わせて採点します。")
    else:
        st.subheader(question_label(qid))
    # 読み上げが使えない環境でも進められるよう、質問文を表示する
    st.info(question)
    mic_bridge_styles()
    interview_answer_layout_styles()
    apply_mic_transcript(qid)
    mic_bridge_input(qid)

    speak_button(question, remaining=max(BASE_QUESTION_COUNT - number, 0))
    answer = st.text_area("回答", height=200, key=f"answer_{qid}")
    mic_button(qid)
    st.caption(
        "マイクは「マイクで話す」で開始。話している途中も回答欄に文字が入ります。終わったら「話し終わる」を押してください。"
    )
    n = len(answer.strip())
    st.caption(f"回答は100文字以上で入力してください。({n}文字/100文字)")
    can_send = n >= 100
    if st.button("送信して採点", disabled=not can_send):
        try:
            with st.spinner("採点中..."):
                res = post_answer(
                    st.session_state["session_id"],
                    {
                        "question_id": st.session_state["question_id"],
                        "answer": answer,
                    },
                )
        except ApiError as e:
            st.error(str(e))
        else:
            # 深掘りが入るときは採点を後回しにするので、scores は空で返る
            st.session_state["last_scores"] = res.get("scores")
            st.session_state["last_question_id"] = qid
            if res.get("done"):
                st.session_state["interview_finished"] = True
            else:
                st.session_state["question_id"] = res["question_id"]
                st.session_state["question"] = res["question"]
            st.rerun()

if st.session_state.get("interview_finished"):
    st.success("面接が終わりました。結果とタスクへ進んでください。")
    if st.button("結果とタスクへ"):
        st.switch_page("pages/3_結果とタスク.py")

last_scores = st.session_state.get("last_scores")
if last_scores:
    last_qid = str(st.session_state.get("last_question_id") or "")
    st.subheader(f"{question_label(last_qid)}の採点結果" if last_qid else "採点結果")
    if last_qid.endswith("-d"):
        st.caption("本質問と深掘りの回答を合わせた採点です。")
    if is_mock(last_scores):
        show_mock_notice()
    with st.container(border=True):
        show_score(last_scores)

if st.button("面接をやり直す"):
    clear_interview_state()
    st.rerun()
