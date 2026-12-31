"""ブラウザの音声合成。サーバには音声を送らない。"""
from __future__ import annotations

import json
import streamlit as st
import streamlit.components.v1 as components

# マイク結果を受け取る隠し text_input のラベル（画面には出さない）
MIC_BRIDGE_LABEL = "__mic_bridge__"


def speak_button(text: str) -> None:
    """読み上げボタンを出す（質問文はページ側で出す）。

    読み上げは iframe 内で動かす。マイクは親ページが必要なため st.html のまま。
    """
    payload = json.dumps(text or "", ensure_ascii=False)
    components.html(
        f"""
        <div id="interview-speak-wrap" style="margin:0;padding:0;">
        <button id="speak" type="button" style="font-size:16px;padding:6px 12px;margin:0;">
          質問を読み上げる
        </button>
        </div>
        <script>
          (() => {{
            const text = {payload};
            const btn = document.getElementById("speak");
            const runSpeak = () => {{
              if (!text.trim()) {{
                alert("質問文がありません。ページを更新してからもう一度お試しください。");
                return;
              }}
              if (!window.speechSynthesis) {{
                alert("このブラウザは読み上げに対応していません。質問文を目で読んでください。");
                return;
              }}
              window.speechSynthesis.cancel();
              const utterance = new SpeechSynthesisUtterance(text);
              utterance.lang = "ja-JP";
              const voices = window.speechSynthesis.getVoices();
              const jaVoice = voices.find((v) => (v.lang || "").toLowerCase().startsWith("ja"));
              if (jaVoice) {{
                utterance.voice = jaVoice;
              }}
              window.speechSynthesis.speak(utterance);
            }};
            btn.onclick = () => runSpeak();
            if (window.speechSynthesis.getVoices().length === 0) {{
              window.speechSynthesis.onvoiceschanged = () => {{
                window.speechSynthesis.getVoices();
              }};
            }}
          }})();
        </script>
        """,
        # ボタンが枠内に収まる高さにして、下の質問枠へはみ出さないようにする
        height=48,
    )


def mic_bridge_input(question_id: str) -> None:
    """マイクの文字起こしを受け取る隠し入力欄。mic_button より前に置く。"""
    st.text_input(
        MIC_BRIDGE_LABEL,
        key=f"mic_bridge_{question_id}",
        label_visibility="collapsed",
    )


def _query_param(key: str) -> str:
    try:
        return st.query_params[key]
    except KeyError:
        return ""


def apply_mic_transcript(question_id: str) -> None:
    """マイクの文字起こしを回答欄の session_state に写す。

    mic_bridge_input / st.text_area より前に呼ぶ。
    """
    bridge_key = f"mic_bridge_{question_id}"
    answer_key = f"answer_{question_id}"

    said = _query_param("said")
    qid = _query_param("qid")
    if said and qid == question_id:
        st.session_state[answer_key] = said
        st.session_state[bridge_key] = ""
        del st.query_params["said"]
        del st.query_params["qid"]
        return

    text = (st.session_state.get(bridge_key) or "").strip()
    if not text:
        return
    st.session_state[answer_key] = text
    st.session_state[bridge_key] = ""


def interview_answer_layout_styles() -> None:
    """面接練習のヘッダー〜回答まわりの縦余白を詰める。"""
    st.markdown(
        """
        <style>
        /* 設定用の空ブロックは、前後の間隔ごと消す */
        div[data-testid="stElementContainer"]:has(#interview-layout-styles),
        div[data-testid="stElementContainer"]:has(#mic-bridge-styles) {
          display: none !important;
        }
        /* display:none だと Streamlit が値を拾えないので、流れから外して隠す */
        div[data-testid="stElementContainer"]:has(input[aria-label="__mic_bridge__"]) {
          position: absolute !important;
          width: 1px !important;
          height: 1px !important;
          margin: 0 !important;
          padding: 0 !important;
          overflow: hidden !important;
          opacity: 0 !important;
          pointer-events: none !important;
        }
        div[data-testid="stSubheader"] {
          margin-bottom: 0 !important;
          padding-bottom: 0 !important;
        }
        div[data-testid="stCaptionContainer"] {
          margin: 0 !important;
          padding: 0 !important;
        }
        div[data-testid="stCaptionContainer"] p {
          margin: 0 !important;
        }
        /* 読み上げボタンは質問○のすぐ下へ寄せ、質問の外枠には重ねない */
        div[data-testid="stElementContainer"]:has([data-testid="stIFrame"]) {
          margin-top: -0.4rem !important;
          margin-bottom: 0.45rem !important;
          padding: 0 !important;
        }
        div[data-testid="stElementContainer"]:has([data-testid="stAlert"]) {
          margin-top: 0.15rem !important;
          margin-bottom: -0.25rem !important;
        }
        div[data-testid="stTextArea"] label {
          margin-bottom: 0.15rem !important;
        }
        </style>
        <div id="interview-layout-styles"></div>
        """,
        unsafe_allow_html=True,
    )


