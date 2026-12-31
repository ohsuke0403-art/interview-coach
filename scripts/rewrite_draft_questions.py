"""調整用のエピソードと志望動機の下書きについて、回答を書き、必要なときだけ深掘りを足す。"""

from __future__ import annotations
import json
import sys
from pathlib import Path
from dotenv import load_dotenv

sys.path.append(str(Path(__file__).resolve().parents[1]))

from graph.chain_questions import (
    episode_fixed_turns,
    maybe_episode_deep_turn,
    maybe_motivation_deep_turn,
    motivation_fixed_turns,
    _sentences,
)
from providers import gemini_json_text

ROOT = Path(__file__).resolve().parents[1]
DRAFTS = ROOT / "eval_fixtures" / "chain_drafts"
ES = ROOT / "eval_fixtures" / "es"
LEDGER = ROOT / "eval_fixtures" / "es_ids.json"
load_dotenv(ROOT / ".env")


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


def _history_before(draft: dict, question_id: str) -> str:
    """この質問より前の、確定した質問と回答を時系列で返す。"""
    lines: list[str] = []
    for turn in draft.get("turns", []):
        if turn.get("question_id") == question_id:
            break
        question = str(turn.get("question") or "").strip()
        answer = str(turn.get("answer") or "").strip()
        if not question or not answer:
            continue
        lines.append(f"質問: {question}")
        lines.append(f"回答: {answer}")
    return "\n".join(lines) or "なし"


def rewrite_episode_answer(
    span: str,
    question: str,
    es_text: str,
    history: str,
    deep: bool,
    question_id: str = "",
    defect: str = "",
) -> str:
    """エピソードの本質問か深掘りに、最初の一文で答える。"""
    if deep:
        depth_line = (
            "この質問は深掘りである。指摘された一点だけに答える。"
            "答えは ES とこれまでの回答の範囲に限る。"
            "模試、類題、面積計算のように、ES に無い作業は足さない。"
            "ログ、監視、端末、会議など、ES に無い仕組みも書かない。"
        )
        kind_line = "深掘りなら、指摘された矛盾か、具体的でなかった箇所に、最初の一文で答える。"
    elif question_id == "q3":
        depth_line = (
            "この質問は強みを聞いている。強みと、その強みが出た行動まで書く。"
            "入社後の話は書かない。入社後は次の質問で聞く。"
        )
        kind_line = "強みの質問なら、強みと、その強みが出た行動に先に答える。"
    else:
        depth_line = "この質問は本質問である。続きは ES の範囲で、質問の答えになる順に書いてよい。"
        kind_line = "本質問なら、苦労と行動、役割、強み、入社後の使い方の、聞かれたことに先に答える。"
    prompt = f"""仕事は1つ。今の質問に、最初の一文で直接答える。

手順を番号順に行う。
1. 今の質問が、本質問4つのどれか、矛盾の深掘りか、具体的でないことへの深掘りかを決める。
2. これまでの質問と回答、ES を読む。ES に無い出来事は足さない。
3. 最初の一文を、質問への結論にする。句点まで50字以内。質問が聞いたことに先に答える。
4. {depth_line}
5. {kind_line}
6. 続きは100字以上。ES と矛盾しない。質問が聞いていない人は足さない。実在の個人名や勤務先の数値は入れない。再現性、論理的思考力という語は使わない。
7. JSON だけを返す。

これまでの質問と回答:
{history}

ES:
{es_text}

今の質問:
{question}

指摘された点:
{defect or "なし"}

質問が触れている箇所:
{span}

上の質問への答えを、JSON で1つ書く。1文字目は {{ 、最後は }} 。説明は書かない。
{{"answer":""}}
"""
    text, _model = gemini_json_text(prompt)
    answer = str(_json_object(text).get("answer") or "").strip()
    return answer


def rewrite_episode_draft(draft: dict, es_text: str, turn_path: Path) -> None:
    """固定4問を順に出し、矛盾か具体的でないときだけ深掘りを1回足す。"""
    draft["turns"] = episode_fixed_turns(es_text)
    draft["note"] = "採点前の下書き。本質問は固定4問。深掘りは矛盾か具体的でないときだけ、各1回。"
    index = 0
    while index < len(draft["turns"]):
        turn = draft["turns"][index]
        question_id = turn["question_id"]
        deep = str(question_id).endswith("-d")
        if not deep:
            # 本質問の文言は固定のまま使う。
            turn["span"] = ""
            turn["span_from"] = es_text
        history = _history_before(draft, question_id)
        turn["answer"] = rewrite_episode_answer(
            turn.get("span") or "",
            turn["question"],
            es_text,
            history,
            deep,
            question_id,
            str(turn.get("defect") or ""),
        )
        if deep and len(_sentences(turn["answer"])) <= 1:
            # 深掘りの答えが一文だけなら、同じ質問でもう一度書かせる。
            turn["answer"] = rewrite_episode_answer(
                turn.get("span") or "",
                turn["question"],
                es_text,
                history,
                deep,
                question_id,
                str(turn.get("defect") or ""),
            )
            turn["attempts"] = 2
        else:
            turn["attempts"] = 1
        turn["accepted"] = True
        print(turn["question_id"], turn["question"], turn["answer"])
        draft["turns"][index] = turn
        turn_path.write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")
        if not deep:
            prior = [
                str(item.get("answer") or "")
                for item in draft["turns"][:index]
                if str(item.get("answer") or "").strip()
            ]
            # 深掘りを足すかどうかは、質問側で決める。
            deep_turn = maybe_episode_deep_turn(
                question_id,
                es_text,
                turn["answer"],
                prior,
                turn["question"],
                history,
            )
            if deep_turn:
                draft["turns"].insert(index + 1, deep_turn)
        index += 1
        turn_path.write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")


