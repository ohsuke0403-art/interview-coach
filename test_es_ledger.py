from __future__ import annotations
import json
import unittest
from pathlib import Path

from eval_ledger import assert_no_holdout_leak, ids_for_training, load_es_for_edit

ROOT = Path(__file__).resolve().parent
LEDGER = json.loads(Path(ROOT, "eval_fixtures", "es_ids.json").read_text(encoding="utf-8"))

class HoldoutTests(unittest.TestCase):
    def test_training_ids_exclude_holdout(self) -> None:
        used = ids_for_training(LEDGER)
        self.assertEqual(len(used), 12)
        assert_no_holdout_leak(LEDGER, used)

    def test_holdout_ids_fail(self) -> None:
        with self.assertRaises(AssertionError):
            assert_no_holdout_leak(LEDGER, list(LEDGER["holdout"]))
    
    def test_prompt_edit_cannot_open_holdout(self) -> None:
        with self.assertRaises(AssertionError):
            load_es_for_edit(ROOT / "eval_fixtures" / "es", LEDGER, "mot_07")


