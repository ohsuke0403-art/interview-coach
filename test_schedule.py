from __future__ import annotations

from datetime import date
from graph.schedule import due_date

import unittest

class TestSchedule(unittest.TestCase):
    def test_due_date(self) -> None:
        self.assertEqual(due_date("drill_short", date(2026, 1, 1)), date(2026, 1, 2))
        self.assertEqual(due_date("outline_episode", date(2026, 1, 1)), date(2026, 1, 3))
        self.assertEqual(due_date("motivation_hook", date(2026, 1, 1)), date(2026, 1, 4))
        self.assertEqual(due_date("reverse_question_prep", date(2026, 1, 1)), date(2026, 1, 4))
        self.assertEqual(due_date("retry_question", date(2026, 1, 1)), date(2026, 1, 2))
