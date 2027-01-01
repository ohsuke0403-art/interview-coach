from __future__ import annotations
import json
import re
from providers import gemini_json_text, scoring_provider


def _json_object(text: str) -> dict:
    """返答から JSON オブジェクトだけを取り出す。"""
    raw = text.strip()
    start = raw.find("{")
    end = raw.rfind("}")
    if start >= 0 and end > start:
        raw = raw[start : end + 1]
    body = json.loads(raw)
    if not isinstance(body, dict):
        raise ValueError("JSON オブジェクトではない")
    return body


# エピソードの本質問。文言は固定し、ESごとには変えない。
EPISODE_FIXED_QUESTIONS = (
    ("q1", "このESのエピソードで一番苦労したことと、それに対してどのように考えて行動しましたか。"),
    ("q2", "このESのエピソードの中であなたの役割を教えてください。"),
    ("q3", "ここで発揮されたあなたの強みを教えてください。"),
    ("q4", "この経験がどのように入社後に活かされますか。"),
)


def episode_fixed_turns(es_text: str) -> list[dict]:
    """エピソードの固定4問を、回答前の入れ物として返す。"""
    turns: list[dict] = []
    for question_id, question in EPISODE_FIXED_QUESTIONS:
        turns.append(
            {
                "question_id": question_id,
                "question": question,
                "span": "",
                "span_from": es_text,
                "attempts": 1,
                "accepted": True,
                "answer": "",
            }
        )
    return turns


def _sentences(text: str) -> list[str]:
    """句点で区切った文を返す。"""
    parts = re.split(r"(?<=[。．])", text or "")
    return [part.strip() for part in parts if part.strip()]


# 一文回答で LLM が質問を書けなかったときの、質問別の深掘り。
_FALLBACK_VAGUE_QUESTIONS = {
    "q1": "そのとき、具体的に何をして、どうなりましたか。",
    "q2": "なぜあなたはその役割になったのですか。",
    "q3": "今の回答で、行動からその強みが導けない点や、具体的でない点と飛躍している点があります。その点を詳しく説明してください。",
    "q4": "今の回答で、入社後にその経験が活かされるかが分からない点や、具体的でない点と飛躍している点があります。その点を詳しく説明してください。",
}

# LLM が英語や短い日本語で返した種類を、コードが受け取る値に揃える。
_KIND_ALIASES = {
    "contradiction": "contradiction",
    "矛盾": "contradiction",
    "vague": "vague",
    "具体的でない": "vague",
    "具体性不足": "vague",
    "none": "none",
    "なし": "none",
}

# 理由が空のときに使う、質問別の日本語。質問の先頭に入れるので短くする。
_DEFAULT_VAGUE_REASONS = {
    "q1": "行動か結果が具体的でない",
    "q2": "役割になった理由が分からない",
    "q3": "行動からその強みが導けない",
    "q4": "入社後の活かし方が具体的でない",
}


def _concreteness_rule(question_id: str) -> str:
    """今の本質問について、具体的とみなす条件を返す。"""
    rules = {
        "q1": (
            "苦労したこと、考えたこと、実際にした行動があること。"
            "結果が「向上した」「確保した」「最小限に抑えた」「近い精度」「同等の精度」だけで、"
            "何がどう変わったかが分からなければ vague。"
            "数字が無いこと自体は欠陥ではない。変化の中身が無いのは欠陥である。"
            "何を条件にして、状況がどう変わったかが分からなければ vague。"
        ),
        "q2": (
            "役割の名前と、自分がした作業に加えて、なぜその役割になったかが分かること。"
            "肩書きや「主導した」「導いた」だけでは vague。"
            "「学習支援」「環境づくり」「最適化を主導」「精度向上に取り組んだ」だけなら vague。"
            "前の回答に作業が出ていても、役割になった理由が今の回答に無ければ vague。"
        ),
        "q3": (
            "強みの名前と、挙げた行動から、その強みが導けること。"
            "強みの名前が「実行力」「指導力」「統率力」「解決する力」「推進力」「調整力」のような一般語だけなら vague。"
            "行動が並んでいても、その行動からその強みが導けなければ vague。"
            "強みの名前から、根拠の無い結論へ飛んでいるなら vague。"
            "前の回答に同じ行動が出ていても、強みとのつながりが今の回答で説明されていなければ vague。"
            "行動そのものを聞き直すのではなく、行動から強みが導けない点を聞く。"
        ),
        "q4": (
            "入社後のどの場面で、エピソードのどの行動を使うかがあること。"
            "「成果を最大化する」「組織に貢献する」だけなら vague。"
            "経験から、場面も行動も無い一般論へ飛んでいるなら vague。"
        ),
    }
    return rules.get(question_id, "今の質問が聞いた点が、回答から具体的に分かること。")


