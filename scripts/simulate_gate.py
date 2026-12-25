"""Error rates of the offline gate on simulated paired outcomes; writes docs/gate-power.md."""

import io
import random
import sys
from collections import Counter
from dataclasses import replace
from itertools import product
from pathlib import Path

from lrg.core.gate import decide_scores
from lrg.core.types import Contract, Score, ScoredPair

SEED, REPS = 20261225, 800
NAMES = ("intent", "slots_f1")  # the two primary metrics of massive-json
DECISIONS = ("PROMOTE", "HOLD", "ROLLBACK")


def simulate(
    *, drop: float, n: int = 600, change: float = 0.10, metrics: int = 1, anchor: bool = False
) -> dict[str, float]:
    """Share of each decision when a share `change` of rows flips per metric and the true mean falls by `drop`.

    anchor: the drop is against the anchor release, and this release equals the one before it (ADR 0006)."""
    assert 0 <= drop <= change <= 1
    # (stable, candidate) for one metric: got worse, got better, unchanged
    outcomes = ((1.0, 0.0), (0.0, 1.0), (1.0, 1.0))
    odds = ((change + drop) / 2, (change - drop) / 2, 1 - change)
    names = NAMES[:metrics]
    rows, weights = [], []
    for combo in product(range(3), repeat=metrics):  # metrics change independently of each other
        stable, candidate = (
            Score("x", {m: outcomes[i][side] for m, i in zip(names, combo, strict=True)}) for side in (0, 1)
        )
        rows.append(ScoredPair("x", stable, candidate, False, False, None, None, None, None, ()))
        weight = 1.0
        for i in combo:
            weight *= odds[i]
        weights.append(weight)
    contract = Contract("sim", "structured", 0.05, 0.05, n, names, (), None, None, {}, None)
    rng = random.Random(SEED)

    def decide():
        sample = rng.choices(rows, weights, k=n)
        pairs = [replace(r, stable=r.candidate) for r in sample] if anchor else sample
        return decide_scores(contract, pairs, anchor=sample if anchor else None, stable_id="s", candidate_id="c")

    seen = Counter(decide().decision for _ in range(REPS))
    return {d: seen[d] / REPS for d in DECISIONS}


def _table(header, settings):
    lines = [f"| {header} | Tụt thật (điểm) | Chỉ số chính | PROMOTE | HOLD | ROLLBACK |", "|" + "---|" * 6]
    for label, n, change in settings:
        for points in (0, 1, 2, 3, 5, 10, 20):
            if points > round(change * 100):
                continue
            for metrics in (1, 2):
                r = simulate(drop=points / 100, n=n, change=change, metrics=metrics)
                cells = " | ".join(f"{r[d]:.0%}" for d in DECISIONS)
                lines.append(f"| {label} | {points} | {metrics} | {cells} |")
    return "\n".join(lines)


def main():
    by_n = _table("n", [(n, n, 0.10) for n in (100, 300, 600, 900)])
    by_change = _table("Câu đổi kết quả", [(f"{c:.0%}", 600, c) for c in (0.02, 0.05, 0.20)])
    two = simulate(drop=0.02, metrics=2)["ROLLBACK"]
    one = simulate(drop=0.01, metrics=2)["ROLLBACK"]
    text = f"""# Tỉ lệ sai của cổng offline (mô phỏng)

**Bản tụt thật 1-2 điểm bị gỡ khá thường xuyên:** ở n = 600, hai chỉ số chính, 10% câu đổi kết quả, tỉ lệ
`ROLLBACK` là {one:.0%} khi tụt 1 điểm và {two:.0%} khi tụt 2 điểm. Lý do: phép kiểm "tệ hơn" so với 0, không
so với `margin` (ADR 0002). Luật giữ nguyên.

Đây là số **mô phỏng**, không phải đo trên model. Sinh bằng `uv run python scripts/simulate_gate.py`
(seed {SEED}, {REPS} lần mỗi dòng), `margin` 0,05, `alpha` 0,05, `min_samples` đặt bằng `n`, không lát cắt,
không câu lỗi. Mọi dòng dùng chung seed; sai số do mô phỏng tới khoảng ±3,5 điểm phần trăm mỗi ô (95%).
Mỗi câu đổi kết quả độc lập trên từng chỉ số; hai chỉ số cùng tụt một mức và độc lập với nhau.

## Theo số câu, 10% câu đổi kết quả

{by_n}

## Theo tỉ lệ câu đổi kết quả, n = 600

{by_change}
"""
    (Path(__file__).parents[1] / "docs" / "gate-power.md").write_text(text, encoding="utf-8", newline="\n")
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")  # a Windows console defaults to cp1252
    print(text)


if __name__ == "__main__":
    main()
