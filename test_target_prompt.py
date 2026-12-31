"""志望企業と志望職種が LLM へのプロンプトに入ることを確かめる。"""

from __future__ import annotations

import json
import unittest
from unittest.mock import patch

from graph import chain_questions, coach, coach_llm
from graph.session import score_ready_units, start_session, submit_answer
from sub_item_scoring import empty_sub_item_scores
from schemas_coach import Profile

ANSWER = "書店のレジで待ち時間を測りました。" * 8


class TargetPromptTests(unittest.TestCase):
    def setUp(self) -> None:
        self.prompts: list[str] = []
        # 実際の LLM は呼ばず、送られたプロンプトだけを記録する
        for module in (coach, coach_llm, chain_questions):
            patcher = patch.object(module, "scoring_provider", return_value="gemini")
            patcher.start()
            self.addCleanup(patcher.stop)
        for module in (coach_llm, chain_questions):
            patcher = patch.object(module, "gemini_json_text", side_effect=self._fake_llm)
            patcher.start()
            self.addCleanup(patcher.stop)

    def _fake_llm(self, prompt: str) -> tuple[str, str]:
        self.prompts.append(prompt)
        scores = empty_sub_item_scores("motivation", 3)
        scores.update(empty_sub_item_scores("episode", 3))
        body = {
            "claims": [{"text": "待ち時間を測った", "episode_id": "ep_main"}],
            "sub_item_scores": scores,
            "sub_item_advice": {key: "助言" for key in scores},
            "evidence": ["書店のレジで待ち時間を測りました。"],
            "micro_feedback": "講評",
            "review": "総評",
            "tasks": ["同じ質問にもう一度答える", "数字を足す", "自己紹介を書く"],
            "unsupported_claim": False,
            "contradiction": False,
            "kind": "none",
        }
        return json.dumps(body, ensure_ascii=False), "fake"

    def test_session_sends_target_to_scoring_and_deep_dive(self) -> None:
        for mode in ("motivation", "episode"):
            with self.subTest(mode=mode):
                self.prompts.clear()
                profile = Profile(
                    company_name="テスト書店",
                    job_title="店舗運営",
                    mode=mode,
                    **{f"{mode}_text": "書店で働きました。"},
                )
                session = start_session(profile)
                submit_answer(session, ANSWER)
                score_ready_units(session)

                # 深掘りの判定、主張の分解、採点、検証の順に4回呼ばれる
                self.assertEqual(len(self.prompts), 4)
                deep_dive, _, scoring, verify = self.prompts
                self.assertNotIn("志望企業:", verify)
                for prompt in (scoring, deep_dive):
                    self.assertIn("志望企業: テスト書店", prompt)
                    self.assertIn("志望職種: 店舗運営", prompt)

    def test_prompt_has_no_target_when_not_given(self) -> None:
        # 評価用スクリプトなど、志望先を渡さない呼び出しでは欄を出さない
        coach_llm.llm_score_rubric(ANSWER, "", "質問", "", "", "ES")
        chain_questions.maybe_episode_deep_turn("q1", "ES", ANSWER)
        chain_questions.maybe_motivation_deep_turn("q1", "ES", ANSWER)
        self.assertEqual(len(self.prompts), 3)
        for prompt in self.prompts:
            self.assertNotIn("志望企業:", prompt)


if __name__ == "__main__":
    unittest.main()
