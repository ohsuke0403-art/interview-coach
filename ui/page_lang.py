"""ブラウザの自動翻訳で、画面の日本語が書き換えられないようにする。"""

import streamlit as st


def disable_auto_translate() -> None:
    """ページを日本語として示し、自動翻訳の対象から外す。各ページの先頭で呼ぶ。

    Streamlit はページを英語（lang="en"）として配信するため、
    自動翻訳が有効だと「志望企業」が「競争企業」のように変わることがある。
    """
    st.html(
        """
        <style>
        /* 設定用の要素なので、画面に余白を作らない */
        div[data-testid="stElementContainer"]:has(#page-lang) { display: none; }
        </style>
        <div id="page-lang"></div>
        <script>
          (() => {
            const root = document.documentElement;
            root.lang = "ja";
            root.setAttribute("translate", "no");
            root.classList.add("notranslate");
            if (!document.querySelector('meta[name="google"]')) {
              const meta = document.createElement("meta");
              meta.name = "google";
              meta.content = "notranslate";
              document.head.appendChild(meta);
            }
          })();
        </script>
        """,
        unsafe_allow_javascript=True,
    )
