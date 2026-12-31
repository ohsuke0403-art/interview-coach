"""採点の実呼び出しは Gemini を優先する。無ければ OpenAI、それも無ければ mock。"""

from __future__ import annotations

import os
import time

OPENAI_MODEL = "gpt-4.1-nano"
# 公式料金表で新規向けに使える最安 Flash-Lite（2.5-flash-lite は新規 404 あり）
GEMINI_MODEL = "gemini-3.1-flash-lite"


def _env(name: str) -> str:
    return (os.getenv(name) or "").strip()


def openai_key() -> str:
    return _env("OPENAI_API_KEY")


def gemini_key() -> str:
    return _env("GEMINI_API_KEY") or _env("GOOGLE_API_KEY")


def gemini_model() -> str:
    return _env("GEMINI_MODEL") or GEMINI_MODEL


def force_mock() -> bool:
    return _env("FORCE_MOCK").lower() in {"1", "true", "yes"}


def scoring_provider() -> str:
    """採点に使うプロバイダ。Gemini、OpenAI、mock の順。"""
    if force_mock():
        return "mock"
    if gemini_key():
        return "gemini"
    if openai_key():
        return "openai"
    return "mock"


def gemini_json_text(prompt: str) -> tuple[str, str]:
    """Gemini に JSON だけを返させ、本文とモデル名を返す。503 と1分あたりの 429 は待ってやり直す。"""
    from google import genai
    from google.genai import errors, types

    model = gemini_model()
    client = genai.Client(
        api_key=gemini_key(),
        http_options=types.HttpOptions(timeout=120_000),
    )
    config = types.GenerateContentConfig(response_mime_type="application/json")
    # SDK 内の短い再試行が尽きたあとも、混雑が収まるまで間を空けて続ける。
    waits = (30, 60, 90)
    for attempt in range(len(waits) + 1):
        try:
            resp = client.models.generate_content(
                model=model,
                contents=prompt,
                config=config,
            )
            model_id = getattr(resp, "model_version", None) or model
            return resp.text or "", str(model_id)
        except errors.APIError as exc:
            message = str(exc)
            daily = "per day" in message.lower() or "PerDay" in message
            retryable = exc.code == 503 or (exc.code == 429 and not daily)
            if not retryable or attempt == len(waits):
                raise
            wait = waits[attempt]
            reason = "混雑（503）" if exc.code == 503 else "1分あたりの上限（429）"
            print(f"Gemini が{reason}です。{wait}秒待ってやり直します。", flush=True)
            time.sleep(wait)
        except Exception as exc:
            if attempt == len(waits):
                raise
            wait = waits[attempt]
            print(f"Gemini の呼び出しが止まりました（{exc}）。{wait}秒待ってやり直します。", flush=True)
            time.sleep(wait)