def mic_bridge_styles() -> None:
    """隠しマイク用入力欄を画面に出さない（display:none は Streamlit が値を拾えないため使わない）。"""
    st.markdown(
        f"""
        <style>
        div[data-testid="stTextInput"]:has(input[aria-label="{MIC_BRIDGE_LABEL}"]) {{
          height: 0;
          margin: 0;
          padding: 0;
          overflow: hidden;
          opacity: 0;
          pointer-events: none;
        }}
        </style>
        <div id="mic-bridge-styles"></div>
        """,
        unsafe_allow_html=True,
    )


def _note_color() -> str:
    """iframe 内の注釈を、Streamlit の明暗どちらの背景でも読める色にする。"""
    if st.context.theme.type == "dark":
        return "#FAFAFA"
    return "#31333F"


def mic_button(question_id: str) -> None:
    """マイクで話し、文字起こしを隠し入力欄へ渡す（ページは読み直さない）。

    components.html の iframe 内では Chrome が音声認識を拒否することがあるため、
    st.html でアプリ本体のページ上で動かす。
    """
    note_color = _note_color()
    qid_json = json.dumps(question_id)
    bridge_label = json.dumps(MIC_BRIDGE_LABEL)
    st.html(
        f"""
        <style>
          #mic-wrap-{question_id} {{
            margin: 0;
            padding: 0;
          }}
          #mic-note-{question_id} {{
            font-size: 14px;
            margin: 2px 0 0;
            color: {note_color};
            min-height: 1.2em;
          }}
        </style>
        <div id="mic-wrap-{question_id}">
        <button id="mic-{question_id}" type="button" style="font-size:16px;padding:6px 12px;margin:0;">
          マイクで話す
        </button>
        <p id="mic-note-{question_id}"></p>
        </div>
        <script>
          (() => {{
            const qid = {qid_json};
            const bridgeLabel = {bridge_label};
            const note = document.getElementById("mic-note-" + qid);
            const btn = document.getElementById("mic-" + qid);
            const Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
            const phoneMicPattern =
              /iphone|ipad|ipod|android|mobile|continuity|ｉｐｈｏｎｅ/i;
            const isMobileClient =
              /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent);
            let micStream = null;
            let listening = false;
            let pendingStop = false;
            let rec = null;
            let finalTranscript = "";
            let baseText = "";

            const answerLabel = "回答";

            const notifyStreamlit = (element, value) => {{
              const proto =
                element instanceof HTMLTextAreaElement
                  ? window.HTMLTextAreaElement.prototype
                  : window.HTMLInputElement.prototype;
              const setter = Object.getOwnPropertyDescriptor(proto, "value").set;
              setter.call(element, value);
              element.dispatchEvent(new Event("input", {{ bubbles: true }}));
              element.dispatchEvent(new Event("change", {{ bubbles: true }}));
            }};

            const findAnswerTextarea = () =>
              document.querySelector(
                `[data-testid="stTextArea"] textarea[aria-label="${{answerLabel}}"]`,
              ) ||
              document.querySelectorAll('[data-testid="stTextArea"] textarea').item(
                -1,
              );

            const buildLiveText = (interim = "") => {{
              const spoken = (finalTranscript + interim).trim();
              if (!baseText) {{
                return spoken;
              }}
              if (!spoken) {{
                return baseText;
              }}
              return `${{baseText}} ${{spoken}}`;
            }};

            const updateAnswerLive = (text) => {{
              const answer = findAnswerTextarea();
              if (!answer) {{
                return;
              }}
              // 聞き取り中は画面だけ更新する（input イベントで Streamlit が再実行され、マイクが切れる）
              const setter = Object.getOwnPropertyDescriptor(
                window.HTMLTextAreaElement.prototype,
                "value",
              ).set;
              setter.call(answer, text);
            }};

            const pushTranscript = (text) => {{
              const answer = findAnswerTextarea();
              if (!answer) {{
                note.textContent =
                  "回答欄に反映できませんでした。下の欄に手入力してください。";
                return;
              }}
              answer.focus();
              notifyStreamlit(answer, text);
              answer.blur();

              const inputs = document.querySelectorAll(
                `input[aria-label="${{bridgeLabel}}"]`,
              );
              const bridge = inputs[inputs.length - 1];
              if (bridge) {{
                notifyStreamlit(bridge, text);
              }}

              if (answer.value.trim() === text.trim()) {{
                note.textContent =
                  "回答欄に入れました。内容を確認してから送ってください。";
                return;
              }}

              const url = new URL(window.location.href);
              url.searchParams.set("said", text);
              url.searchParams.set("qid", qid);
              window.history.replaceState({{}}, "", url.toString());
              window.dispatchEvent(new PopStateEvent("popstate"));
              note.textContent =
                "回答欄に反映しています。1秒ほど待って表示を確認してください。";
            }};

            const stopMicStream = () => {{
              if (!micStream) return;
              micStream.getTracks().forEach((track) => track.stop());
              micStream = null;
            }};

            const prepareComputerMic = async () => {{
              if (!navigator.mediaDevices?.getUserMedia) {{
                throw new Error("no media devices");
              }}
              stopMicStream();
              const warmup = await navigator.mediaDevices.getUserMedia({{
                audio: true,
              }});
              warmup.getTracks().forEach((track) => track.stop());

              const devices = await navigator.mediaDevices.enumerateDevices();
              const mics = devices.filter((d) => d.kind === "audioinput");
              if (mics.length === 0) {{
                throw new Error("no mic");
              }}

              const builtIn = mics.find((d) =>
                /macbook|built-?in|内蔵|internal|既定/i.test(d.label || ""),
              );
              const nonPhone = mics.find(
                (d) => d.label && !phoneMicPattern.test(d.label),
              );
              const chosen = builtIn || nonPhone;
              if (!chosen || phoneMicPattern.test(chosen.label || "")) {{
                throw new Error("phone mic");
              }}

              micStream = await navigator.mediaDevices.getUserMedia({{
                audio: {{ deviceId: {{ exact: chosen.deviceId }} }},
              }});
            }};

            const startListening = () => {{
              rec = new Rec();
              rec.lang = "ja-JP";
              rec.continuous = true;
              rec.interimResults = true;
              rec.onresult = (event) => {{
                let interim = "";
                for (let i = event.resultIndex; i < event.results.length; i++) {{
                  const chunk = event.results[i][0].transcript;
                  if (event.results[i].isFinal) {{
                    finalTranscript += chunk;
                  }} else {{
                    interim += chunk;
                  }}
                }}
                updateAnswerLive(buildLiveText(interim));
                note.textContent =
                  "聞き取り中… 回答欄に追記しています。終わったら「話し終わる」を押してください。";
              }};
              rec.onerror = (event) => {{
                if (listening && event.error === "no-speech") {{
                  return;
                }}
                listening = false;
                pendingStop = false;
                btn.textContent = "マイクで話す";
                stopMicStream();
                if (event.error === "no-speech") {{
                  note.textContent = "声が拾えませんでした。もう一度押して話してください。";
                  return;
                }}
                note.textContent =
                  "マイクを使えませんでした。下の欄に手入力してください。";
              }};
              rec.onend = () => {{
                if (pendingStop) {{
                  pendingStop = false;
                  listening = false;
                  btn.textContent = "マイクで話す";
                  stopMicStream();
                  const text = buildLiveText("").trim();
                  finalTranscript = "";
                  baseText = "";
                  rec = null;
                  if (!text) {{
                    note.textContent =
                      "声が拾えませんでした。もう一度押して話してください。";
                    return;
                  }}
                  pushTranscript(text);
                  return;
                }}
                if (listening) {{
                  try {{
                    rec.start();
                  }} catch (error) {{
                    // 既に起動済みのときは無視する
                  }}
                  return;
                }}
                stopMicStream();
              }};
              rec.start();
            }};

            btn.onclick = async () => {{
              if (isMobileClient) {{
                note.textContent =
                  "マイクはパソコンの Chrome で使ってください（スマホでは使えません）。";
                return;
              }}
              if (!Rec) {{
                note.textContent =
                  "このブラウザはマイクに対応していません。下の欄に手入力してください。";
                return;
              }}

              if (listening) {{
                pendingStop = true;
                listening = false;
                if (rec) {{
                  rec.stop();
                }} else {{
                  pendingStop = false;
                  btn.textContent = "マイクで話す";
                  note.textContent =
                    "声が拾えませんでした。もう一度押して話してください。";
                }}
                return;
              }}

              finalTranscript = "";
              pendingStop = false;
              const answerAtStart = findAnswerTextarea();
              baseText = (answerAtStart?.value || "").trim();
              try {{
                await prepareComputerMic();
              }} catch (error) {{
                stopMicStream();
                if (error && error.message === "phone mic") {{
                  note.textContent =
                    "スマホのマイクが選ばれています。Mac の「システム設定 → サウンド → 入力」で内蔵マイクを選び、Chrome のアドレスバー左のマイク設定も確認してください。";
                  return;
                }}
                note.textContent =
                  "マイクを準備できませんでした。下の欄に手入力してください。";
                return;
              }}

              listening = true;
              btn.textContent = "話し終わる";
              note.textContent =
                "聞き取り中… 終わったら「話し終わる」を押してください。";
              startListening();
            }};
          }})();
        </script>
        """,
        unsafe_allow_javascript=True,
    )