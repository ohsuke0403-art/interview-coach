"""保存済み回答を JSONL にする。HTTP からは呼ばない。"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data" / "sessions"


def iter_rows() -> list[dict]:
    """セッション JSON を読み、回答1件を辞書1個にする。"""
    rows: list[dict] = []
    if not DATA_DIR.exists():
        return rows
    for path in sorted(DATA_DIR.glob("*.json")):
        session = json.loads(path.read_text(encoding="utf-8"))
        session_id = path.stem
        profile = session.get("profile") or {}
        episode = profile.get("episode") or {}
        for answer in session.get("answers") or []:
            result = answer.get("result") or {}
            draft = result.get("draft_score") or {}
            question_id = answer.get("question_id")
            rows.append({
                "answer_id": f"{session_id}:{question_id}",
                "question_id": question_id,
                "user_answer": answer.get("text"),
                "motivation_text": profile.get("motivation_text"),
                "es_text": episode.get("es_text"),
                "scores": draft.get("scores"),
                "overall": draft.get("overall"),
                "evidence": draft.get("evidence"),
                "prompt_version": answer.get("prompt_version"),
                "model_id": answer.get("model_id"),
                "latency_ms": answer.get("latency_ms"),
                "input_tokens": answer.get("input_tokens"),
                "output_tokens": answer.get("output_tokens"),
                "loop_count": answer.get("loop_count"),
                "risk_flags": draft.get("risk_flags") or [],
                "gold_scores": answer.get("gold_scores"),
                "gold_notes": answer.get("gold_notes"),
            })
    return rows

def write_jsonl(path: Path, rows: list[dict]) -> None:
    """1辞書を1行の JSON にして書く。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(row, ensure_ascii=False) for row in rows]
    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")

def main() -> None:
    rows = iter_rows()
    # DATA_DIR配下のJSONファイル数をmain内で出力する
    if not DATA_DIR.exists():
        print("DATA_DIRが存在しません。")
    else:
        count = len(list(DATA_DIR.glob("*.json")))
        print(f"セッションファイル数: {count}")
    out = ROOT / "out" / "corpus.jsonl"
    write_jsonl(out, rows)
    print(f"{len(rows)} rows -> {out}")

if __name__ == "__main__":
    main()
