"""採点プロバイダの選び方を、キー無しで確かめる。"""

from __future__ import annotations

import os
import unittest
from unittest.mock import patch

os.environ["FORCE_MOCK"] = "1"

from providers import scoring_provider


class ScoringProviderTests(unittest.TestCase):
    def test_gemini_when_key_exists(self) -> None:
        with patch.dict(
            os.environ,
            {"FORCE_MOCK": "", "GEMINI_API_KEY": "g", "GOOGLE_API_KEY": ""},
            clear=False,
        ):
            self.assertEqual(scoring_provider(), "gemini")

    def test_google_key_when_gemini_key_empty(self) -> None:
        with patch.dict(
            os.environ,
            {"FORCE_MOCK": "", "GEMINI_API_KEY": "", "GOOGLE_API_KEY": "g"},
            clear=False,
        ):
            self.assertEqual(scoring_provider(), "gemini")

    def test_mock_when_no_key(self) -> None:
        with patch.dict(
            os.environ,
            {"FORCE_MOCK": "", "GEMINI_API_KEY": "", "GOOGLE_API_KEY": ""},
            clear=False,
        ):
            self.assertEqual(scoring_provider(), "mock")

    def test_force_mock_overrides_key(self) -> None:
        with patch.dict(os.environ, {"FORCE_MOCK": "1", "GEMINI_API_KEY": "g"}, clear=False):
            self.assertEqual(scoring_provider(), "mock")


if __name__ == "__main__":
    unittest.main()
