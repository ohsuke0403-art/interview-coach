"""本質問4問と深掘りで進む面接セッションの unittest。"""

from __future__ import annotations

import os
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

os.environ["FORCE_MOCK"] = "1"

from graph import session as session_module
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

    def test_deep_dive_defers_scoring_and_scores_together(self) -> None:
        """深掘りが出たら採点を待ち、深掘りの回答と合わせて1回だけ採点する。"""
        session = start_session(self.profile)
        base_question = session["questions"][0]["text"]

        with patch.object(
            session_module, "build_coach_graph", wraps=session_module.build_coach_graph
        ) as build:
            self.assertIsNone(submit_answer(session, "あ" * 120))
            build.assert_not_called()
            self.assertIsNone(session["answers"][0]["result"])

            deep_question = session["questions"][1]["text"]
            result = submit_answer(session, LONG_ANSWER)
            build.assert_called_once()

        self.assertEqual(result["user_answer"], "あ" * 120 + "\n" + LONG_ANSWER)
        self.assertEqual(result["question_text"], f"{base_question}\n深掘り: {deep_question}")
        self.assertEqual(result["history_text"], "")
        # 点数は本回答の行にだけ残る
        self.assertEqual(session["answers"][0]["result"], result)
        self.assertIsNone(session["answers"][1]["result"])

        # 次の本質問の採点には、深掘りを含むこれまでのやり取りが渡る
        second = submit_answer(session, LONG_ANSWER)
        self.assertIn("問1 回答: " + "あ" * 120, second["history_text"])
        self.assertIn(f"問1 深掘り回答: {LONG_ANSWER}", second["history_text"])

    def test_deep_dive_judge_gets_only_earlier_answers(self) -> None:
        """深掘りの判定に渡す前の回答には、今の回答を含めない。"""
        session = start_session(self.profile)
        submit_answer(session, LONG_ANSWER)
        current = "い" * 120 + "。"
        with patch.object(
            session_module, "maybe_motivation_deep_turn", return_value=None
        ) as judge:
            submit_answer(session, current)
        args = judge.call_args.args
        self.assertEqual(args[3], [LONG_ANSWER])
        self.assertIn(f"問1 回答: {LONG_ANSWER}", args[5])

    def test_failed_scoring_keeps_session_unchanged(self) -> None:
        """採点が失敗しても、同じ質問に答え直せる。"""
        session = start_session(self.profile)
        submit_answer(session, "あ" * 120)
        with patch.object(session_module, "build_coach_graph", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                submit_answer(session, LONG_ANSWER)
        self.assertEqual(session["index"], 1)
        self.assertEqual(len(session["answers"]), 1)
        self.assertIsNone(session["answers"][0]["result"])
        self.assertIsNotNone(submit_answer(session, LONG_ANSWER))

    def test_close_session_counts_one_score_per_base_question(self) -> None:
        """全問で深掘りが出ても、まとめの点数は本質問の4つになる。"""
        session = start_session(self.profile)
        for _ in range(8):
            submit_answer(session, "あ" * 120)
        self.assertEqual(session["index"], 8)
        summary, tasks = close_session(session, date(2026, 10, 8))
        self.assertEqual(len(summary["overalls"]), 4)
        self.assertEqual(len(summary["axis_values"]), 4)
        self.assertEqual(tasks[0]["question_id"], "q1")

    def test_close_session_summary_and_tasks(self) -> None:
        """4回答から summary と tasks を作る。due_date は文字列の日付。"""
        today = date(2026, 10, 8)
        session = self._run_four_answers(self.profile)

        summary, tasks = close_session(session, today)
        self.assertEqual(len(summary["overalls"]), 4)
        self.assertEqual(
            summary["average"],
            sum(summary["overalls"]) / 4,
        )
        # mock では credibility が弱いので、その宿題と共通の宿題で3件になる
        self.assertEqual(
            [task["type"] for task in tasks],
            ["outline_episode", "motivation_hook", "drill_short"],
        )
        for task in tasks:
            self.assertIn("type", task)
            self.assertIn("title", task)
            self.assertIn("due_date", task)
            self.assertIsInstance(task["due_date"], str)
            # YYYY-MM-DD 形式であること
            self.assertEqual(date.fromisoformat(task["due_date"]).isoformat(), task["due_date"])

    def test_close_session_puts_retry_first(self) -> None:
        """検証を通らなかった問があると、再回答の宿題が先頭に入る。"""
        session = start_session(self.profile)
        for _ in range(4):
            submit_answer(session, "あ" * 120 + "。")
        _, tasks = close_session(session, date(2026, 10, 8))
        self.assertEqual(tasks[0]["type"], "retry_question")
        self.assertEqual(tasks[0]["title"], "質問1 にもう一度回答する")


if __name__ == "__main__":
    unittest.main()
