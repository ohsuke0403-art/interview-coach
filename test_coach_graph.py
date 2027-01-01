"""LangGraph コーチグラフの unittest（10/2）。"""

from __future__ import annotations

import os
import unittest
from unittest.mock import patch

os.environ["FORCE_MOCK"] = "1"

from graph.coach import (
    build_coach_graph,
    mock_score_rubric,
    passthrough_init,
    route_after_verify,
    should_pass,
    verify_deterministic,
)

FIXTURE_USER_ANSWER = (
    "大学のプログラミングサークルで代表を務め、"
    "メンバー10人の勉強会を月2回開催しました。"
)
FIXTURE_MOTIVATION_TEXT = "御社のプロダクト開発文化に惹かれて志望しました。"
FIXTURE_EPISODE = {"id": "ep1", "title": "サークル代表"}


def base_state(**overrides):
    """グラフ invoke 用の初期 State（テストごとに上書き可能）。"""
    state = {
        "status": "",
        "loop_count": 0,
        "max_loops": 3,
        "user_answer": FIXTURE_USER_ANSWER,
        "motivation_text": FIXTURE_MOTIVATION_TEXT,
        "episode": FIXTURE_EPISODE,
    }
    state.update(overrides)
    return state


class CoachGraphInitTests(unittest.TestCase):
    def test_passthrough_sets_running(self) -> None:
        # グラフ全体を通すと最終状態で上書きされるので、開始ノードだけを呼ぶ
        out = passthrough_init(base_state())
        self.assertEqual(out["status"], "running")


class CoachRouteTests(unittest.TestCase):
    def test_route_pass_when_no_blocking_flags(self) -> None:
        state = {"status": "running", "risk_flags": [], "loop_count": 0, "max_loops": 3,}
        self.assertTrue(should_pass(state))
        self.assertEqual(route_after_verify(state), "pass")

    def test_route_pass_ignores_generic_motivation(self) -> None:
        state = {"status": "running", "risk_flags": ["generic_motivation"], "loop_count": 0, "max_loops": 3,}
        self.assertTrue(should_pass(state))
        self.assertEqual(route_after_verify(state), "pass")

    def test_route_retry_when_quote_mismatch_under_max_loops(self) -> None:
        state = {"status": "running", "risk_flags": ["quote_mismatch"], "loop_count": 0, "max_loops": 3}
        self.assertFalse(should_pass(state))
        self.assertEqual(route_after_verify(state), "retry")

    def test_route_human_review_when_quote_mismatch_at_max_loops(self) -> None:
        state = {"status": "running", "risk_flags": ["quote_mismatch"], "loop_count": 3, "max_loops": 3}
        self.assertEqual(route_after_verify(state), "human_review")

    def test_route_retry_when_unsupported_claim(self) -> None:
        state = {"status": "running", "risk_flags": ["unsupported_claim"], "loop_count": 0, "max_loops": 3}
        self.assertEqual(route_after_verify(state), "retry")


class VerifyNodeTests(unittest.TestCase):
    def test_verify_adds_quote_mismatch_when_evidence_not_in_answer(self) -> None:
        out = verify_deterministic({
            "user_answer": "エピソードとは無関係な短文です。",
            "draft_score": {
                "evidence": ["メンバー10人の勉強会を月2回開催しました。"],
            },
            "claims": [{"episode_id": "ep1"}],
            "episode": {"id": "ep1"},
            "risk_flags": [],
            "loop_count": 0,
            "max_loops": 3,
        })
        self.assertIn("quote_mismatch", out["risk_flags"])
        self.assertEqual(
            route_after_verify({**{"status": "x", "loop_count": 0, "max_loops": 3}, **out}),
            "retry",
        )

    def test_verify_drops_flags_from_previous_attempt(self) -> None:
        # 前回のフラグが残っていても、今回の引用が回答にあれば合格側になる
        out = verify_deterministic({
            "user_answer": FIXTURE_USER_ANSWER,
            "draft_score": {
                "evidence": ["メンバー10人の勉強会を月2回開催しました。"],
            },
            "risk_flags": ["quote_mismatch", "unsupported_claim"],
        })
        self.assertEqual(out["risk_flags"], [])
        self.assertTrue(should_pass({**{"status": "x"}, **out}))


class CoachGraphPassTests(unittest.TestCase):
    def test_invoke_pass_reaches_question_completed(self) -> None:
        graph = build_coach_graph()
        out = graph.invoke(base_state())
        self.assertEqual(out["status"], "question_completed")
        self.assertIn("claims", out)
        self.assertIn("draft_score", out)
        self.assertIn("intent", out["draft_score"]["sub_item_scores"])
        self.assertIn("response", out["draft_score"]["parent_scores"])
        blocking = {"quote_mismatch", "episode_unknown", "motivation_drift", "unsupported_claim"}
        self.assertFalse(blocking.intersection(out.get("risk_flags") or []))      
        self.assertEqual(out.get("loop_count"), 0)         

class CoachGraphFailTests(unittest.TestCase):
    def test_invoke_fail_reaches_needs_human_review(self) -> None:
        graph = build_coach_graph()
        out = graph.invoke(base_state(user_answer="エピソードとは無関係な短文です。"))
        self.assertEqual(out["status"], "needs_human_review")
        self.assertEqual(out.get("loop_count"), 3)
        self.assertIn("draft_score", out)
        self.assertIn("quote_mismatch", out["risk_flags"] or [])    

class CoachGraphRetryTests(unittest.TestCase):
    def test_leftover_flags_do_not_block_a_clean_score(self) -> None:
        graph = build_coach_graph()
        out = graph.invoke(
            base_state(risk_flags=["unsupported_claim"])
        )
        self.assertEqual(out["status"], "question_completed")
        self.assertEqual(out.get("loop_count"), 0)
        self.assertFalse(out.get("risk_flags"))

    def test_retry_can_pass_after_a_bad_quote(self) -> None:
        calls = {"n": 0}

        def score_once_wrong(state):
            calls["n"] += 1
            out = mock_score_rubric(state)
            if calls["n"] == 1:
                # 1回目だけ、回答に無い引用を返す
                draft = dict(out["draft_score"])
                draft["evidence"] = ["回答に無い引用です。"]
                out["draft_score"] = draft
            return out

        graph = build_coach_graph()
        with patch("graph.coach.mock_score_rubric", side_effect=score_once_wrong):
            out = graph.invoke(base_state())
        self.assertEqual(out["status"], "question_completed")
        self.assertEqual(out.get("loop_count"), 1)
        self.assertEqual(calls["n"], 2)
        self.assertNotIn("quote_mismatch", out.get("risk_flags") or [])






if __name__ == "__main__":
    unittest.main()
