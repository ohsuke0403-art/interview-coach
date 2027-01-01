"""採点 LLM。Gemini に JSON を返させて受け取る。"""

from __future__ import annotations

import json

from pydantic import BaseModel

from providers import gemini_json_text, scoring_provider
from schemas_coach import (
    DecomposeOutput,
    OverallReviewOutput,
    ScoreRubricLLMOutput,
    VerifyJudgeOutput,
)
from sub_item_scoring import sub_item_keys_for_mode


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
    if schema is ScoreRubricLLMOutput:
        body = data if isinstance(data, dict) else {}
        scores = body.get("sub_item_scores")
        if not isinstance(scores, dict):
            scores = {
                key: body[key]
                for key in body
                if key not in {"sub_item_advice", "evidence", "micro_feedback", "advice"}
            }
        advice = body.get("sub_item_advice") or body.get("advice") or {}
        if not isinstance(advice, dict):
            advice = {}
        cleaned_scores = {}
        for key, value in scores.items():
            try:
                cleaned_scores[str(key)] = int(value)
            except (TypeError, ValueError):
                continue
        evidence = body.get("evidence") or []
        if isinstance(evidence, str):
            evidence = [evidence]
        return {
            "sub_item_scores": cleaned_scores,
            "sub_item_advice": {str(key): str(value) for key, value in advice.items()},
            "evidence": [str(item) for item in evidence if str(item).strip()],
            "micro_feedback": str(body.get("micro_feedback") or ""),
        }
    if schema is OverallReviewOutput:
        if not isinstance(data, dict):
            return {"review": str(data or ""), "tasks": []}
        raw_tasks = data.get("tasks") or data.get("task") or []
        if isinstance(raw_tasks, str):
            raw_tasks = [raw_tasks]
        tasks = []
        for item in raw_tasks:
            if isinstance(item, dict):
                title = str(item.get("title") or item.get("task") or "").strip()
            else:
                title = str(item or "").strip()
            if title:
                tasks.append(title)
        return {
            "review": str(data.get("review") or data.get("text") or ""),
            "tasks": tasks,
        }
    return data


def _parse_json_model(text: str, schema: type[BaseModel]) -> BaseModel:
    """Gemini の本文から JSON を抜き、スキーマで受ける。"""
    data = _normalize_payload(_extract_json_value(text), schema)
    return schema.model_validate(data)


def _call_schema(prompt: str, schema: type[BaseModel]) -> tuple[BaseModel, str]:
    """Gemini で JSON を受け、パース結果とモデル名を返す。"""
    if scoring_provider() != "gemini":
        raise RuntimeError("mock のときは coach_llm を呼ばない想定")
    text, model = gemini_json_text(prompt)
    return _parse_json_model(text, schema), model


