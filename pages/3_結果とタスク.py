import streamlit as st
from ui.api_client import ApiError, post_complete, mark_task_done
import pandas as pd


st.set_page_config(
    page_title="結果とタスク",
    page_icon="💼",
    layout="wide",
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

st.title("結果とタスク")
st.write("ここで結果とタスクが表示されます。")

if not st.session_state.get("interview_finished"):
    st.warning("まだ面接が終わっていません。面接練習へ戻ってください。")
    st.stop()

session_id = st.session_state.get("session_id")
if not st.session_state.get("completed_once"):
    if not session_id:
        st.warning("セッションが見つかりません。面接練習からやり直してください。")
        st.stop()
    try:
        with st.spinner("結果とタスクを取得しています..."):
            res = post_complete(session_id)
    except ApiError as e:
        st.error(str(e))
        st.stop()
    else:
        st.session_state["completed_once"] = True
        st.session_state["summary"] = res.get("summary")
        st.session_state["tasks"] = res.get("tasks")
        axis_values = res.get("axis_values") or []
        st.session_state["axis_values"] = axis_values
        st.session_state["question_ids"] = res.get("question_ids") or [
            f"q{i}" for i in range(1, len(axis_values) + 1)
        ]

AXIS_LABELS = {
    "structure": "構成",
    "specific": "具体性",
    "logic": "論理",
    "job_fit": "職種・志望合致",
    "credibility": "経歴との一致",
    "delivery": "伝え方",
}

axis_values = st.session_state.get("axis_values") or []
question_ids = st.session_state.get("question_ids") or [
    f"q{i}" for i in range(1, len(axis_values) + 1)
]
for question_id, axis_value in zip(question_ids, axis_values):
    if isinstance(axis_value, dict):
        st.subheader(f"質問 {question_id}")
        chart_data = pd.Series(
            {AXIS_LABELS[k]: axis_value[k] for k in AXIS_LABELS if k in axis_value}
        )
        st.bar_chart(chart_data)
    else:
        st.write(f"質問 {question_id}: 採点結果がありません。")

summary = st.session_state.get("summary")
if isinstance(summary, dict):
    st.write(summary.get("coach_comment")or summary)
else:
    st.write(summary)


tasks = st.session_state.get("tasks") or []
for t in tasks:
    task_id = t.get("task_id")
    title = t.get("title")
    estimated_minutes = t.get("estimated_minutes")
    due_date = t.get("due_date")
    status = t.get("status")
    task_label = f"{title}(期限：{due_date})"
    if status == "done":
        st.write("☑️" + task_label)
        continue

    if st.checkbox(task_label, key=f"task_{task_id}"):
        mark_task_done(task_id)
        t["status"] = "done"
        st.rerun()

st.dataframe(tasks, use_container_width=True)