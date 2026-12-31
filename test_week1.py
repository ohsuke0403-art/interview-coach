"""採点プロバイダの優先順位をキー無しで検証する。"""

from __future__ import annotations

import os
import unittest
from unittest.mock import patch


os.environ["FORCE_MOCK"] = "1"

from providers import scoring_provider,scoring_provider
from unittest.mock import patch

class ProviderOrderTests(unittest.TestCase):
    def test_gemini_wins_when_both_keys_exist(self) -> None:
        with patch.dict(os.environ, {"FORCE_MOCK": "", "GEMINI_API_KEY": "g", "OPENAI_API_KEY": "o"}, clear=False):
            self.assertEqual(scoring_provider(), "gemini")


class ScoringProviderTests(unittest.TestCase):
    def test_scoring_provider_prefers_gemini(self) -> None:
        """採点は Gemini、無ければ OpenAI、キー無しは mock。"""
        with patch.dict(
            os.environ,
            {"FORCE_MOCK": "", "GEMINI_API_KEY": "g", "OPENAI_API_KEY": "o"},
            clear=False,
        ):
            self.assertEqual(scoring_provider(), "gemini")
        with patch.dict(
            os.environ,
            {"FORCE_MOCK": "", "GEMINI_API_KEY": "", "GOOGLE_API_KEY": "", "OPENAI_API_KEY": "o"},
            clear=False,
        ):
            self.assertEqual(scoring_provider(), "openai")
        with patch.dict(os.environ, {"FORCE_MOCK": "1", "GEMINI_API_KEY": "g"}, clear=False):
            self.assertEqual(scoring_provider(), "mock")


if __name__ == "__main__":
    unittest.main()
