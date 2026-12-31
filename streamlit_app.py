import streamlit as st
from ui.page_lang import disable_auto_translate
from ui.gate import require_passcode

st.set_page_config(
    page_title="面接エージェント",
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

st.title("面接エージェント")
st.write("志望動機とガクチカを登録して、本質問4問と必要な深掘りをテキストで練習します")
st.write(
    "採点は回答のあと裏で進み、面接が終わってから親項目と子項目の結果をまとめて見ます。深掘りが出たときは、深掘りの回答と合わせて採点します。\n\n"
    f"\n最後に、次にやることを優先度順で3件出します。"
)

if st.button("プロフィールへ"):
    try:
        st.switch_page("pages/1_プロフィール入力.py")
    except Exception as e:
        st.info("左のサイドバーから")


if "profile_id" not in st.session_state:
    st.session_state["profile_id"] = None
if "session_id" not in st.session_state:
    st.session_state["session_id"] = None