def _vague_question_rule(question_id: str) -> str:
    """具体的でないときの深掘りで、聞く一点を返す。"""
    rules = {
        "q1": (
            "行動が抽象なら、何をしたかを一つ聞く。"
            "行動はあり、結果が「向上した」「確保した」だけなら、何がどう変わったかを一つ聞く。"
            "すでに書いてある判定基準を、同じ内容で聞き直さない。"
        ),
        "q2": (
            "なぜあなたはその役割になったのかを聞く。"
            "前の回答に出た作業を、同じ内容で聞き直さない。"
        ),
        "q3": (
            "「この強みはエピソード内のどのような行動に表れていますか」とは聞かない。"
            "行動からその強みが導けない点、具体的でなかったところ、飛躍しているところを、回答の言葉で具体的に挙げる。"
            "そのうえで、挙げた点に対して「詳しく説明してください」と聞く。"
            "行動そのものは聞き直さない。"
            "導けない点も、具体的でない点も、飛躍している点も無ければ、質問しない。"
        ),
        "q4": (
            "「この強みはエピソード内のどのような行動に表れていますか」とは聞かない。"
            "具体的でなかったところと、飛躍しているところを、回答の言葉で具体的に挙げる。"
            "そのうえで、挙げた点に対して「詳しく説明してください」と聞く。"
            "具体的でない点も、飛躍している点も無ければ、質問しない。"
        ),
    }
    return rules.get(question_id, "今の質問が聞いた点のうち、具体的でない箇所を一つ聞く。")


def _normalize_kind(raw: str) -> str:
    """欠陥の種類を contradiction、vague、none のいずれかに揃える。"""
    text = str(raw or "").strip()
    if not text:
        return ""
    return _KIND_ALIASES.get(text, "")


def _kind_from_parsed(parsed: dict | None) -> str:
    """返答から欠陥の種類を取る。理由文だけのときも種類を決める。"""
    if parsed is None:
        return "none"
    raw_kind = str(parsed.get("kind") or "").strip()
    if raw_kind:
        kind = _normalize_kind(raw_kind)
        if kind in {"contradiction", "vague", "none"}:
            return kind
    raw_defect = str(parsed.get("defect") or "").strip()
    kind = _normalize_kind(raw_defect)
    if kind in {"contradiction", "vague", "none"}:
        return kind
    if not raw_defect:
        return "none"
    if "矛盾" in raw_defect or "食い違" in raw_defect:
        return "contradiction"
    return "vague"


def _japanese_reason(kind: str, question_id: str, raw_reason: str, one_sentence: bool) -> str:
    """保存する欠陥理由を、日本語の一文にする。"""
    reason = str(raw_reason or "").strip()
    if reason and reason not in _KIND_ALIASES and reason not in {"vague", "contradiction", "none"}:
        return _concise_defect(reason)
    if kind == "contradiction":
        return "回答がESまたは前の回答と食い違っている"
    if one_sentence:
        return "回答が一文だけで中身が分からない"
    return _DEFAULT_VAGUE_REASONS.get(question_id, "聞かれた点が具体的でない")