def _target_block(industry_name: str, job_title: str, usage: str) -> str:
    """志望先の欄を作る。未指定なら空にして、従来のプロンプトを変えない。"""
    if not (industry_name or job_title):
        return ""
    return f"""【志望先】
志望業界: {industry_name or "未指定"}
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


# 子項目ごとの、悪い / 普通 / いい。正本は就活の子項目表。
_SUB_ITEM_RULES = {
    "intent": "意図理解。1=質問と別の話。2=聞かれた点の半分しか答えない。3=その点に直接答えている。",
    "adaptive": "臨機応変。1=前の回答か ES の繰り返しだけ。2=新しい点に触れるが繰り返しが半分以上。3=新しい点に、前に無かった事実で答えている。1問目は ES の読み上げだけで終えていないか。",
    "contradiction": "矛盾がない。1=回答内、または ES と結論が矛盾。2=矛盾はないが理由が結論を支えない。3=理由と結論が矛盾なく支えている。",
    "sequence": "順を追った説明。1=主張だけ。2=理由はあるが帰結が飛ぶ。3=主張、理由、帰結の順。",
    "clarity_order": "わかりやすい順番。1=話題が前後する。2=順序はあるが結論が最後まで出ない。3=先に結論か状況、そのあと理由。",
    "motivation_link": "志望動機。1=会社名を替えても同じ文。2=会社の事実に触れるが仕事の中身と結びつかない。3=事業か仕事の中身と本人の話が結びつく。",
    "reason_to_continue": "志望理由。1=熱意の形容だけ。2=仕事観はあるが続ける行動が無い。3=仕事の捉え方と続ける行動が1本でつながる。",
    "initiative": "熱意・積極性。1=やりたい、だけ。2=分野はあるが自分からやる行動が無い。3=入社後の行動が1つ、動詞で言えている。",
    "action": "行動の特定。1=役割名や頑張った、だけ。2=行動はあるが手順が分からない。3=自分の手順が順に言えている。",
    "change": "結果の変化。1=成果の形容だけ。2=増減の方向だけ。3=数字、期間、相手の反応のどれかで前後がある。",
    "transfer": "転用の条件。1=その場限り。2=別の場でもできそう、だけ。3=別の場で使う条件が1つある。",
}


def _score_rules(mode: str) -> str:
    """そのモードの子項目8個の採点基準を返す。"""
    lines = [_SUB_ITEM_RULES[key] for key in sub_item_keys_for_mode(mode)]
    return "\n".join(f"- {line}" for line in lines)


def llm_score_rubric(
    user_answer: str,
    motivation_text: str,
    question_text: str,
    episode_text: str,
    history_text: str = "",
    es_text: str = "",
    *,
    industry_name: str = "",
    job_title: str = "",
    mode: str = "motivation",
) -> tuple[ScoreRubricLLMOutput, str]:
    """質問への回答を子項目8個で採点する。親の点はここでは付けない。"""
    keys = sub_item_keys_for_mode(mode)
    target_block = _target_block(
        industry_name,
        job_title,
        "継続性や転用の条件は、この志望業界と志望職種に照らして採点してください。"
        "業界名や職種名を回答で口にしていないことだけでは減点しないでください。",
    )
    es_block = es_text or motivation_text or episode_text
    history_block = history_text.strip() or "なし"
    prompt = f"""面接回答を子項目（各1〜3）で採点してください。
採点の対象は、下の今回の質問に対する回答です。深掘りがあるときは、本回答と深掘り回答を合わせて見てください。
ES は、回答が本文から外れていないかを見る参考です。
これまでのやり取りは、2問目以降で矛盾や繰り返しを見る参考です。evidence には使わないでください。
evidence は今回の回答からそのまま抜き出した引用文のみ（含まれない文は不可）。
親項目の点は書かないでください。コードが子項目から計算します。
JSON だけを返してください。キーは次だけです。
sub_item_scores は次のキーをすべて持つオブジェクト。値は 1, 2, 3 の整数。
{", ".join(keys)}
sub_item_advice は同じキーを持つオブジェクト。値は、その子項目を上げるための短い助言。
evidence は文字列の配列。micro_feedback は短い講評。
採点基準:
{_score_rules(mode)}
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
    missing = [key for key in keys if key not in parsed.sub_item_scores]
    if missing:
        raise ValueError(f"子項目が足りない: {', '.join(missing)}")
    extra_ok = {key: parsed.sub_item_scores[key] for key in keys}
    parsed = parsed.model_copy(update={"sub_item_scores": extra_ok})
    return parsed, model


def llm_overall_review(
    mode: str, results: list[dict], parent_totals: dict[str, float]
) -> tuple[str, list[str], str]:
    """各問の点と講評から、総評と優先度順のタスク3件を作る。"""
    blocks = []
    for index, result in enumerate(results, start=1):
        parents = result.get("parent_scores") or {}
        parent_text = "、".join(f"{key} {value}" for key, value in parents.items())
        blocks.append(
            f"問{index} 親項目: {parent_text}\n"
            f"問{index} 講評: {result.get('micro_feedback') or 'なし'}"
        )
    total_text = "、".join(f"{key} {value}" for key, value in parent_totals.items())
    prompt = f"""面接練習の総評と、次にやることを書いてください。
点数の付け直しはしないでください。良い点と、次に直す点を具体的に書いてください。
タスクは必ず3件、優先度の高い順に書いてください。日付や期限は書かないでください。
JSON だけを返してください。キーは review と tasks だけです。
tasks は文字列3件の配列です。
【モード】
{mode}
【親項目の合計（response と logic は30点満点、continuity と reproducibility は40点満点）】
{total_text}
【各問】
{chr(10).join(blocks) if blocks else "なし"}
"""
    parsed, model = _call_schema(prompt, OverallReviewOutput)
    tasks = [title.strip() for title in parsed.tasks if title.strip()]
    if len(tasks) != 3:
        raise ValueError("タスクは3件必要です")
    return parsed.review.strip(), tasks, model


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
