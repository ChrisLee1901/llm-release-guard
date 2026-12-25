import json
from dataclasses import replace
from pathlib import Path

import pytest
from llama import FakeLlama

from lrg.core.config import load_contract, load_release, release_id
from lrg.core.gate import decide
from lrg.core.io import pair, read_rows
from lrg.run.runner import load_examples, load_split, run_split

ROOT = Path(__file__).parents[2]
RELEASE = load_release(ROOT / "releases/massive-json/bad-half-labels.toml")  # no examples: fast prompts
RELEASE = replace(RELEASE, prompt={**RELEASE.prompt, "schema": "contracts/schemas/massive.json"})
ITEMS = load_split("smoke", ROOT)
IDS = [i["id"] for i in ITEMS]


def run(fake, out, items=ITEMS, release=RELEASE, **kw):
    return run_split(release, items, fake.url, out, root=ROOT, **kw)


def rows(path):
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]


def test_rows_are_valid_gate_input(tmp_path):
    with FakeLlama(ITEMS, {IDS[3]: "wrong"}) as fake:
        summary = run(fake, tmp_path / "a.jsonl")
    assert (summary.total, summary.called, summary.errors) == (100, 100, 0)
    assert summary.release_id == release_id(RELEASE, ROOT)
    got = read_rows((tmp_path / "a.jsonl").read_text(encoding="utf-8"))
    assert [r.id for r in got] == IDS
    assert got[0].expected == ITEMS[0]["expected"] and got[0].slices == tuple(ITEMS[0]["slices"])
    assert got[0].latency_ms == 150.0 and got[0].completion_tokens == 9
    assert {r["release_id"] for r in rows(tmp_path / "a.jsonl")} == {summary.release_id}


def test_examples_come_from_the_file_the_release_names(tmp_path):
    (tmp_path / "data/splits").mkdir(parents=True)
    for path, word in (("data/splits/examples.jsonl", "a"), ("pool.jsonl", "b")):
        (tmp_path / path).write_text(json.dumps({"input": word, "expected": word}) + "\n", encoding="utf-8")
    default = replace(RELEASE, prompt={"examples": 1})
    own = replace(RELEASE, prompt={"examples": 1, "examples_file": "pool.jsonl"})
    pools = [load_examples(r, tmp_path) for r in (default, own)]
    assert [p.rows[0]["input"] for p in pools if p] == ["a", "b"]
    assert load_examples(default, tmp_path) is pools[0]  # shared, not built again
    assert load_examples(replace(RELEASE, prompt={"examples": 0}), tmp_path) is None


def test_warm_up_sends_the_first_row_once_and_records_nothing(tmp_path):
    with FakeLlama(ITEMS) as fake:
        run(fake, tmp_path / "a.jsonl")
        assert fake.calls == [IDS[0], *IDS]
        fake.calls.clear()
        run(fake, tmp_path / "a.jsonl")  # nothing left: not even a warm-up
        assert fake.calls == []


def test_resume_after_40_rows_calls_only_the_other_60(tmp_path):
    out = tmp_path / "a.jsonl"
    with FakeLlama(ITEMS) as fake:
        run(fake, out, ITEMS[:40])
        with out.open("ab") as f:
            f.write(b'{"id": "9')  # cut in half when the process died
        fake.calls.clear()
        summary = run(fake, out)
        assert fake.calls == [IDS[0], *IDS[40:]] and summary.called == 60
    assert [r["id"] for r in rows(out)] == IDS


def test_another_release_may_not_continue_the_file(tmp_path):
    out = tmp_path / "a.jsonl"
    with FakeLlama(ITEMS) as fake:
        run(fake, out, ITEMS[:5])
        before = out.read_bytes()
        fake.calls.clear()
        other = replace(RELEASE, sampling={**RELEASE.sampling, "max_tokens": 16})
        with pytest.raises(ValueError, match="release_id"):
            run(fake, out, release=other)
        with pytest.raises(ValueError, match="id"):
            run(fake, out, load_split("offline", ROOT)[:5])
        assert out.read_bytes() == before and fake.calls == []


def test_a_failed_call_is_a_row_not_the_end(tmp_path):
    how = dict(zip(IDS[1:6], ("hang", "500", "close", "400", "unparsed"), strict=True))
    out = tmp_path / "a.jsonl"
    with FakeLlama(ITEMS, how) as fake:
        summary = run(fake, out, ITEMS[:10], timeout=0.3)
        got = {r["id"]: r for r in rows(out)}
        assert len(got) == 10 and summary.errors == 4
        assert got[IDS[1]]["error"] == "timeout"
        assert got[IDS[2]]["error"].startswith("HTTP 500")
        assert got[IDS[3]]["error"].startswith("connection")
        assert got[IDS[4]]["error"].startswith("rejected")
        # the model wrote something the server cannot parse: its answer is bad, the server is fine
        assert "error" not in got[IDS[5]] and got[IDS[5]]["output"] == ""
        assert len(read_rows(out.read_text(encoding="utf-8"))) == 10

        fake.behaviour.clear()
        fake.calls.clear()
        assert run(fake, out, ITEMS[:10]).errors == 0  # rows with an error run again
        assert sorted(fake.calls[1:]) == sorted(IDS[1:5])


def test_missing_timings_give_no_latency_and_slow_replies_are_caught(tmp_path):
    contract = replace(load_contract(ROOT / "contracts/massive-json.toml"), min_samples=100)
    texts = {}
    for name, how in (("ok", None), ("slow", "slow"), ("blind", "no_timings")):
        with FakeLlama(ITEMS, dict.fromkeys(IDS, how)) as fake:
            run(fake, tmp_path / name)
        texts[name] = read_rows((tmp_path / name).read_text(encoding="utf-8"))
    assert texts["blind"][0].latency_ms is None

    def verdict(name):
        return decide(contract, pair(texts["ok"], texts[name]), stable_id="a", candidate_id="b")

    assert verdict("ok").decision == "PROMOTE"
    assert verdict("slow").reasons == ("latency_up",)
    assert verdict("blind").reasons == ("no_latency_data",)


def test_one_fake_run_of_each_other_family(tmp_path):
    for contract, split in (("massive-intent", "smoke"), ("qa-short", "xquad"), ("tool-call", "bfcl")):
        release = load_release(ROOT / f"releases/{contract}/stable.toml")
        release = replace(release, prompt={**release.prompt, "examples": 0})
        items = load_split(split, ROOT)
        out = tmp_path / f"{contract}.jsonl"
        with FakeLlama(items) as fake:
            run(fake, out, items, release)
        got = read_rows(out.read_text(encoding="utf-8"))
        v = decide(load_contract(ROOT / f"contracts/{contract}.toml"), pair(got, got), stable_id="a", candidate_id="a")
        want = 300 if contract == "massive-intent" else 100
        assert v.decision == ("HOLD" if want == 300 else "PROMOTE"), contract  # HOLD: smoke is under min_samples
        assert v.metrics[0].stable == 1.0, contract