def _concise_defect(reason: str) -> str:
    """質問の先頭に入れる欠陥理由を、短い言い切りにする。"""
    text = str(reason or "").strip().rstrip("。．")
    if "が、" in text and len(text) > 28:
        # 前置きが長いときは、後ろの理由だけを残す。
        text = text.split("が、")[-1].strip().rstrip("。．")
    if text.endswith("です"):
        text = text[:-2]
    elif text.endswith("ています"):
        text = text[:-4] + "ている"
    elif text.endswith("いません"):
        text = text[:-4] + "いない"
    elif text.endswith("ません"):
        text = text[:-3] + "ない"
    return text


def _question_with_defect(defect: str, question: str) -> str:
    """深掘りの質問を、「defect」なので、〜の形にする。"""
    reason = _concise_defect(defect)
    asked = str(question or "").strip()
    if not asked:
        return ""
    if not reason:
        return asked
    if asked.startswith("「") and "」なので、" in asked:
        return asked
    return f"「{reason}」なので、{asked}"


def _answer_span(answer: str, span: str) -> str:
    """深掘りの対象文を、今の回答から取る。"""
    cleaned = str(span or "").strip()
    if cleaned and cleaned in answer:
        return cleaned
    sentences = _sentences(answer)
    return sentences[0] if sentences else answer


def _already_said(answer: str, prior_answers: list[str]) -> str:
    """今の回答と前の回答から、すでに出た文を列挙する。"""
    lines: list[str] = []
    for text in [*prior_answers, answer]:
        for sentence in _sentences(text):
            lines.append(f"- {sentence}")
    return "\n".join(lines) or "なし"


def _mock_deep_turn(question_id: str, answer: str) -> dict | None:
    """mockの場合、句点のない回答だけを深掘りする"""
    if "。" in (answer or ""):
        return None
    return{
        "question_id": f"{question_id}-d",
        "question": "その点を、具体的な場面で話してください。",
        "span": "",
        "span_from": answer,
        "attempts": 1,
        "accepted": True,
        "answer": "",
        "defect": "具体的な場面が無い",
    }

def _target_block(industry_name: str, job_title: str, usage: str) -> str:
    """志望先の欄を作る。未指定なら空にして、従来のプロンプトを変えない。"""
    if not (industry_name or job_title):
        return ""
    return f"""志望業界: {industry_name or "未指定"}
志望職種: {job_title or "未指定"}
{usage}
この業界名や職種名が ES に無いことは矛盾にしない。回答で名前を出していないことだけでは深掘りしない。
業界について、ES と回答に無い事実を質問に足さない。

"""


