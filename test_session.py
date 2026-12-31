"""本質問4問と深掘りで進む面接セッションの unittest。"""

from __future__ import annotations

import os
import unittest
from datetime import date
from pathlib import Path

os.environ["FORCE_MOCK"] = "1"

from graph.session import close_session, start_session, submit_answer
from schemas_coach import Profile

EXAMPLE_JSON = Path(__file__).resolve().parent / "profiles" / "example.json"

# 句点「。」があるので、mock では深掘りが出ない
LONG_ANSWER = (
    "大学のプログラミングサークルで代表を務め、"
    "メンバー10人の勉強会を月2回開催しました。"
    "準備と振り返りを仕組みにして、参加率を上げました。"
    "この経験を御社のデータ分析業務でも活かしたいです。"
    "具体的には、伝票集計の自動化で作業時間を半分にしました。"
)


class SessionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.profile = Profile.model_validate_json(
            EXAMPLE_JSON.read_text(encoding="utf-8")
        )

    def _run_four_answers(self, profile: Profile) -> dict:
        session = start_session(profile)
        for _ in range(4):
            submit_answer(session, LONG_ANSWER)
        return session

    def test_start_session(self) -> None:
        session = start_session(self.profile)
        self.assertEqual(session["index"], 0)
        self.assertEqual(
            [q["question_id"] for q in session["questions"]],
            ["q1", "q2", "q3", "q4"],
        )
        self.assertEqual(session["questions"][0]["text"], "なぜこの業界なのですか。")
        self.assertEqual(session["answers"], [])

    def test_reject_short_answer(self) -> None:
        session = start_session(self.profile)
        with self.assertRaises(ValueError):
            submit_answer(session, "短い回答")
        self.assertEqual(session["index"], 0)
        self.assertEqual(session["answers"], [])

    def test_four_submits_reach_index_4(self) -> None:
        session = start_session(self.profile)
        self.assertGreaterEqual(len(LONG_ANSWER), 100)

        results = []
        for _ in range(4):
            result = submit_answer(session, LONG_ANSWER)
            results.append(result)

        self.assertEqual(session["index"], 4)
        self.assertEqual(len(session["questions"]), 4)
        self.assertEqual(len(session["answers"]), 4)
        for result in results:
            # LONG_ANSWER は mock の引用文を含むので、採点が通る
            self.assertEqual(result["status"], "question_completed")

    def test_mock_deep_dive_then_next_base_question(self) -> None:
        """句点のない回答のあとは深掘りが1回だけ入り、次の本質問へ進む。"""
        session = start_session(self.profile)
        submit_answer(session, "あ" * 120)
        self.assertEqual(session["questions"][session["index"]]["question_id"], "q1-d")
        submit_answer(session, "い" * 120)
        self.assertEqual(session["questions"][session["index"]]["question_id"], "q2")

    def test_close_session_summary_and_tasks(self) -> None:
        """4回答から summary と tasks を作る。due_date は文字列の日付。"""
        today = date(2026, 10, 8)
        session = self._run_four_answers(self.profile)

        summary, tasks = close_session(session, self.profile, today)
        self.assertEqual(len(summary["overalls"]), 4)
        self.assertEqual(
            summary["average"],
            sum(summary["overalls"]) / 4,
        )
        # タスク数の上限は、質問数とは関係なく5件
        self.assertGreaterEqual(len(tasks), 3)
        self.assertLessEqual(len(tasks), 5)
        for task in tasks:
            self.assertIn("type", task)
            self.assertIn("title", task)
            self.assertIn("due_date", task)
            self.assertIn("estimated_minutes", task)
            self.assertIsInstance(task["due_date"], str)
            # YYYY-MM-DD 形式であること
            self.assertEqual(date.fromisoformat(task["due_date"]).isoformat(), task["due_date"])

    def test_close_session_trims_tasks_when_weekly_minutes_small(self) -> None:
        """weekly_minutes を小さくするとタスクの件数が減る。"""
        today = date(2026, 10, 8)
        session = self._run_four_answers(self.profile)

        wide = self.profile.model_copy(update={"weekly_minutes": 180})
        tight = self.profile.model_copy(update={"weekly_minutes": 60})

        _, tasks_wide = close_session(session, wide, today)
        _, tasks_tight = close_session(session, tight, today)

        self.assertGreaterEqual(len(tasks_wide), 3)
        self.assertGreaterEqual(len(tasks_tight), 3)
        self.assertLess(len(tasks_tight), len(tasks_wide))


if __name__ == "__main__":
    unittest.main()
