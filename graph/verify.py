"""verify.py"""
from __future__ import annotations
import unicodedata
import re
# answer はユーザーが面接練習中に答えた文章、evidence は AI の出力

def normalize_text(s: str) -> str:
    """前後trim、空白連続を1つに、NFKC（全角半角の最小ルール）。"""
    s = unicodedata.normalize("NFKC", s).strip()
    return re.sub(r"\s+", " ", s)

def check_evidence_in_answer(evidences: list[str], user_answer: str) -> bool:
    """証拠が回答に含まれているかをチェックする。"""
    for evidence in evidences:
        if normalize_text(evidence) in normalize_text(user_answer):
            return True
    return False