def _llm_judge_episode(
    question_id: str,
    question: str,
    es_text: str,
    answer: str,
    prior_answers: list[str],
    prior_history: str = "",
    *,
    industry_name: str = "",
    job_title: str = "",
) -> dict | None:
    """矛盾か具体的でないかを判定し、必要なら深掘りの質問まで返す。"""
    target = _target_block(
        industry_name,
        job_title,
        "q4 では、入社後の活かし方がこの志望職種の仕事につながっているかも見る。"
        "q1〜q3 は過去の経験を聞く質問なので、志望先とのつながりを求めない。",
    )
    prior = "\n".join(prior_answers) or "なし"
    history = prior_history.strip() or "なし"
    already = _already_said(answer, prior_answers)
    one_sentence = len(_sentences(answer)) <= 1
    prompt = f"""仕事は1つ。今の回答を判定し、深掘りが必要なら質問まで書く。

具体性は、回答全体ではなく、今の質問が聞いた点で見る。
後ろにエピソードの説明が続いていても、聞かれた点が抽象なら vague にする。
回答が一文だけなら vague にする。
下の「すでに出た内容」に書いてある行動、結果、場面は聞かない。
今の質問が聞いた点が抽象でも、その中身がすでに出た内容で具体的なら、同じことを聞かない。
聞ける新しい一点が無ければ none にする。
q2 では、前の回答に作業が出ていても、なぜその役割になったかが今の回答に無ければ深掘りする。
q2 の深掘りは、なぜあなたはその役割になったのかを聞く。作業の聞き直しはしない。
q3 では、「この強みはエピソード内のどのような行動に表れていますか」と聞かない。
q3 では、前の回答に行動が出ていても、その行動から強みが導けなければ深掘りする。
q3 と q4 で具体的でないか、飛躍しているか、行動から強みが導けないときだけ、その箇所を回答の言葉で具体的に挙げる。
挙げた点に対して、「詳しく説明してください」と聞く。
「ここを詳しく説明してください」だけでは足りない。どの言葉が具体的でないか、どこが飛躍しているか、どの行動から強みが導けないかを質問文に書く。
q3 と q4 で、導けない点も、具体的でない点も、飛躍している点も無ければ、無理に質問しない。

判定の順:
1. 矛盾。今の回答が、ESまたは前の回答と食い違う。または、ESに無い行動や道具を、やったこととして書いている。
言い換え、要約、目指したことと結果が違うことだけでは矛盾にしない。
2. 具体的でない。今の質問について、次を満たさない。
{_concreteness_rule(question_id)}
3. どちらも無ければ none。
矛盾と、具体的でないことが同時にあるときは、contradiction だけを返す。

kind は contradiction、vague、none のいずれかだけを使う。
defect は、深掘りする理由を短く書く。20字から36字。です・ますは付けない。
「役割になった理由が分からない」「合格の基準が具体的でない」のように、質問の先頭に入れる言い切りにする。
none のときは空にする。
vague や contradiction という英語は、defect に書かない。

深掘りが必要なときだけ question を書く。質問は一つ。話し言葉にする。
question には defect を入れない。理由のあとに続く問いだけを書く。
- 矛盾なら、食い違っている箇所だけを聞き、「ですか」で終える。
- vague なら、{_vague_question_rule(question_id)}
- q2 の vague は、「なぜあなたはその役割になったのですか」と聞く。
- q3 の vague は、行動から強みが導けない点、具体的でなかったところ、飛躍しているところを挙げ、「詳しく説明してください」で終える。
- q4 の vague は、具体的でなかったところと飛躍しているところを挙げ、「詳しく説明してください」で終える。
- none のときは question を空にする。
span は、深掘りの対象になる一文を、今の回答から一字も変えず写す。none のときは空にする。
論理的思考力、再現性とは書かない。ESに無い人や道具は足さない。

今の質問ID:
{question_id}

今の質問:
{question}

{target}ES:
{es_text}

これまでの質問と回答:
{history}

すでに出た内容:
{already}

前の回答:
{prior}

今の回答:
{answer}

JSONを1つ書く。1文字目は {{ 、最後は }} 。説明は書かない。
矛盾のとき: {{"kind":"contradiction","defect":"","question":"","span":""}}
具体的でないとき: {{"kind":"vague","defect":"","question":"","span":""}}
問題ないとき: {{"kind":"none","defect":"","question":"","span":""}}
"""
    parsed: dict | None
    try:
        parsed = _json_object(gemini_json_text(prompt)[0])
    except Exception:
        parsed = None
    kind = _kind_from_parsed(parsed)
    followup = "" if parsed is None else str(parsed.get("question") or "").strip()
    span = "" if parsed is None else str(parsed.get("span") or "").strip()
    raw_reason = "" if parsed is None else str(parsed.get("defect") or "").strip()
    if one_sentence and kind == "none":
        # 一文だけの回答は、役割名や強みの名前だけで終わりやすい。
        kind = "vague"
    if kind not in {"contradiction", "vague"}:
        return None
    if not followup:
        if kind == "vague" and one_sentence:
            followup = _FALLBACK_VAGUE_QUESTIONS.get(question_id, "")
        if not followup:
            return None
    defect = _japanese_reason(kind, question_id, raw_reason, one_sentence)
    return {
        "kind": kind,
        "defect": defect,
        "question": _question_with_defect(defect, followup),
        "span": _answer_span(answer, span),
    }


