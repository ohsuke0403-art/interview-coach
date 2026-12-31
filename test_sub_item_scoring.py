from __future__ import annotations
import unittest
from sub_item_scoring import (
    SUB_ITEM_WEIGHTS,
    attach_parents,
    empty_sub_item_scores,
    parent_points,
    question_points,
    parent_score,
    parents_for_mode,
    sub_item_keys_for_mode,
)



class SubItemWeightTests(unittest.TestCase):

    def test_each_parent_sums_to_one(self) -> None:
        for name, weights in SUB_ITEM_WEIGHTS.items():
            self.assertAlmostEqual(sum(weights.values()), 1.0, places=9, msg=name)

    def test_motivation_parents(self) -> None:
        self.assertEqual(
            parents_for_mode("motivation"),
            ("response", "logic", "continuity"),
        )

    def test_episode_parents(self) -> None:
        self.assertEqual(
            parents_for_mode("episode"),
            ("response", "logic", "reproducibility"),
        )
        self.assertNotIn("continuity", parents_for_mode("episode"))

    def test_quest_keys_are_used(self) -> None:
        self.assertEqual(
            sub_item_keys_for_mode("motivation"),
            (
                "intent",
                "adaptive",
                "contradiction",
                "sequence",
                "clarity_order",
                "motivation_link",
                "reason_to_continue",
                "initiative",
            ),
        )
        self.assertEqual(
            sub_item_keys_for_mode("episode"),
            (
                "intent",
                "adaptive",
                "contradiction",
                "sequence",
                "clarity_order",
                "action",
                "change",
                "transfer",
            ),
        )
        self.assertNotIn("motivation", SUB_ITEM_WEIGHTS["continuity"])
        self.assertNotIn("actionability", SUB_ITEM_WEIGHTS["reproducibility"])




class TestSubItemScoring(unittest.TestCase):
    def test_sub_item_scoring(self) -> None:
        scores = {"intent": 3, "adaptive": 1}
        got = parent_score(scores, SUB_ITEM_WEIGHTS["response"])
        self.assertAlmostEqual(got, 2.2)

        scores = {"intent": 1, "adaptive": 1}
        got = parent_score(scores, SUB_ITEM_WEIGHTS["response"])
        self.assertAlmostEqual(got, 1.0)

    def test_missing_key_raises(self) -> None:
        with self.assertRaises(KeyError):
            parent_score({"missing": 1}, SUB_ITEM_WEIGHTS["response"])
        
    def test_invalid_score_raises(self) -> None:
        with self.assertRaises(ValueError):
            parent_score({"intent": 0}, SUB_ITEM_WEIGHTS["response"])
        with self.assertRaises(ValueError):
            parent_score({"intent": 4}, SUB_ITEM_WEIGHTS["response"])
        
    def test_extra_key_is_ignored(self) -> None:
        got = parent_score({"intent": 1, "adaptive": 1, "extra": 1}, SUB_ITEM_WEIGHTS["response"])
        self.assertEqual(got, 1.0)

    def test_attach_parents_uses_mode_keys(self) -> None:
        motivation = {
            "answer": "本文",
            "model_id": "gemini",
            "sub_item_scores": empty_sub_item_scores("motivation", 3),
            "parent_scores": {"response": 1},
        }
        updated = attach_parents(motivation, "motivation")
        self.assertEqual(set(updated["parent_scores"]), {"response", "logic", "continuity"})
        self.assertEqual(updated["parent_scores"]["response"], 7.5)
        self.assertEqual(updated["answer"], "本文")
        self.assertEqual(updated["model_id"], "gemini")

        episode = {"sub_item_scores": empty_sub_item_scores("episode", 2)}
        updated_episode = attach_parents(episode, "episode")
        self.assertIn("reproducibility", updated_episode["parent_scores"])
        self.assertNotIn("continuity", updated_episode["parent_scores"])

    def test_placeholder_score_must_be_one_to_three(self) -> None:
        with self.assertRaises(ValueError):
            empty_sub_item_scores("episode", 4)

    def test_parent_points_are_half_steps(self) -> None:
        self.assertEqual(parent_points(1, "response"), 0)
        self.assertEqual(parent_points(2, "response"), 4)  # 3.75 を四捨五入
        self.assertEqual(parent_points(3, "response"), 7.5)
        self.assertEqual(parent_points(2, "continuity"), 5)
        self.assertEqual(parent_points(3, "reproducibility"), 10)
        self.assertEqual(parent_points(2.6, "logic"), 6)

    def test_four_questions_make_100(self) -> None:
        full = {"response": 7.5, "logic": 7.5, "continuity": 10}
        self.assertEqual(question_points(full) * 4, 100)

