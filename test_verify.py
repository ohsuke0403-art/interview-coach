"""verify.pyの unittest（10/3）。"""

from __future__ import annotations

import unittest

from graph.verify import check_evidence_in_answer, check_episode_id, motivation_draft

class VerifyTests(unittest.TestCase):
    def test_evidence_in_answer(self) -> None:
        evidence = "私はコーディングが好きです。"
        answer = "私はコーディングが好きです。"
        self.assertTrue(check_evidence_in_answer(evidence, answer))

    def test_check_episode_id(self) -> None:
        episode = {"id": "1234567890"}
        episode_id = "1234567890"
        self.assertTrue(check_episode_id(episode_id, episode))

if __name__ == "__main__":
    unittest.main()
