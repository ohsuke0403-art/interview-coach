"""5問の面接台本を Profile から組み立てる。"""

from __future__ import annotations

from schemas_coach import Profile


def build_questions(profile: Profile) -> list[dict]:
    company = profile.company_name
    job_title = profile.job_title
    return [
        {
            "question_id": "q1",
            "intent": "motivation",
            "text": f"{company}の{job_title}を志望する理由を、下書きの範囲で話してください。",
        },
        {
            "question_id": "q2",
            "intent": "episode_intro",
            "text": "登録したガクチカについて、面接で話す想定で説明してください。",
        },
        {
            "question_id": "q3",
            "intent": "episode_deep",
            "text": "その経験で直面した困難と、あなたが取った行動を具体的に話してください。",
        },
        {
            "question_id": "q4",
            "intent": "episode_learning",
            "text": "その経験から得た学びと、別の場でも再現できるかを話してください。",
        },
        {
            "question_id": "q5",
            "intent": "reverse_question",
            "text": "面接官への逆質問を2つ考えてください。",
        },
    ]
