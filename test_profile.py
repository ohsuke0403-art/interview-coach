"""プロファイルのテスト（10/3）。"""

from __future__ import annotations

import unittest
from pathlib import Path

from pydantic import ValidationError

from schemas_coach import Profile

from graph.questions import build_questions

EXAMPLE_JSON = Path(__file__).resolve().parent / "profiles" / "example.json"


class ProfileTests(unittest.TestCase):
    def test_load_example_json(self) -> None:
        """example.json を読み、Profile として使えることを確認する。"""
        p = Profile.model_validate_json(EXAMPLE_JSON.read_text(encoding="utf-8"))
        self.assertEqual(p.company_name, "例株式会社")
        self.assertEqual(p.job_title, "データアナリスト")
        self.assertEqual(p.motivation_text, "統計で現場の判断を早くしたい。")
        self.assertEqual(p.es_text, "統計で現場の判断を早くしたい。")
        self.assertEqual(p.episode_text, "")
        self.assertEqual(p.weekly_minutes, 180)
        self.assertEqual(p.mode, "motivation")

    def test_invalid_mode_raises(self) -> None:
        data = {
            "mode": "both",
            "company_name": "A",
            "job_title": "B",
            "motivation_text": "c",
            "episode_text": "d",
        }
        with self.assertRaises(ValidationError):
            Profile.model_validate(data)

    def test_only_selected_text_is_required(self) -> None:
        """どちらのモードでも、選んだ側の本文だけで作れる。"""
        for mode in ("motivation", "episode"):
            with self.subTest(mode=mode):
                p = Profile(
                    company_name="A",
                    job_title="B",
                    mode=mode,
                    **{f"{mode}_text": "伝票の集計を表計算に移した。"},
                )
                self.assertEqual(p.es_text, "伝票の集計を表計算に移した。")

    def test_empty_es_text_raises(self) -> None:
        """選んだ側の本文が空なら、もう一方が埋まっていても拒否する。"""
        cases = (("motivation", "episode"), ("episode", "motivation"))
        for mode, other in cases:
            for empty in ("", "   "):
                with self.subTest(mode=mode, empty=empty):
                    data = {
                        "company_name": "A",
                        "job_title": "B",
                        "mode": mode,
                        f"{mode}_text": empty,
                        f"{other}_text": "選んでいない側の本文。",
                    }
                    with self.assertRaises(ValidationError):
                        Profile.model_validate(data)

    def test_build_questions(self) -> None:
        profile = Profile.model_validate_json(
            EXAMPLE_JSON.read_text(encoding="utf-8")
        )
        qs = build_questions(profile)
        self.assertEqual(len(qs), 5)
        self.assertEqual(
            [q["intent"] for q in qs],
            [
                "motivation",
                "episode_intro",
                "episode_deep",
                "episode_learning",
                "reverse_question",
            ],
        )
        # q2: 登録ガクチカを話す指示
        self.assertIn("ガクチカ", qs[1]["text"])
        self.assertIn("登録", qs[1]["text"])
        # es_text 全文は質問に貼らない
        for q in qs:
            self.assertNotIn(profile.es_text, q["text"])
        self.assertIn("困難", qs[2]["text"])
        self.assertIn("行動", qs[2]["text"])
        self.assertIn("学び", qs[3]["text"])
        self.assertIn("再現", qs[3]["text"])
        self.assertIn("逆質問", qs[4]["text"])
        self.assertIn("2", qs[4]["text"])



if __name__ == "__main__":
    unittest.main()

