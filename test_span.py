import unittest
from graph.span import pick_span, contain_span

class SpanTests(unittest.TestCase):
    def test_pick_span(self) -> None:
        text = "前日と当日の数を並べた。　そのあと担当を固定した。"
        self.assertEqual(pick_span(text), "前日と当日の数を並べた。")
    
    def test_contains_span(self) -> None:
        self.assertTrue(contain_span("前日と当日の数を並べた,ということですね。", "前日と当日の数を並べた"))

    def test_paraphrase_and_empty_span(self) -> None:
        self.assertFalse(pick_span(""))
        self.assertFalse(contain_span("集計を効率化しましたね。", "前日と当日の数を並べた"))
        self.assertFalse(contain_span("質問", ""))
