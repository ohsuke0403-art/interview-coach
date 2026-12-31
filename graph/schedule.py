from __future__ import annotations

from datetime import date, timedelta

def today_after_interval(today: date, days_after: int = 1) -> date:
    return today + timedelta(days_after)

def due_date(task_type:str, today: date) -> date:
    """宿題の種類ごとに、今日から数えた期限を返す。"""
    if task_type == "drill_short":
        return today_after_interval(today,1)
    elif task_type == "outline_episode":
        return today_after_interval(today,2)
    elif task_type == "motivation_hook":
        return today_after_interval(today,3)
    elif task_type == "reverse_question_prep":
        return today_after_interval(today,3)
    elif task_type == "retry_question":
        return today_after_interval(today,1)
