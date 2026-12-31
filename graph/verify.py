"""verify.py"""
from __future__ import annotations
import unicodedata
import re
#episode,mtoivation_textは事前に人間が入れた文章、answerはユーザー面接練習中の文章、evidenceはAIの出力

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

def check_episode_id(episode_id: str,episode: dict[str, str]) -> bool:
    """episode_idが有効かをチェックする。"""
    return episode_id == episode["id"]

def motivation_draft(motivation_text: str, user_answer: str) -> bool:
    """登録した志望動機の正本がユーザーの回答に含まれているかをチェックする。"""
    return normalize_text(motivation_text) in normalize_text(user_answer)
