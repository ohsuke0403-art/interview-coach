"""採点 LLM。Gemini を優先し、無ければ OpenAI の構造化出力を使う。"""

from __future__ import annotations

import json
import os

from openai import OpenAI
from pydantic import BaseModel

from providers import OPENAI_MODEL, gemini_json_text, openai_key, scoring_provider
from schemas_coach import (
    DecomposeOutput,
    ScoreRubricLLMOutput,
    VerifyJudgeOutput,
)


def _model_name() -> str:
    return (os.getenv("OPENAI_MODEL") or "").strip() or OPENAI_MODEL


def _client() -> OpenAI:
    return OpenAI(api_key=openai_key(), timeout=120)


def _extract_json_value(text: str):
    """Gemini の本文から JSON オブジェクトか配列を取り出す。"""
    raw = text.strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        if raw.lower().startswith("json"):
            raw = raw[4:]
        raw = raw.strip()
    starts = [index for index in (raw.find("{"), raw.find("[")) if index >= 0]
    if not starts:
        raise ValueError("JSON が見つからない")
    start = min(starts)
    end_obj = raw.rfind("}")
    end_arr = raw.rfind("]")
    end = max(end_obj, end_arr)
    if end <= start:
        raise ValueError("JSON の終端が見つからない")
    return json.loads(raw[start : end + 1])


def _as_bool(value) -> bool:
    """判定の揺れを真偽値に揃える。"""
    if isinstance(value, bool):
        return value
    text = str(value or "").strip().lower()
    return text in {"1", "true", "yes", "あり", "矛盾", "unsupported"}


def _normalize_payload(data, schema: type[BaseModel]):
    """モデルごとのキー揺れを、既存スキーマの形へ寄せる。"""
    if schema is DecomposeOutput:
        if isinstance(data, list):
            rows = data
        elif isinstance(data, dict):
            rows = data.get("claims") or data.get("items") or []
        else:
            rows = []
        claims = []
        for item in rows:
            if not isinstance(item, dict):
                continue
            text = str(item.get("text") or item.get("claim") or "").strip()
            if not text:
                continue
            claims.append(
                {
                    "text": text,
                    "episode_id": str(item.get("episode_id") or "ep_main"),
                }
            )
        return {"claims": claims}
    if schema is VerifyJudgeOutput:
        body = data.get("evaluation") if isinstance(data, dict) and "evaluation" in data else data
        if not isinstance(body, dict):
            body = {}
        unsupported = body.get("unsupported_claim")
        contradiction = body.get("contradiction")
        judgment = str(body.get("judgment") or body.get("consistency") or "").lower()
        if unsupported is None:
            unsupported = "unsupported" in judgment
        if contradiction is None:
            contradiction = "contradiction" in judgment and "no_contradiction" not in judgment
        return {
            "unsupported_claim": _as_bool(unsupported),
            "contradiction": _as_bool(contradiction),
        }
    return data


def _parse_json_model(text: str, schema: type[BaseModel]) -> BaseModel:
    """Gemini の本文から JSON を抜き、スキーマで受ける。"""
    data = _normalize_payload(_extract_json_value(text), schema)
    return schema.model_validate(data)


def _call_schema(prompt: str, schema: type[BaseModel]) -> tuple[BaseModel, str]:
    """優先プロバイダで JSON を受け、パース結果とモデル名を返す。"""
    provider = scoring_provider()
    if provider == "gemini":
        text, model = gemini_json_text(prompt)
        return _parse_json_model(text, schema), model
    elif provider == "openai":
        resp = _client().beta.chat.completions.parse(
            model=_model_name(),
            messages=[{"role": "user", "content": prompt}],
            response_format=schema,
        )
        parsed = resp.choices[0].message.parsed
        if parsed is None:
            raise ValueError("OpenAI のパースに失敗")
        return parsed, resp.model or _model_name()
    else:
        raise RuntimeError("mock のときは coach_llm を呼ばない想定")


def _target_block(company_name: str, job_title: str, usage: str) -> str:
    """志望先の欄を作る。未指定なら空にして、従来のプロンプトを変えない。"""
    if not (company_name or job_title):
        return ""
    return f"""【志望先】
志望企業: {company_name or "未指定"}
志望職種: {job_title or "未指定"}
{usage}

"""


def llm_decompose_claims(user_answer: str, episode: dict) -> tuple[DecomposeOutput, str]:
    ep_id = episode.get("id", "ep_main")
    es_text = episode.get("es_text", "")
    prompt = f"""面接回答から、主張を1〜5個に分解してください。
各主張は episode_id に登録エピソードID「{ep_id}」を付けてください（エピソード由来の内容なら）。
JSON だけを返してください。形は次だけです。
{{"claims":[{{"text":"主張", "episode_id":"{ep_id}"}}]}}
【登録エピソード】
{es_text}
【回答】
{user_answer}
"""
    parsed, model = _call_schema(prompt, DecomposeOutput)
    return parsed, model


def llm_score_rubric(
    user_answer: str,
    motivation_text: str,
    question_text: str,
    episode_text: str,
    history_text: str = "",
    es_text: str = "",
    *,
    company_name: str = "",
    job_title: str = "",
) -> tuple[ScoreRubricLLMOutput, str]:
    """質問への回答を6軸で採点する。ES と、あれば過去のやり取りや志望先も参照する。"""
    target_block = _target_block(
        company_name,
        job_title,
        "job_fit は、回答の内容がこの志望企業と志望職種に合っているかで採点してください。"
        "企業名や職種名を回答で口にしていないことだけでは減点しないでください。",
    )
    es_block = es_text or motivation_text or episode_text
    history_block = history_text.strip() or "なし"
    prompt = f"""面接回答を6軸（各1〜5）で採点してください。
採点の対象は、下の今回の質問に対する回答です。深掘りがあるときは、本回答と深掘り回答を合わせて見てください。
ES は、回答が本文から外れていないかを見る参考です。
これまでのやり取りは、2問目以降で矛盾や繰り返しを見る参考です。evidence には使わないでください。
evidence は今回の回答からそのまま抜き出した引用文のみ（含まれない文は不可）。
JSON だけを返してください。キーは次だけです。
structure, specific, logic, job_fit, credibility, delivery は各1〜5の整数。
evidence は文字列の配列。micro_feedback は短い講評。
{target_block}【ES】
{es_block}

【これまでのやり取り】
{history_block}

【志望動機（参考）】
{motivation_text}

【エピソード（参考）】
{episode_text}

【今回の質問】
{question_text}

【今回の回答】
{user_answer}
"""
    parsed, model = _call_schema(prompt, ScoreRubricLLMOutput)
    return parsed, model


def llm_verify_judge(
    user_answer: str,
    claims: list[dict],
    draft_score: dict,
    history_text: str = "",
    es_text: str = "",
) -> tuple[VerifyJudgeOutput, str]:
    history_block = history_text.strip() or "なし"
    es_block = es_text.strip() or "なし"
    prompt = f"""回答と採点結果を照合し、根拠のない主張・矛盾があるか判定してください。
ES とこれまでのやり取りとの矛盾も見てください。
JSON だけを返してください。キーは unsupported_claim と contradiction の真偽値だけです。

【ES】
{es_block}

【これまでのやり取り】
{history_block}

【主張一覧】
{claims}

【採点ドラフト】
{draft_score}

【今回の回答】
{user_answer}
"""
    parsed, model = _call_schema(prompt, VerifyJudgeOutput)
    return parsed, model
