"""本質問4問と深掘りで進む面接セッションの unittest。"""

from __future__ import annotations

import os
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["FORCE_MOCK"] = "1"

from graph import session as session_module
from graph.session import close_session, score_ready_units, start_session, submit_answer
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
        score_ready_units(session)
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

        for _ in range(4):
            submit_answer(session, LONG_ANSWER)
            # 送信の時点では、まだ点数を付けない
            self.assertIsNone(session["answers"][-1]["result"])

        self.assertEqual(session["index"], 4)
        self.assertEqual(len(session["questions"]), 4)
        self.assertEqual(len(session["answers"]), 4)
        score_ready_units(session)
        for row in session["answers"]:
            # LONG_ANSWER は mock の引用文を含むので、採点が通る
            self.assertEqual(row["result"]["status"], "question_completed")
            self.assertEqual(row["result"]["draft_score"]["overall"], 13)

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
            submit_answer(session, "あ" * 120)
            self.assertEqual(score_ready_units(session), [])
            build.assert_not_called()
            self.assertIsNone(session["answers"][0]["result"])

            deep_question = session["questions"][1]["text"]
            submit_answer(session, LONG_ANSWER)
            scored = score_ready_units(session)
            build.assert_called_once()

        self.assertEqual(scored, ["q1"])
        result = session["answers"][0]["result"]
        self.assertEqual(result["user_answer"], "あ" * 120 + "\n" + LONG_ANSWER)
        self.assertEqual(result["question_text"], f"{base_question}\n深掘り: {deep_question}")
        self.assertEqual(result["history_text"], "")
        # 点数は本回答の行にだけ残る
        self.assertIsNone(session["answers"][1]["result"])

        # 次の本質問の採点には、深掘りを含むこれまでのやり取りが渡る
        submit_answer(session, LONG_ANSWER)
        score_ready_units(session)
        second = session["answers"][2]["result"]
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
        # 前の問の採点がまだなら、履歴は空でもよい。採点後なら前の回答が入る
        score_ready_units(session)
        with patch.object(
            session_module, "maybe_motivation_deep_turn", return_value=None
        ) as judge:
            submit_answer(session, "う" * 120 + "。")
        args = judge.call_args.args
        self.assertEqual(args[3], [LONG_ANSWER, current])
        self.assertIn(f"問1 回答: {LONG_ANSWER}", args[5])

    def test_failed_scoring_marks_question_failed(self) -> None:
        """採点が失敗しても、回答は残り、失敗として記録する。"""
        session = start_session(self.profile)
        submit_answer(session, LONG_ANSWER)
        with patch.object(session_module, "build_coach_graph", side_effect=RuntimeError("boom")):
            score_ready_units(session)
        self.assertEqual(session["answers"][0]["scoring_status"], "failed")
        self.assertIsNone(session["answers"][0]["result"])
        self.assertEqual(session["index"], 1)

    def test_close_session_counts_one_score_per_base_question(self) -> None:
        """全問で深掘りが出ても、まとめの点数は本質問の4つになる。"""
        session = start_session(self.profile)
        for _ in range(8):
            submit_answer(session, "あ" * 120)
        self.assertEqual(session["index"], 8)
        score_ready_units(session)
        summary, tasks = close_session(session)
        self.assertEqual(len(summary["overalls"]), 4)
        self.assertEqual(len(summary["parent_values"]), 4)
        self.assertEqual(len(tasks), 3)

    def test_close_session_summary_and_tasks(self) -> None:
        """4回答から summary と、優先度順のタスク3件を作る。"""
        session = self._run_four_answers(self.profile)

        summary, tasks = close_session(session)
        self.assertEqual(len(summary["overalls"]), 4)
        self.assertEqual(summary["average"], 52)
        self.assertEqual(summary["parent_totals"]["continuity"], 20)
        self.assertTrue(summary["review"])
        self.assertEqual(len(tasks), 3)
        for task in tasks:
            self.assertTrue(task["title"])
            self.assertNotIn("due_date", task)


if __name__ == "__main__":
    unittest.main()
