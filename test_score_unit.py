"""本質問と深掘りを1つの採点単位にまとめる処理のテスト。"""

from __future__ import annotations

import unittest

from graph.score_unit import history_text, unit_answer_text, unit_question_text

BASE = {"question": "苦労は何ですか。", "answer": " 両立です。 "}
DEEP = {"question": "具体的には。", "answer": "教え合いです。"}


class ScoreUnitTests(unittest.TestCase):
    def test_unit_without_deep_dive(self) -> None:
        unit = {"base": BASE, "deep": None}
        self.assertEqual(unit_question_text(unit), "苦労は何ですか。")
        self.assertEqual(unit_answer_text(unit), "両立です。")

    def test_unit_merges_deep_dive(self) -> None:
        unit = {"base": BASE, "deep": DEEP}
        self.assertEqual(unit_question_text(unit), "苦労は何ですか。\n深掘り: 具体的には。")
        self.assertEqual(unit_answer_text(unit), "両立です。\n教え合いです。")

    def test_history_includes_previous_deep_dive(self) -> None:
        self.assertEqual(history_text([]), "")
        text = history_text([{"base": BASE, "deep": DEEP}])
        self.assertIn("問1 回答: 両立です。", text)
        self.assertIn("問1 深掘り質問: 具体的には。", text)
        self.assertIn("問1 深掘り回答: 教え合いです。", text)


if __name__ == "__main__":
    unittest.main()
