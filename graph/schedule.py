from __future__ import annotations

from datetime import date, timedelta

def today_after_interval(today: date, days_after: int = 1) -> date:
    return today + timedelta(days_after)

def due_date(task_type:str, today: date, interview_date: date | None) -> date:
    if task_type == "drill_short":
        return today_after_interval(today,1)
    elif task_type == "outline_episode":
        return today_after_interval(today,2)
    elif task_type == "motivation_hook":
        return today_after_interval(today,3)
    elif task_type == "reverse_question_prep":
        if interview_date is None:
            return today+timedelta(days=3)
        target_date = interview_date - timedelta(days=5)
        return target_date if target_date > today else today_after_interval(today,1)
    elif task_type == "retry_question":
        if interview_date is None:
            return today_after_interval(today,1)
        target_date = interview_date - timedelta(days=3)
        return target_date if target_date > today else today_after_interval(today,1)



    