def rewrite_motivation_answer(
    span: str,
    question: str,
    es_text: str,
    history: str,
    deep: bool,
    defect: str = "",
) -> str:
    """志望動機の本質問か深掘りに、最初の一文で答える。"""
    if deep:
        depth_line = (
            "この質問は深掘りである。指摘された矛盾か、原体験が無い点に答える。"
            "答えは ES とこれまでの回答の範囲に限る。ES に無い経験や会社の事実は足さない。"
        )
        kind_line = "深掘りなら、指摘された一点に、最初の一文で答える。"
    else:
        depth_line = (
            "この質問は本質問である。聞かれた理由を先に書き、根拠は ES にある原体験から取る。"
        )
        kind_line = "本質問なら、業界、弊社、職種、将来像の、聞かれたことに先に答える。"
    prompt = f"""仕事は1つ。今の質問に、最初の一文で直接答える。

手順を番号順に行う。
1. 今の質問が、本質問4つのどれか、矛盾の深掘りか、原体験が無いことへの深掘りかを決める。
2. これまでの質問と回答、ES を読む。ES に無い出来事は足さない。
3. 最初の一文を、質問への結論にする。句点まで50字以内。質問が聞いたことに先に答える。
4. {depth_line}
5. {kind_line}
6. 続きは100字以上。ES と矛盾しない。質問が聞いていない人は足さない。実在の個人名や勤務先の数値は入れない。再現性、論理的思考力という語は使わない。
7. JSON だけを返す。

これまでの質問と回答:
{history}

ES:
{es_text}

今の質問:
{question}

指摘された点:
{defect or "なし"}

質問が触れている箇所:
{span}

上の質問への答えを、JSON で1つ書く。1文字目は {{ 、最後は }} 。説明は書かない。
{{"answer":""}}
"""
    text, _model = gemini_json_text(prompt)
    answer = str(_json_object(text).get("answer") or "").strip()
    return answer


def rewrite_motivation_draft(draft: dict, es_text: str, turn_path: Path) -> None:
    """固定4問を順に出し、矛盾か原体験が無いときだけ深掘りを1回足す。"""
    draft["turns"] = motivation_fixed_turns(es_text)
    draft["note"] = "採点前の下書き。本質問は固定4問。深掘りは矛盾か原体験が無いときだけ、各1回。"
    index = 0
    while index < len(draft["turns"]):
        turn = draft["turns"][index]
        question_id = turn["question_id"]
        deep = str(question_id).endswith("-d")
        if not deep:
            # 本質問の文言は固定のまま使う。
            turn["span"] = ""
            turn["span_from"] = es_text
        history = _history_before(draft, question_id)
        turn["answer"] = rewrite_motivation_answer(
            turn.get("span") or "",
            turn["question"],
            es_text,
            history,
            deep,
            str(turn.get("defect") or ""),
        )
        if deep and len(_sentences(turn["answer"])) <= 1:
            # 深掘りの答えが一文だけなら、同じ質問でもう一度書かせる。
            turn["answer"] = rewrite_motivation_answer(
                turn.get("span") or "",
                turn["question"],
                es_text,
                history,
                deep,
                str(turn.get("defect") or ""),
            )
            turn["attempts"] = 2
        else:
            turn["attempts"] = 1
        turn["accepted"] = True
        print(turn["question_id"], turn["question"], turn["answer"])
        draft["turns"][index] = turn
        turn_path.write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")
        if not deep:
            prior = [
                str(item.get("answer") or "")
                for item in draft["turns"][:index]
                if str(item.get("answer") or "").strip()
            ]
            # 深掘りを足すかどうかは、質問側で決める。
            deep_turn = maybe_motivation_deep_turn(
                question_id,
                es_text,
                turn["answer"],
                prior,
                turn["question"],
                history,
            )
            if deep_turn:
                draft["turns"].insert(index + 1, deep_turn)
        index += 1
        turn_path.write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    ledger = json.loads(LEDGER.read_text(encoding="utf-8"))
    allowed = set(ledger["adjust"])
    wanted = sys.argv[1:] or sorted(allowed)
    unknown = [es_id for es_id in wanted if es_id not in allowed]
    if unknown:
        raise SystemExit(f"調整用以外は開かない: {', '.join(unknown)}")
    for es_id in wanted:
        es_path = ES / f"{es_id}.json"
        es = json.loads(es_path.read_text(encoding="utf-8"))
        turn_path = DRAFTS / f"{es_id}.json"
        draft = json.loads(turn_path.read_text(encoding="utf-8"))
        draft["ES"] = es["text"]
        draft["mode"] = es["mode"]
        if es["mode"] == "motivation":
            rewrite_motivation_draft(draft, es["text"], turn_path)
            continue
        if es["mode"] != "episode":
            print(f"{es_id} は対象外なので、今は書き直さない")
            continue
        rewrite_episode_draft(draft, es["text"], turn_path)


if __name__ == "__main__":
    main()