def maybe_episode_deep_turn(
    question_id: str,
    es_text: str,
    answer: str,
    prior_answers: list[str] | None = None,
    question: str = "",
    prior_history: str = "",
    *,
    industry_name: str = "",
    job_title: str = "",
) -> dict | None:
    """本質問の回答に欠陥があれば、深掘りを1回分返す。深掘りの回答には足さない。"""
    if str(question_id).endswith("-d"):
        return None
    if scoring_provider() == "mock":
        return _mock_deep_turn(question_id, answer)
    judged = _llm_judge_episode(
        question_id,
        question,
        es_text,
        answer,
        prior_answers or [],
        prior_history,
        industry_name=industry_name,
        job_title=job_title,
    )
    if not judged:
        return None
    return {
        "question_id": f"{question_id}-d",
        "question": judged["question"],
        "span": judged["span"],
        "span_from": answer,
        "attempts": 1,
        "accepted": True,
        "answer": "",
        "defect": judged["defect"],
    }


# 志望動機の本質問。文言は固定し、ESごとには変えない。
MOTIVATION_FIXED_QUESTIONS = (
    ("q1", "なぜこの業界なのですか。"),
    ("q2", "なぜ弊社なのですか。"),
    ("q3", "なぜこの職種なのですか。"),
    ("q4", "5年後、10年後はどうなっていたいですか。"),
)

# 志望動機で、理由に原体験が無いときの種類。
_MOTIVATION_KIND_ALIASES = {
    "contradiction": "contradiction",
    "矛盾": "contradiction",
    "no_origin": "no_origin",
    "原体験がない": "no_origin",
    "理由が適切でない": "no_origin",
    "vague": "no_origin",
    "none": "none",
    "なし": "none",
}

_DEFAULT_MOTIVATION_REASONS = {
    "q1": "業界を志望する理由が原体験から導けない",
    "q2": "弊社を志望する理由が業界の話と区別できない",
    "q3": "職種を志望する理由が業界や会社の話と区別できない",
    "q4": "将来像が原体験とつながっていない",
}

_FALLBACK_MOTIVATION_QUESTIONS = {
    "q1": "その業界を志望する理由になった経験で、何が起きたのですか。",
    "q2": "業界ではなく、なぜ弊社なのですか。",
    "q3": "業界や会社ではなく、なぜこの職種なのですか。",
    "q4": "その将来像は、どの経験から来ているのですか。",
}


def motivation_fixed_turns(es_text: str) -> list[dict]:
    """志望動機の固定4問を、回答前の入れ物として返す。"""
    turns: list[dict] = []
    for question_id, question in MOTIVATION_FIXED_QUESTIONS:
        turns.append(
            {
                "question_id": question_id,
                "question": question,
                "span": "",
                "span_from": es_text,
                "attempts": 1,
                "accepted": True,
                "answer": "",
            }
        )
    return turns


