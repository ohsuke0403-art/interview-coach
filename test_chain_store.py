"""連鎖の保存と、本質問4件へのまとめ。"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from graph.chain_store import (
    chain_store,
    chain_store_unit,
    history_text,
    order_chain_answer,
    question_text,
    save_chain,
    score_chain_answer,
    score_units,
    unit_answer_text,
    unit_question_text,
)
from scripts.score_chain_drafts import _already_scored


def _turn(question_id: str, question: str, answer: str) -> dict:
    return {
        "question_id": question_id,
        "question": question,
        "answer": answer,
        "accepted": True,
        "span": "",
        "span_from": "",
        "attempts": 1,
    }


class ChainStoreTests(unittest.TestCase):
    def test_question_text_reads_draft_key(self) -> None:
        self.assertEqual(question_text({"question": "役割は何ですか。"}), "役割は何ですか。")
        self.assertEqual(question_text({"text": "強みは何ですか。"}), "強みは何ですか。")

    def test_chain_store_keeps_answer_without_draft_score(self) -> None:
        question = {
            "question_id": "q1",
            "question": "苦労したことは何ですか。",
            "span": "",
            "span_from": "本文",
            "attempts": 1,
            "accepted": True,
        }
        score_result = {
            "model_id": "mock",
            "draft_score": {"overall": 60, "scores": {"logic": 3}},
        }
        row = chain_store(question, "  回答本文です。  ", score_result)
        self.assertEqual(row["question"], "苦労したことは何ですか。")
        self.assertEqual(row["answer"], "回答本文です。")
        self.assertNotIn("draft_score", row)
        self.assertIsNone(row["sub_item_scores"])

    def test_save_chain_accepts_partial_progress(self) -> None:
        es = {"id": "epi_01", "mode": "episode"}
        answers = [{"question_id": "q1"}, {"question_id": "q2"}]
        with tempfile.TemporaryDirectory() as tmp:
            path = save_chain(Path(tmp), es, answers)
            body = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(body["es_id"], "epi_01")
        self.assertEqual(len(body["answers"]), 2)

    def test_score_chain_answer_uses_draft_question_key(self) -> None:
        es = {"id": "epi_01", "mode": "episode", "text": "塾講師として指導した。"}
        question = {"question": "役割は何ですか。"}
        with patch.dict(os.environ, {"FORCE_MOCK": "1"}, clear=False):
            result = score_chain_answer(es, question, "練習係として出欠を集めた。")
        self.assertIn("draft_score", result)
        self.assertEqual(result.get("model_id"), "mock")


class ScoreUnitTests(unittest.TestCase):
    def test_deep_dive_is_merged_into_four_units(self) -> None:
        turns = [
            _turn("q1", "苦労は何ですか。", "個別指導と集団授業の両立です。"),
            _turn("q1-d", "理解度はどう変わりましたか。", "教え合いで正答率が上がりました。"),
            _turn("q2", "役割は何ですか。", "練習係として出欠を集めました。"),
            _turn("q3", "強みは何ですか。", "課題を分けて手順にしたことです。"),
            _turn("q4", "入社後はどう活かしますか。", "確認の順番を先に決めます。"),
        ]
        units = score_units(turns)
        self.assertEqual(len(units), 4)
        self.assertEqual(units[0]["base"]["question_id"], "q1")
        self.assertEqual(units[0]["deep"]["question_id"], "q1-d")
        self.assertIsNone(units[1]["deep"])
        self.assertIn("深掘り:", unit_question_text(units[0]))
        self.assertIn("教え合いで正答率が上がりました。", unit_answer_text(units[0]))

    def test_history_includes_previous_deep_dive(self) -> None:
        units = score_units(
            [
                _turn("q1", "苦労は何ですか。", "両立です。"),
                _turn("q1-d", "具体的には。", "教え合いです。"),
                _turn("q2", "役割は何ですか。", "練習係です。"),
                _turn("q3", "強みは何ですか。", "手順化です。"),
                _turn("q4", "活かし方は。", "順番を決めます。"),
            ]
        )
        text = history_text(units[:1])
        self.assertIn("問1 回答: 両立です。", text)
        self.assertIn("問1 深掘り回答: 教え合いです。", text)
        self.assertNotIn("問2", text)

    def test_chain_store_unit_keeps_followup(self) -> None:
        unit = {
            "base": _turn("q1", "苦労は何ですか。", "両立です。"),
            "deep": _turn("q1-d", "具体的には。", "教え合いです。"),
        }
        row = chain_store_unit(
            unit,
            {"model_id": "mock"},
        )
        self.assertEqual(row["question_id"], "q1")
        self.assertEqual(row["followup"]["question_id"], "q1-d")
        self.assertIn("教え合いです。", row["scored_answer"])
        keys = list(row)
        self.assertLess(keys.index("followup"), keys.index("sub_item_scores"))
        self.assertLess(keys.index("scored_answer"), keys.index("sub_item_scores"))

    def test_order_puts_sub_items_after_followup(self) -> None:
        row = order_chain_answer(
            {
                "sub_item_scores": {"intent": 2},
                "question_id": "q1",
                "followup": {"question_id": "q1-d"},
                "scored_answer": "本文",
                "draft_score": {"overall": 60},
            }
        )
        self.assertEqual(
            list(row),
            [
                "question_id",
                "scored_answer",
                "followup",
                "sub_item_scores",
            ],
        )
        self.assertNotIn("draft_score", row)


class ScoreDraftResumeTests(unittest.TestCase):
    def test_already_scored_requires_same_combined_answer(self) -> None:
        unit = {
            "base": _turn("q1", "苦労は何ですか。", "両立です。"),
            "deep": _turn("q1-d", "具体的には。", "教え合いです。"),
        }
        saved = {
            "scored_answer": unit_answer_text(unit),
            "model_id": "gemini",
        }
        self.assertTrue(_already_scored(saved, unit))
        changed = dict(saved)
        changed["scored_answer"] = "直した回答"
        self.assertFalse(_already_scored(changed, unit))
