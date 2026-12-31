"""HTTP API の unittest。mock 採点で、プロフィール保存から面接完了までを確かめる。"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

os.environ["FORCE_MOCK"] = "1"

from app import app
from routers import coach
from routers.coach import load_profile, load_session

client = TestClient(app)

_PROFILE = {
    "company_name": "トヨタ自動車",
    "job_title": "エンジニア",
    "mode": "motivation",
    "motivation_text": "エンジニアとしての熱意",
}

# mock では句点「。」の有無で深掘りが出るかが決まる
_ANSWER = "あ" * 60 + "。" + "い" * 60 + "。"  # 深掘りなし
_ANSWER_WITHOUT_PERIOD = "あ" * 120  # 深掘りあり


class TestAPI(unittest.TestCase):
    def setUp(self) -> None:
        # テストの保存先を一時フォルダにして、data/ にファイルを残さない
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        patcher = patch.object(coach, "DATA_DIR", Path(tmp.name))
        patcher.start()
        self.addCleanup(patcher.stop)

    def _start_session(self) -> tuple[str, dict]:
        """プロフィールを保存して面接を始め、(profile_id, 開始時のレスポンス) を返す。"""
        created = client.put("/coach/profile", json=_PROFILE)
        self.assertEqual(created.status_code, 200)
        profile_id = created.json()["profile_id"]

        started = client.post("/coach/sessions", json={"profile_id": profile_id})
        self.assertEqual(started.status_code, 200)
        return profile_id, started.json()

    def _answer(self, session_id: str, question_id: str, answer: str = _ANSWER) -> dict:
        """1問に答え、成功したレスポンスを返す。"""
        answered = client.post(
            f"/coach/sessions/{session_id}/answers",
            json={"question_id": question_id, "answer": answer},
        )
        self.assertEqual(answered.status_code, 200, answered.text)
        return answered.json()

    def test_health_returns_ok(self) -> None:
        response = client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_coach_profile_upsert_with_only_motivation_text(self) -> None:
        response = client.put("/coach/profile", json=_PROFILE)
        self.assertEqual(response.status_code, 200)
        profile_id = response.json()["profile_id"]
        profile = load_profile(profile_id)
        self.assertEqual(profile["company_name"], "トヨタ自動車")
        self.assertEqual(profile["job_title"], "エンジニア")
        self.assertEqual(profile["motivation_text"], "エンジニアとしての熱意")
        self.assertEqual(profile["mode"], "motivation")
        self.assertEqual(profile["episode_text"], "")

    def test_coach_profile_upsert_with_only_episode_text(self) -> None:
        body = {
            "company_name": "トヨタ自動車",
            "job_title": "エンジニア",
            "mode": "episode",
            "episode_text": "サークルの会計を表計算に移した。",
        }
        response = client.put("/coach/profile", json=body)
        self.assertEqual(response.status_code, 200)
        profile = load_profile(response.json()["profile_id"])
        self.assertEqual(profile["mode"], "episode")
        self.assertEqual(profile["episode_text"], "サークルの会計を表計算に移した。")
        self.assertEqual(profile["motivation_text"], "")

    def test_coach_profile_upsert_rejects_empty_motivation_text(self) -> None:
        # 選んだモードの本文が空なら、episode_text があっても拒否される
        body = {
            **_PROFILE,
            "motivation_text": "",
            "episode_text": "サークルの会計を表計算に移した。",
        }
        response = client.put("/coach/profile", json=body)
        self.assertEqual(response.status_code, 422)

    def test_coach_profile_upsert_from_example_json(self) -> None:
        # profiles/example.json を body にして保存し、同じ ID で読み戻す
        example_path = Path(__file__).resolve().parent / "profiles" / "example.json"
        body = json.loads(example_path.read_text(encoding="utf-8"))
        response = client.put("/coach/profile", json=body)
        self.assertEqual(response.status_code, 200)
        profile_id = response.json()["profile_id"]
        profile = load_profile(profile_id)
        self.assertEqual(profile["company_name"], "例株式会社")

    def test_one_answer_saves_metadata(self) -> None:
        _, started = self._start_session()
        session_id = started["session_id"]
        self.assertTrue(started["question"])
        self.assertEqual(started["question_id"], "q1")

        answered = self._answer(session_id, "q1")
        # 送信の応答には点数を載せない
        self.assertIsNone(answered["scores"])

        # 保存ファイルを読み、裏の採点メタデータが回答1件目にあることを確認する
        saved = load_session(session_id)["answers"][0]
        self.assertEqual(saved["prompt_version"], "sub_item_v1")
        self.assertEqual(saved["model_id"], "mock")
        self.assertIn("latency_ms", saved)
        self.assertEqual(saved["result"]["draft_score"]["overall"], 13)

    def test_complete_after_all_answers_and_update_tasks(self) -> None:
        profile_id, started = self._start_session()
        session_id = started["session_id"]

        # 1. 1問だけ答えた時点では、まだ完了できない
        answered = self._answer(session_id, "q1")
        self.assertFalse(answered["done"])
        completed = client.post(f"/coach/sessions/{session_id}/complete")
        self.assertEqual(completed.status_code, 409)

        # 2. 残りの3問に答えると、面接が終わる
        for i in range(2, 5):
            self.assertEqual(answered["question_id"], f"q{i}")
            answered = self._answer(session_id, f"q{i}")
        self.assertTrue(answered["done"])

        # 3. 完了すると、4問分のスコアと未着手のタスクが返る
        completed = client.post(f"/coach/sessions/{session_id}/complete")
        self.assertEqual(completed.status_code, 200)
        summary = completed.json()["summary"]
        self.assertEqual(summary["overalls"], [13, 13, 13, 13])
        self.assertEqual(summary["average"], 52)
        self.assertIn("continuity", summary["parent_totals"])
        self.assertTrue(summary["review"])
        tasks = completed.json()["tasks"]
        # タスク数は質問数とは別。この回答では mock が needs_human_review を返すので3件になる
        self.assertEqual(len(tasks), 3)
        for task in tasks:
            self.assertEqual(task["status"], "pending")

        # 4. 同じタスクを一覧で取得できる
        listed = client.get(f"/coach/profiles/{profile_id}/tasks")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(
            [task["task_id"] for task in listed.json()],
            [task["task_id"] for task in tasks],
        )
        for task in listed.json():
            self.assertEqual(task["status"], "pending")

        # 5. 各タスクを完了にできる
        for task in listed.json():
            updated = client.patch(f"/coach/tasks/{task['task_id']}")
            self.assertEqual(updated.status_code, 200)
            self.assertEqual(updated.json()["status"], "done")

    def test_coach_flow_mock(self) -> None:
        profile_id, started = self._start_session()
        session_id = started["session_id"]

        # 返ってきた question_id に順に答えると、本質問4問で終わる
        question_id = started["question_id"]
        for i in range(1, 5):
            self.assertEqual(question_id, f"q{i}")
            answered = self._answer(session_id, question_id)
            question_id = answered["question_id"]
        self.assertTrue(answered["done"])

        rows = load_session(session_id)["answers"]
        self.assertEqual(len(rows), 4)
        for row in rows:
            self.assertEqual(row["prompt_version"], "sub_item_v1")
            self.assertEqual(row["model_id"], "mock")
            self.assertIn("loop_count", row)
            self.assertIn("risk_flags", row["result"]["draft_score"])
            self.assertIn("parent_scores", row["result"]["draft_score"])

        r = client.post(f"/coach/sessions/{session_id}/complete")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["question_ids"], ["q1", "q2", "q3", "q4"])
        summary = r.json()["summary"]
        self.assertEqual(summary["overalls"], [13, 13, 13, 13])
        self.assertEqual(summary["average"], 52)
        tasks = r.json()["tasks"]
        self.assertEqual(len(tasks), 3)
        for task in tasks:
            self.assertEqual(task["status"], "pending")
        for task in tasks:
            r = client.patch(f"/coach/tasks/{task['task_id']}")
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()["status"], "done")

        # 完了にした状態が保存されている
        r = client.get(f"/coach/profiles/{profile_id}/tasks")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.json()), 3)
        for task in r.json():
            self.assertEqual(task["status"], "done")

    def test_mock_answer_without_period_returns_deep_dive(self) -> None:
        _, started = self._start_session()
        session_id = started["session_id"]

        answered = self._answer(session_id, "q1", _ANSWER_WITHOUT_PERIOD)
        self.assertEqual(answered["question_id"], "q1-d")
        self.assertFalse(answered["done"])
        # 採点は深掘りの回答まで後回しにする
        self.assertIsNone(answered["scores"])
        self.assertIsNone(load_session(session_id)["answers"][0]["result"])

        # 深掘りは1回だけで、次は本質問に戻る
        answered = self._answer(session_id, "q1-d", _ANSWER_WITHOUT_PERIOD)
        self.assertEqual(answered["question_id"], "q2")
        self.assertIsNone(answered["scores"])

        # 点数とメタデータは本回答の行に付く
        base, deep = load_session(session_id)["answers"]
        self.assertEqual(base["model_id"], "mock")
        self.assertEqual(base["result"]["user_answer"], f"{_ANSWER_WITHOUT_PERIOD}\n{_ANSWER_WITHOUT_PERIOD}")
        self.assertEqual(base["result"]["draft_score"]["overall"], 13)
        self.assertIsNone(deep["result"])
        self.assertNotIn("model_id", deep)

    def test_complete_with_deep_dives_returns_four_scores(self) -> None:
        _, started = self._start_session()
        session_id = started["session_id"]

        answered = started
        for _ in range(7):
            answered = self._answer(session_id, answered["question_id"], _ANSWER_WITHOUT_PERIOD)
        # 最後の深掘りに答えるまでは完了できない
        self.assertEqual(answered["question_id"], "q4-d")
        completed = client.post(f"/coach/sessions/{session_id}/complete")
        self.assertEqual(completed.status_code, 409)

        answered = self._answer(session_id, "q4-d")
        self.assertTrue(answered["done"])
        completed = client.post(f"/coach/sessions/{session_id}/complete")
        self.assertEqual(completed.status_code, 200)
        self.assertEqual(completed.json()["question_ids"], ["q1", "q2", "q3", "q4"])
        self.assertEqual(len(completed.json()["parent_values"]), 4)
        results = completed.json()["results"]
        self.assertEqual(len(results), 4)
        self.assertEqual(results[0]["question"], started["question"])
        self.assertTrue(results[0]["has_followup"])
        self.assertEqual(results[0]["overall"], 13)
        self.assertIn("parent_scores", results[0])
        self.assertIn("sub_item_scores", results[0])

    def test_completion_boundaries(self) -> None:
        _, started = self._start_session()
        session_id = started["session_id"]
        for i in range(1, 4):
            self._answer(session_id, f"q{i}")

        # 最後の1問が残っているうちは完了できない
        completed = client.post(f"/coach/sessions/{session_id}/complete")
        self.assertEqual(completed.status_code, 409)

        self._answer(session_id, "q4")
        completed = client.post(f"/coach/sessions/{session_id}/complete")
        self.assertEqual(completed.status_code, 200)
        self.assertFalse(completed.json()["results"][0]["has_followup"])

        # 終わった面接でも、保存済みの回答の再送は今の状態を返すだけ
        resent = client.post(
            f"/coach/sessions/{session_id}/answers",
            json={"question_id": "q4", "answer": _ANSWER},
        )
        self.assertEqual(resent.status_code, 200)
        self.assertTrue(resent.json()["done"])
        self.assertEqual(len(load_session(session_id)["answers"]), 4)

        # 保存していない質問の回答は追加できない
        extra = client.post(
            f"/coach/sessions/{session_id}/answers",
            json={"question_id": "q5", "answer": _ANSWER},
        )
        self.assertEqual(extra.status_code, 409)

    def test_resending_saved_answer_returns_current_question(self) -> None:
        _, started = self._start_session()
        session_id = started["session_id"]
        first = self._answer(session_id, "q1")

        # 待ちきれずに同じ回答をもう一度送っても、回答は増えず次の質問が返る
        again = self._answer(session_id, "q1")
        self.assertEqual(again["question_id"], first["question_id"])
        self.assertEqual(len(load_session(session_id)["answers"]), 1)

        # まだ答えていない先の質問は、これまでどおり拒否する
        wrong = client.post(
            f"/coach/sessions/{session_id}/answers",
            json={"question_id": "q3", "answer": _ANSWER},
        )
        self.assertEqual(wrong.status_code, 422)


if __name__ == "__main__":
    unittest.main()