def _motivation_reason_rule(question_id: str) -> str:
    """今の本質問について、理由が適切とみなす条件を返す。"""
    rules = {
        "q1": (
            "この業界を志望する理由があり、その理由が自分の原体験から導けること。"
            "「痛感した」「やりがいを感じた」「経験がある」だけで、何が起きて何をしたかが無ければ不足。"
            "業界の一般論だけで、自分の経験とのつながりが無ければ不足。"
        ),
        "q2": (
            "弊社を志望する理由があり、業界一般や職種一般の話と区別できること。"
            "その理由が自分の原体験とつながっていること。"
            "「貴社はデータを活用している」「貴社しかない」「高い水準で両立している」だけで、"
            "ESに無い会社の特徴なら不足ではなく矛盾として扱う。"
            "ESの志望内容を、会社がすでにやっていることとして言い換えただけなら不足。"
            "前の回答に原体験が出ていても、なぜ弊社なのかが今の回答に無ければ不足。"
        ),
        "q3": (
            "この職種を志望する理由があり、業界一般や会社一般の話と区別できること。"
            "その理由が自分の原体験から導けること。"
            "前の回答に原体験が出ていても、なぜこの職種なのかが今の回答に無ければ不足。"
        ),
        "q4": (
            "5年後10年後の姿があり、その将来像が自分の原体験やこれまでの理由とつながっていること。"
            "「専門家になりたい」「牽引したい」「最大化したい」だけで、経験とのつながりが無ければ不足。"
            "将来像の説明だけで、原体験が今の回答に無ければ不足。"
        ),
    }
    return rules.get(question_id, "質問への理由があり、その理由が原体験から導けること。")


def _motivation_followup_rule(question_id: str) -> str:
    """理由が適切でないときの深掘りで、聞く一点を返す。"""
    rules = {
        "q1": (
            "その業界を志望する理由になった経験で、何が起きて何をしたかを聞く。"
            "すでに書いた経験の言い直しではなく、理由から経験が導けない点を聞く。"
        ),
        "q2": (
            "業界ではなく、なぜ弊社なのかを聞く。"
            "前の回答に出た原体験そのものは聞き直さない。"
        ),
        "q3": (
            "業界や会社ではなく、なぜこの職種なのかを聞く。"
            "前の回答に出た原体験そのものは聞き直さない。"
        ),
        "q4": (
            "その将来像が、どの経験から来ているかを聞く。"
            "将来像の言い直しは求めない。"
        ),
    }
    return rules.get(question_id, "その理由になった原体験を聞く。すでに出た経験は聞き直さない。")


def _motivation_kind_from_parsed(parsed: dict | None) -> str:
    """志望動機の返答から、矛盾か、原体験が無いかを取る。"""
    if parsed is None:
        return "none"
    raw_kind = str(parsed.get("kind") or "").strip()
    if raw_kind:
        kind = _MOTIVATION_KIND_ALIASES.get(raw_kind, "")
        if kind in {"contradiction", "no_origin", "none"}:
            return kind
    raw_defect = str(parsed.get("defect") or "").strip()
    kind = _MOTIVATION_KIND_ALIASES.get(raw_defect, "")
    if kind in {"contradiction", "no_origin", "none"}:
        return kind
    if not raw_defect:
        return "none"
    if "矛盾" in raw_defect or "食い違" in raw_defect:
        return "contradiction"
    return "no_origin"


def _motivation_reason(kind: str, question_id: str, raw_reason: str) -> str:
    """志望動機の欠陥理由を、日本語の一文にする。"""
    reason = str(raw_reason or "").strip()
    if reason and reason not in _MOTIVATION_KIND_ALIASES:
        return _concise_defect(reason)
    if kind == "contradiction":
        return "回答がESまたは前の回答と矛盾している"
    return _DEFAULT_MOTIVATION_REASONS.get(question_id, "質問への理由に原体験が無い")


def _motivation_origin_scenes(es_text: str) -> list[str]:
    """ESの原体験から、場面の手がかりを取る。"""
    scenes: list[str] = []
    for sentence in _sentences(es_text):
        # 志望理由や入社後の文は、原体験の場面にしない。
        if any(token in sentence for token in ("志望する", "入社後", "目指す", "からだ")):
            continue
        # 「ではなく」を場面と取り違えないよう、「では、」だけを見る。
        for match in re.findall(r"([^\s、。]{2,16})では、", sentence):
            if match not in scenes:
                scenes.append(match)
            head = match.split("の")[0]
            if head and head not in scenes:
                scenes.append(head)
    return scenes


