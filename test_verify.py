"""verify.pyの unittest（10/3）。"""

from __future__ import annotations

import unittest

from graph.verify import check_evidence_in_answer

class VerifyTests(unittest.TestCase):
    def test_evidence_in_answer(self) -> None:
        evidence = "私はコーディングが好きです。"
        answer = "私はコーディングが好きです。"
        self.assertTrue(check_evidence_in_answer([evidence], answer))
        self.assertFalse(check_evidence_in_answer(["別の文です。"], answer))

if __name__ == "__main__":
    unittest.main()
