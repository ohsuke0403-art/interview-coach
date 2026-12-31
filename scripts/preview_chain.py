from pathlib import Path
import json
from graph.chain_questions import run_five_questions

def gen_first(es_text: str, span: str, attempt: int) -> str:
    return f"ES の「{span}」について話してください。"

def gen_next(es_text: str, previous_answer: str, span: str, attempt: int) -> str:
    return f"今の「{span}」のあと、何をしましたか。"
def main() -> None:
    root = Path(__file__).resolve().parents[1]
    ledger = json.load((root / "eval_fixtures" / "es_ids.json").read_text(encoding="utf-8"))
    es_id = ledger["adjust"][0]
    es = json.load((root / "eval_fixtures" / "es" / f"{es_id}.json").read_text(encoding="utf-8"))
    questions = run_five_questions(es["text"], gen_first, gen_next)
    for question in questions:
        print(question["question_id"], question["accepted"], question["span"])
    if len(questions) != 5:
        raise ValueError("5問の質問が生成されませんでした。")

    
if __name__ == "__main__":
    main()