def _has_motivation_origin(answer: str, es_text: str) -> bool:
    """今の回答に、ESの原体験の場面があるかを返す。"""
    scenes = _motivation_origin_scenes(es_text)
    if not scenes:
        return True
    return any(scene in (answer or "") for scene in scenes)


def _invented_company_span(answer: str, es_text: str) -> str:
    """ESに無い会社の事実を述べている一文を返す。"""
    for sentence in _sentences(answer):
        if "貴社" not in sentence or sentence in es_text:
            continue
        asserts_company = re.search(
            r"貴社.{0,30}(は|には|では|が).{0,80}(している|しています|ある|あります|整って|注力|両立|管理)",
            sentence,
        ) or re.search(
            r"貴社の.{0,24}(では|には|は).{0,80}(している|しています|ある|あります|整って|管理)",
            sentence,
        )
        if asserts_company:
            return sentence
    return ""


def _es_has_company_facts(es_text: str) -> bool:
    """ESに、会社固有の事実があるかを返す。"""
    return any(token in (es_text or "") for token in ("貴社", "御社"))


def _llm_judge_motivation(
    question_id: str,
    question: str,
    es_text: str,
    answer: str,
    prior_answers: list[str],
    prior_history: str = "",
    *,
    industry_name: str = "",
    job_title: str = "",
) -> dict | None:
    """矛盾か、理由に原体験が無いかを判定し、必要なら深掘りの質問まで返す。"""
    target = _target_block(
        industry_name,
        job_title,
        "質問の「この業界」「弊社」「この職種」が何を指すかを、この志望先から読み取る。"
        "理由が志望先と明らかにずれていれば、質問とずれた理由として扱う。",
    )
    prior = "\n".join(prior_answers) or "なし"
    history = prior_history.strip() or "なし"
    already = _already_said(answer, prior_answers)
    prompt = f"""仕事は1つ。今の回答を判定し、深掘りが必要なら質問まで書く。

判定の順:
1. 矛盾。今の回答が、ESまたは前の回答と矛盾する。または、ESに無い経験や会社の事実を、あったこととして書いている。
「貴社は〜している」「貴社には〜がある」と、ESに無い会社の制度、実績、強みを書いたら矛盾。
ESの志望内容を、会社がすでに実施していることとして書いたら矛盾。
言い換えや要約だけでは矛盾にしない。
2. 理由が適切でない。今の質問について、次を満たさない。
{_motivation_reason_rule(question_id)}
理由が一般論だけ、または質問とずれた理由だけなら、原体験が無いとみなす。
原体験の言葉が回答にあっても、今の質問への理由がその経験から導けなければ no_origin。
3. どちらも無ければ none。
矛盾と、原体験が無いことが同時にあるときは、contradiction だけを返す。

下の「すでに出た内容」に書いてある経験そのものは聞き直さない。
ただし、今の質問への理由が、その経験から導けない、または質問とずれているなら深掘りする。
前の回答に原体験が出ていることだけでは、none にしない。
聞ける新しい一点が無ければ none にする。

kind は contradiction、no_origin、none のいずれかだけを使う。
defect は、深掘りする理由を短く書く。20字から36字。です・ますは付けない。
「ESに無い会社の事実を書いている」「将来像が原体験とつながっていない」のように、質問の先頭に入れる言い切りにする。
none のときは空にする。
contradiction や no_origin という英語は、defect に書かない。

深掘りが必要なときだけ question を書く。質問は一つ。話し言葉で、「ですか」で終える。
question には defect を入れない。理由のあとに続く問いだけを書く。
- 矛盾なら、矛盾している箇所だけを聞く。
- no_origin なら、{_motivation_followup_rule(question_id)}
- none のときは question を空にする。
span は、深掘りの対象になる一文を、今の回答から一字も変えず写す。none のときは空にする。
論理的思考力、再現性とは書かない。ESに無い経験や会社の事実は足さない。

今の質問ID:
{question_id}

今の質問:
{question}

{target}ES:
{es_text}

これまでの質問と回答:
{history}

すでに出た内容:
{already}

前の回答:
{prior}

今の回答:
{answer}

JSONを1つ書く。1文字目は {{ 、最後は }} 。説明は書かない。
矛盾のとき: {{"kind":"contradiction","defect":"","question":"","span":""}}
原体験が無いとき: {{"kind":"no_origin","defect":"","question":"","span":""}}
問題ないとき: {{"kind":"none","defect":"","question":"","span":""}}
"""
    parsed: dict | None
    try:
        parsed = _json_object(gemini_json_text(prompt)[0])
    except Exception:
        parsed = None
    kind = _motivation_kind_from_parsed(parsed)
    followup = "" if parsed is None else str(parsed.get("question") or "").strip()
    span = "" if parsed is None else str(parsed.get("span") or "").strip()
    raw_reason = "" if parsed is None else str(parsed.get("defect") or "").strip()
    company_span = _invented_company_span(answer, es_text)
    origin_ok = _has_motivation_origin(answer, es_text)
    # LLM が none でも、ESに無い会社の事実は矛盾として残す。
    if company_span:
        if kind != "contradiction" or not followup:
            followup = followup if kind == "contradiction" and followup else "その会社の取り組みは、どこで知ったのですか。"
            raw_reason = raw_reason if kind == "contradiction" and raw_reason else "ESに無い会社の事実を書いている"
        kind = "contradiction"
        span = company_span
    elif not origin_ok:
        # 原体験の場面が今の回答に無ければ、LLM が none でも深掘りする。
        kind = "no_origin"
        raw_reason = raw_reason if raw_reason and raw_reason not in _MOTIVATION_KIND_ALIASES else ""
        followup = followup or _FALLBACK_MOTIVATION_QUESTIONS.get(question_id, "")
    elif question_id == "q2" and kind == "none" and not _es_has_company_facts(es_text):
        # ESに会社の事実が無いとき、業界の話だけでは弊社の理由にならない。
        kind = "no_origin"
        raw_reason = _DEFAULT_MOTIVATION_REASONS["q2"]
        followup = _FALLBACK_MOTIVATION_QUESTIONS["q2"]
        span = _answer_span(answer, span)
    if kind not in {"contradiction", "no_origin"}:
        return None
    if not followup:
        if kind == "contradiction":
            followup = "その点は、ESのどこにありますか。"
        else:
            followup = _FALLBACK_MOTIVATION_QUESTIONS.get(question_id, "")
        if not followup:
            return None
    defect = _motivation_reason(kind, question_id, raw_reason)
    return {
        "kind": kind,
        "defect": defect,
        "question": _question_with_defect(defect, followup),
        "span": _answer_span(answer, span),
    }


def maybe_motivation_deep_turn(
    question_id: str,
    es_text: str,
    answer: str,
    prior_answers: list[str] | None = None,
    question: str = "",
    prior_history: str = "",
    *,
    industry_name: str = "",
    job_title: str = "",
) -> dict | None:
    """本質問の回答に欠陥があれば、深掘りを1回分返す。深掘りの回答には足さない。"""
    if str(question_id).endswith("-d"):
        return None
    if scoring_provider() == "mock":
        return _mock_deep_turn(question_id, answer)
    judged = _llm_judge_motivation(
        question_id,
        question,
        es_text,
        answer,
        prior_answers or [],
        prior_history,
        industry_name=industry_name,
        job_title=job_title,
    )
    if not judged:
        return None
    return {
        "question_id": f"{question_id}-d",
        "question": judged["question"],
        "span": judged["span"],
        "span_from": answer,
        "attempts": 1,
        "accepted": True,
        "answer": "",
        "defect": judged["defect"],
    }
