"""プロファイルのテスト（10/3）。"""

from __future__ import annotations

import unittest
from pathlib import Path

from pydantic import ValidationError

from schemas_coach import Profile

EXAMPLE_JSON = Path(__file__).resolve().parent / "profiles" / "example.json"


class ProfileTests(unittest.TestCase):
    def test_load_example_json(self) -> None:
        """example.json を読み、Profile として使えることを確認する。"""
        p = Profile.model_validate_json(EXAMPLE_JSON.read_text(encoding="utf-8"))
        self.assertEqual(p.industry_name, "情報通信")
        self.assertEqual(p.job_title, "データアナリスト")
        self.assertEqual(p.motivation_text, "統計で現場の判断を早くしたい。")
        self.assertEqual(p.es_text, "統計で現場の判断を早くしたい。")
        self.assertEqual(p.episode_text, "")
        self.assertEqual(p.mode, "motivation")

    def test_legacy_company_name_loads_as_industry(self) -> None:
        """以前の保存データにある company_name も、志望業界として読む。"""
        p = Profile.model_validate(
            {
                "company_name": "小売",
                "job_title": "店舗運営",
                "mode": "motivation",
                "motivation_text": "現場を支えたい。",
            }
        )
        self.assertEqual(p.industry_name, "小売")

    def test_invalid_mode_raises(self) -> None:
        data = {
            "mode": "both",
            "industry_name": "A",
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
                    industry_name="A",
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
                        "industry_name": "A",
                        "job_title": "B",
                        "mode": mode,
                        f"{mode}_text": empty,
                        f"{other}_text": "選んでいない側の本文。",
                    }
                    with self.assertRaises(ValidationError):
                        Profile.model_validate(data)


if __name__ == "__main__":
    unittest.main()

