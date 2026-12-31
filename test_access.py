"""合言葉確認テスト"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

os.environ["FORCE_MOCK"] = "1"

from app import app
from routers import coach
from ui import gate

ROOT = Path(__file__).resolve().parent
PROFILE = {"company_name": "トヨタ自動車", "job_title": "エンジニア", "motivation_text": "エンジニアとしての熱意"}

class GateTests(unittest.TestCase):
    def setUp(self) -> None:
        patcher = patch.dict(os.environ, {"COACH_PASSCODE": "test"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_is_correct(self) -> None:
        self.assertTrue(gate.is_correct("test"))
        self.assertFalse(gate.is_correct("wrong"))
        self.assertFalse(gate.is_correct(""))
    
    def test_every_page_asks_for_passcode(self) -> None:
        # URLを直接開かれても、合言葉の入力欄だけが出る
        for page in [ROOT / "streamlit_app.py", *sorted((ROOT / "pages").glob("*.py"))]:
            with self.subTest(page=page.name):
                at = AppTest.from_file(str(page)).run()
                self.assertEqual([box.label for box in at.text_input],["合言葉"])
                self.assertEqual([b.label for b in at.button], ["入る"])

    def test_correct_passcode_opens_app(self) -> None:
        at = AppTest.from_file(str(ROOT / "streamlit_app.py")).run()
        at.text_input[0].input("test")
        at.button[0].click().run()
        self.assertEqual(at.button[0].label, "プロフィールへ")

    def test_no_gate_when_unset(self) -> None:
        with patch.dict(os.environ, {"COACH_PASSCODE": ""}):
            at = AppTest.from_file(str(ROOT / "streamlit_app.py")).run()
        self.assertEqual(at.button[0].label, "プロフィールへ")