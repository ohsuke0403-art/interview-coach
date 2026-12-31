import json
from pathlib import Path


def save_es(directory: Path, es_id: str, mode: str, text: str) -> Path:
    """ES 1本を JSON にする。面接の回答は書かない。"""
    if mode not in {"motivation", "episode"}:
        raise ValueError("mode は motivation か episode")
    body = {"id": es_id, "mode": mode, "text": text.strip()}
    path = directory / f"{es_id}.json"
    path.write_text(json.dumps(body, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_es(directory: Path, es_id: str) -> dict:
    """保存した ES を dict で返す。回答は含まれない。"""
    path = directory / f"{es_id}.json"
    body = json.loads(path.read_text(encoding="utf-8"))
    if body["id"] != es_id:
        raise ValueError("ファイル名と id が違う")
    if body["mode"] not in {"motivation", "episode"}:
        raise ValueError("mode が不正")
    if len(body["text"].strip()) < 200:
        raise ValueError("本文が短すぎる")
    return body

def list_es_ids(directory: Path) -> list[str]:
    """ディレクトリ内の ES ID を、ファイル名の順で返す。"""
    return sorted(path.stem for path in directory.glob("*.json"))

ids = list_es_ids(Path("eval_fixtures/es"))
assert len(ids) == 16
assert len(set(ids)) == 16


def split_es_ids(ids: list[str]) -> tuple[list[str], list[str]]:
    """07 と 08 をホールドアウト、残りを調整用にする。本文は見ない。"""
    holdout = sorted(es_id for es_id in ids if es_id.endswith(("07", "08")))
    adjust = sorted(es_id for es_id in ids if es_id not in holdout)
    return adjust, holdout

ids = list_es_ids(Path("eval_fixtures/es"))
adjust, holdout = split_es_ids(ids)
assert holdout == ["epi_07", "epi_08", "mot_07", "mot_08"]
assert len(adjust) == 12
assert set(adjust).isdisjoint(holdout)


def write_ledger(path: Path, adjust: list[str], holdout: list[str]) -> None:
    if set(adjust) & set(holdout):
        raise ValueError("同じ ES を両方に入れない")
    if len(adjust) != 12 or len(holdout) != 4:
        raise ValueError("調整用12、ホールドアウト4ではない")
    body = {
        "adjust": adjust,
        "holdout": holdout,
        "note": "回答を書く前に分けた。同じ ES の5回答は分けない。学習は holdout を読まない。",
    }
    path.write_text(json.dumps(body, ensure_ascii=False, indent=2), encoding="utf-8")

write_ledger(Path("eval_fixtures/es_ids.json"), adjust, holdout)


def ids_for_training(ledger: dict) -> list[str]:
    """調整用の ID だけを返す。"""
    return list(ledger.get("adjust") or [])

def assert_no_holdout_leak(ledger: dict, used_ids: list[str]) -> None:
    """使った ID にホールドアウトが混ざっていたら失敗する。"""
    leaked = set(ledger.get("holdout") or []).intersection(used_ids)
    if leaked:
        raise AssertionError(f"ホールドアウトが混ざった: {sorted(leaked)}")

ledger = json.loads(Path("eval_fixtures/es_ids.json").read_text(encoding="utf-8"))
used = ids_for_training(ledger)
assert len(used) == 12
assert_no_holdout_leak(ledger, used)
assert "mot_07" not in used

def ids_for_prompt_edit(ledger: dict)  -> list[str]:
    """プロンプト修正。adjustだけ。"""
    return ids_for_training(ledger)

def load_es_for_edit(directory: Path, ledger: dict, es_id: str) -> dict:
    """プロンプト修正のためにESを開く。holdoutは読まない。"""
    assert_no_holdout_leak(ledger, [es_id])
    allowed = set(ids_for_prompt_edit(ledger))
    if es_id not in allowed:
        raise AssertionError(f"調整用ではない: {es_id}")
    return load_es(directory, es_id)

ledger = json.loads(Path("eval_fixtures/es_ids.json").read_text(encoding="utf-8"))
opened = load_es_for_edit(Path("eval_fixtures/es"), ledger, "mot_01")
assert opened["id"] == "mot_01"
try:
    load_es_for_edit(Path("eval_fixtures/es"), ledger, "mot_07")
    raise SystemExit("holdout を開いてしまった")
except AssertionError:
    pass