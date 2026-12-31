from __future__ import annotations

# 子項目の重み。ラベルを付ける前に固定し、データからは変えない。
SUB_ITEM_WEIGHTS: dict[str, dict[str, float]] = {
    "response": {
        "intent": 0.6,
        "adaptive": 0.4,
    },
    "logic": {
        "contradiction": 0.4,
        "sequence": 0.35,
        "clarity_order": 0.25,
    },
    "continuity": {
        "motivation_link": 0.4,
        "reason_to_continue": 0.4,
        "initiative": 0.2,
    },
    "reproducibility": {
        "action": 0.4,
        "change": 0.3,
        "transfer": 0.3,
    },
}

ALLOWED_SUB_ITEM_SCORES = {1, 2, 3}


def parents_for_mode(mode: str) -> tuple[str, ...]:
    """そのESに付ける親項目。モードに応じて変える。"""
    shared_parents = ("response", "logic")
    if mode == "motivation":
        return shared_parents + ("continuity",)
    if mode == "episode":
        return shared_parents + ("reproducibility",)
    raise ValueError(f"不明なモード: {mode}")


def sub_item_keys_for_mode(mode: str) -> tuple[str, ...]:
    """そのモードの回答に付ける子項目キー。両方5つに、モード固有の3つを足す。"""
    keys: list[str] = []
    for parent in parents_for_mode(mode):
        keys.extend(SUB_ITEM_WEIGHTS[parent])
    return tuple(keys)


def empty_sub_item_scores(mode: str, value: int = 2) -> dict[str, int]:
    """モードどおりの8キーを、同じ仮点で埋めた辞書を返す。"""
    if value not in ALLOWED_SUB_ITEM_SCORES:
        raise ValueError("子項目の仮点は 1, 2, 3 のいずれかでなければなりません。")
    return {key: value for key in sub_item_keys_for_mode(mode)}


def parent_score(scores: dict[str, int], weights: dict[str, float]) -> float:
    """子項目の重み付き平均を計算する。点は 1 / 2 / 3 だけを許す。"""
    total = 0.0
    for key, weight in weights.items():
        if key not in scores:
            raise KeyError(f"子項目 {key} が見つかりません。")
        value = scores[key]
        if value not in ALLOWED_SUB_ITEM_SCORES:
            raise ValueError(f"子項目 {key} のスコアは 1, 2, 3 のいずれかでなければなりません。")
        total += value * weight
    # 0.35 などの二進小数で 2.4000000000000004 にならないよう、表示用に丸める。
    return round(total, 10)


def attach_parents(
    answer: dict,
    mode: str,
    weights: dict[str, dict[str, float]] | None = None,
) -> dict:
    """子項目から親を計算し、parent_scoresを置き換えた回答を返す。"""
    table = SUB_ITEM_WEIGHTS if weights is None else weights
    scores = answer.get("sub_item_scores")
    if not isinstance(scores, dict):
        raise ValueError("sub_item_scoresが見つかりません。")
    parent_scores = {
        parent: parent_score(scores, table[parent])
        for parent in parents_for_mode(mode)
    }
    updated = dict(answer)
    updated["parent_scores"] = parent_scores
    return updated


def attach_chain(
    chain: dict,
    weights: dict[str, dict[str, float]] | None = None,
) -> dict:
    """連鎖1本分の回答に、親の点を付ける。"""
    answers = chain.get("answers") or []
    mode = chain["mode"]
    updated = dict(chain)
    updated["answers"] = [
        attach_parents(answer, mode, weights) for answer in answers
    ]
    return updated


# 件数が足りないときだけ外す子項目。
_DROP = frozenset({"clarity_order", "initiative"})
# 比較用の完成件数。ES 16本 × 本質問4問。
COMPLETE_LABELED_COUNT = 64


def shrink_weights(
    weights: dict[str, dict[str, float]],
) -> dict[str, dict[str, float]]:
    """わかりやすい順番と熱意・積極性を外し、親の中で和を 1 に戻す。"""
    shrunk: dict[str, dict[str, float]] = {}
    for parent, table in weights.items():
        kept = {key: value for key, value in table.items() if key not in _DROP}
        if not kept:
            raise ValueError(f"残る子項目が無い: {parent}")
        total = sum(kept.values())
        shrunk[parent] = {key: value / total for key, value in kept.items()}
    return shrunk


def weights_for_count(
    labeled_count: int,
    weights: dict[str, dict[str, float]] | None = None,
) -> tuple[bool, dict[str, dict[str, float]]]:
    """64件未満なら縮めた重みを返す。戻りは (縮めたか, 重み)。"""
    table = SUB_ITEM_WEIGHTS if weights is None else weights
    if labeled_count >= COMPLETE_LABELED_COUNT:
        return False, table
    return True, shrink_weights(table)


def count_labeled(chains: list[dict]) -> int:
    """sub_item_scores が辞書の回答を数える。深掘りは別件にしない。"""
    count = 0
    for chain in chains:
        for answer in chain.get("answers") or []:
            if isinstance(answer.get("sub_item_scores"), dict):
                count += 1
    return count


def shrink_memo(shrunk: bool, weights: dict[str, dict[str, float]]) -> str:
    """判断のメモ本文。質問文の修正理由には使わない。"""
    if not shrunk:
        return "縮めていない。子項目は64件埋まった。重みはラベル前の定数のまま。\n"
    logic = weights["logic"]
    continuity = weights["continuity"]
    return (
        "縮めた。わかりやすい順番（clarity_order）と熱意・積極性（initiative）を外した。\n"
        f"論理的思考力の戻した重み: {logic}\n"
        f"継続性の戻した重み: {continuity}\n"
        "受け答えと再現性の重みは変えていない。\n"
        "このメモを見て、質問文と採点プロンプトは直していない。\n"
    )
