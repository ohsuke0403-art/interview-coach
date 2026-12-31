import unittest

from graph.questions import build_questions
from schemas_coach import Profile


class TestQuestions(unittest.TestCase):
    def test_build_questions(self):
        profile = Profile(
            company_name="株式会社A",
            job_title="エンジニア",
            mode="motivation",
            motivation_text="開発で課題を解決したい。",
        )
        questions = build_questions(profile)
        self.assertEqual(len(questions), 5)
        self.assertEqual(questions[0]["question_id"], "q1")
        self.assertEqual(questions[0]["intent"], "motivation")
        self.assertEqual(
            questions[0]["text"],
            "株式会社Aのエンジニアを志望する理由を、下書きの範囲で話してください。",
        )
        self.assertEqual(questions[1]["question_id"], "q2")
        self.assertEqual(questions[1]["intent"], "episode_intro")
        self.assertEqual(
            questions[1]["text"],
            "登録したガクチカについて、面接で話す想定で説明してください。",
        )


if __name__ == "__main__":
    unittest.main()
