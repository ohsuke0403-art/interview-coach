"""本質問1問と、あれば深掘りを1つの採点単位にまとめる。

採点単位は {"base": やり取り, "deep": やり取り か None} の形。
やり取りは {"question": 質問文, "answer": 回答文} を持つ。
"""

from __future__ import annotations


def _question(turn: dict) -> str:
    return str(turn.get("question") or "")


def _answer(turn: dict) -> str:
    return str(turn.get("answer") or "").strip()


def unit_question_text(unit: dict) -> str:
    """採点に渡す質問文。深掘りがあるときは本質問のあとに足す。"""
    text = _question(unit["base"])
    deep = unit.get("deep")
    if deep:
        text += "\n深掘り: " + _question(deep)
    return text


def unit_answer_text(unit: dict) -> str:
    """採点に渡す回答文。深掘りがあるときは本回答のあとに足す。"""
    text = _answer(unit["base"])
    deep = unit.get("deep")
    if deep:
        text += "\n" + _answer(deep)
    return text


def history_text(units: list[dict]) -> str:
    """2問目以降の採点が参照する、これまでの質問と回答。"""
    blocks = []
    for index, unit in enumerate(units, start=1):
        lines = [
            f"問{index} 質問: {_question(unit['base'])}",
            f"問{index} 回答: {_answer(unit['base'])}",
        ]
        deep = unit.get("deep")
        if deep:
            lines.append(f"問{index} 深掘り質問: {_question(deep)}")
            lines.append(f"問{index} 深掘り回答: {_answer(deep)}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)
