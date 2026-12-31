"""点数の計算の unittest（10/3）。"""

from __future__ import annotations

import unittest

from coach_scoring import calculate_overall_score
from schemas_coach import AxisScores

class CoachScoringTests(unittest.TestCase):
    def test_calculate_overall_score(self) -> None:
        scores = AxisScores(structure=4, specific=3, logic=5, job_fit=2, credibility=4, delivery=3)
        expected = 69  # 加重平均 3.45 × 20
        self.assertEqual(calculate_overall_score(scores), expected)

    def test_calculate_overall_score_with_zero_scores(self) -> None:
        scores = AxisScores(structure=0, specific=0, logic=0, job_fit=0, credibility=0, delivery=0)
        expected = 0
        self.assertEqual(calculate_overall_score(scores), expected)

    def test_calculate_overall_score_with_max_scores(self) -> None:
        scores = AxisScores(structure=5, specific=5, logic=5, job_fit=5, credibility=5, delivery=5)
        expected = 100
        self.assertEqual(calculate_overall_score(scores), expected)

if __name__ == "__main__":
    unittest.main()
