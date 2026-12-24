import json
import sys
from collections import Counter
from pathlib import Path

KAGGLE = Path(__file__).parents[1]
sys.path.insert(0, str(KAGGLE / "src"))

import data  # noqa: E402


def raw(i, partition, utt, scenario="alarm"):
    return {"id": str(i), "partition": partition, "scenario": scenario, "intent": "x",
            "utt": utt, "annot_utt": utt}


def fake():
    rows = [raw(i, "train", f"train {i}") for i in range(20)]
    rows += [raw(100 + i, "dev", f"dev {i}", "alarm" if i % 4 else "play") for i in range(1700)]
    rows += [raw(5000 + i, "test", f"test {i}") for i in range(1100)]
    return rows


def test_slots():
    assert data.slots("đặt báo thức lúc [time : chín giờ sáng]") == {"time": ["chín giờ sáng"]}
    assert data.slots("[date : mai] và [date : mốt]") == {"date": ["mai", "mốt"]}
    assert data.slots("xin chào") == {}


def test_dedupe_is_nfc_lowercase_and_ordered():
    nfd = "ba\u0309n"  # NFD form of "bản"
    rows = [raw(1, "train", "Bản"), raw(2, "train", "bản"), raw(3, "dev", nfd),
            raw(4, "dev", "mới"), raw(5, "test", "MỚI"), raw(6, "test", "khác")]
    d = data.dedupe(rows)
    assert {k: [r["id"] for r in v] for k, v in d.items()} == {
        "train": ["1"], "dev": ["4"], "test": ["6"]}


def test_split_sizes_disjoint_stratified_deterministic():
    s = data.split(fake())
    assert {k: len(v) for k, v in s.items()} == {
        "examples": 20, "smoke": 100, "offline": 600, "probe1": 300, "probe2": 300,
        "probe3": 300, "truth": 1000}
    ids = [r["id"] for v in s.values() for r in v]
    assert len(ids) == len(set(ids))
    assert Counter(r["scenario"] for r in s["smoke"]) == {"alarm": 75, "play": 25}
    assert data.split(list(reversed(fake()))) == s


def test_small_dev_shrinks_only_offline():
    rows = [r for r in fake() if r["partition"] != "dev" or int(r["id"]) < 100 + 1500]
    s = data.split(rows)
    assert [len(s[k]) for k in ("smoke", "offline", "probe1", "probe2", "probe3")] == [
        100, 500, 300, 300, 300]


def load(name):
    text = (KAGGLE / "data" / f"{name}.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines()]


def test_committed_files():
    examples, smoke, extra = load("examples"), load("smoke"), load("offline100")
    assert len(smoke) == len(extra) == 100
    ids = [r["id"] for r in examples + smoke + extra]
    assert len(ids) == len(set(ids))
    seen = {data.norm(r["input"]) for r in examples}
    assert not seen & {data.norm(r["input"]) for r in smoke + extra}
    assert not {data.norm(r["input"]) for r in smoke} & {data.norm(r["input"]) for r in extra}
    for r in examples + smoke + extra:
        assert set(r) == {"id", "input", "expected", "slices"}
        assert set(r["expected"]) == {"intent", "slots"} and len(r["slices"]) == 1
