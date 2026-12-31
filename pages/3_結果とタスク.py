import streamlit as st
from ui.page_lang import disable_auto_translate
from ui.api_client import ApiError, post_complete, mark_task_done
from ui.interview_state import clear_interview_state
from ui.scores import is_mock, question_label, show_mock_notice, show_score
from ui.gate import require_passcode

st.set_page_config(
    page_title="結果とタスク",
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

def back_to_interview() -> None:
    """面接画面に戻るボタン。終わった面接の状態を消し、すぐ次の面接を始められるようにする。"""
    if st.button("面接画面に戻る"):
        if st.session_state.get("interview_finished"):
            clear_interview_state()
        st.switch_page("pages/2_面接練習.py")


disable_auto_translate()
require_passcode()
st.title("結果とタスク")

if not st.session_state.get("interview_finished"):
    st.warning("まだ面接が終わっていません。面接練習へ戻ってください。")
    back_to_interview()
    st.stop()

session_id = st.session_state.get("session_id")
if not st.session_state.get("completed_once"):
    if not session_id:
        st.warning("セッションが見つかりません。面接練習からやり直してください。")
        back_to_interview()
        st.stop()
    try:
        with st.spinner("結果とタスクを取得しています..."):
            res = post_complete(session_id)
    except ApiError as e:
        st.error(str(e))
        back_to_interview()
        st.stop()
    else:
        st.session_state["completed_once"] = True
        st.session_state["summary"] = res.get("summary") or {}
        st.session_state["tasks"] = res.get("tasks") or []
        st.session_state["results"] = res.get("results") or []
        st.session_state["question_ids"] = res.get("question_ids") or []

summary = st.session_state.get("summary") or {}
results = st.session_state.get("results") or []
question_ids = st.session_state.get("question_ids") or []

if results and is_mock(results[0]):
    show_mock_notice()

if "average" in summary:
    average = f"{summary['average']:.1f}".removesuffix(".0")
    st.metric("平均点", f"{average} / 100")

for question_id, result in zip(question_ids, results):
    with st.container(border=True):
        st.subheader(question_label(question_id))
        st.write(result.get("question", ""))
        if result.get("has_followup"):
            st.caption("本質問と深掘りの回答を合わせた採点です。")
        show_score(result)

st.subheader("次に取り組むタスク")
st.caption("終わったタスクにチェックを入れてください。")
tasks = st.session_state.get("tasks") or []
for t in tasks:
    task_id = t.get("task_id")
    task_label = f"{t.get('title')}（期限：{t.get('due_date')}）"
    if t.get("status") == "done":
        st.write("☑️ " + task_label)
        continue

    if st.checkbox(task_label, key=f"task_{task_id}"):
        mark_task_done(task_id)
        t["status"] = "done"
        st.rerun()

st.divider()
back_to_interview()
