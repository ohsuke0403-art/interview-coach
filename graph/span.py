from __future__ import annotations

def pick_span(text: str, span_length: int = 20) -> str:
    """本文から質問へそのまま入れる一節を区切る。"""
    body = "".join(text.split())
    if not body:
        return ""
    if len(body) <= span_length:
        return body
    end = body.find("。")
    if 0 < end < 50:
        return body[:end + 1]
    return body[:span_length]

def contain_span(question: str, span: str) -> bool:
    """質問に一節が含まれているかどうかを判定する。空の場合も失敗"""
    span_text = "".join(span.split())
    if not span_text:
        return False
    question_text = "".join(question.split())
    return span_text in question_text
    
