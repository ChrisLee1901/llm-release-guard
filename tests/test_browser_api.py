"""lrg.core.browser.run is what the web page calls: same verdict as `lrg gate`, errors as data."""

import json
from pathlib import Path

import pytest

from lrg import cli
from lrg.core import browser

ROOT = Path(__file__).parents[1]
SAMPLES = ROOT / "web" / "public" / "samples"
CONTRACT = ROOT / "contracts" / "massive-json.toml"
ROW = '{"id": "a", "input": "x", "expected": "1", "output": "1"}\n'
EXACT = 'name = "c"\nfamily = "exact"\nprimary = ["match"]\n'
CASES = [
    ("stable", "good-reworded", "PROMOTE", "massive-json-good-reworded"),
    ("stable", "no-calendar", "ROLLBACK", "massive-json-no-calendar"),
    ("stable-100", "wrong-template-100", "HOLD", "massive-json-wrong-template-100"),
]


def read(path):
    return path.read_bytes().decode("utf-8")


def run(contract, stable, candidate):
    return json.loads(browser.run(contract, stable, candidate))


@pytest.mark.parametrize("stable, candidate, decision, record", CASES)
def test_samples_match_the_cli_and_the_replay(tmp_path, capsys, stable, candidate, decision, record):
    a, b, out = SAMPLES / f"{stable}.jsonl", SAMPLES / f"{candidate}.jsonl", tmp_path / "v.json"
    with pytest.raises(SystemExit):
        cli.main(["gate", f"--contract={CONTRACT}", f"--stable={a}", f"--candidate={b}", f"--json={out}"])
    got = run(read(CONTRACT), read(a), read(b))
    assert got["ok"] and got["verdict"]["decision"] == decision
    assert got["verdict"] == json.loads(out.read_text(encoding="utf-8"))
    assert got["markdown"]["vi"] == capsys.readouterr().out
    assert got["markdown"]["en"].startswith(f"# {decision}")
    assert got["contract"] == {"margin": 0.05, "alpha": 0.05, "min_samples": 300, "primary": ["intent", "slots_f1"]}
    replay = json.loads(read(ROOT / "web" / "public" / "data" / f"{record}.json"))
    for key in ("decision", "reasons", "metrics", "slices", "n"):
        assert got["verdict"][key] == replay["verdict"][key]
    assert got["failures_total"] == replay["failures_total"]
    assert len(got["failures"]) == min(20, got["failures_total"])


@pytest.mark.parametrize(
    "contract, stable, candidate, where, line, text",
    [
        (EXACT, ROW + "not json\n", ROW, "stable", 2, "JSON hỏng"),
        (EXACT, ROW, ROW + ROW, "candidate", 2, "trùng"),
        (EXACT, ROW, ROW.replace('"a"', '"b"'), None, None, "id lạ"),
        (EXACT, ROW.replace('"expected": "1", ', ""), ROW.replace('"expected": "1", ', ""), None, None, "expected"),
        ("name = ", ROW, ROW, "contract", None, "TOML hỏng"),
        (
            'name = "c"\nfamily = "custom"\nprimary = ["x"]\n[options]\nfunction = "a.py:f"\n',
            ROW,
            ROW,
            "contract",
            None,
            "custom",
        ),
    ],
)
def test_bad_input_is_an_answer_not_a_crash(contract, stable, candidate, where, line, text):
    got = run(contract, stable, candidate)
    assert got["ok"] is False and got["where"] == where and got["line"] == line
    assert text in got["error"]


@pytest.mark.parametrize(
    "raw",
    [
        ROW.replace("\n", "\r") + ROW.replace('"a"', '"b"'),
        ROW.replace(", ", ",\r"),
        "\ufeff" + ROW.replace("\n", "\r\n"),
    ],
)
def test_line_endings_are_read_like_the_cli(tmp_path, raw):
    contract, rows, out = tmp_path / "c.toml", tmp_path / "a.jsonl", tmp_path / "v.json"
    contract.write_text(EXACT, encoding="utf-8")
    rows.write_bytes(raw.encode())
    with pytest.raises(SystemExit) as end:
        cli.main(["gate", f"--contract={contract}", f"--stable={rows}", f"--candidate={rows}", f"--json={out}"])
    got = run(EXACT, raw, raw)
    assert got["ok"] == (end.value.code != cli.BAD_INPUT)
    if got["ok"]:
        assert got["verdict"] == json.loads(out.read_text(encoding="utf-8"))


def test_byte_order_mark_and_lone_surrogate():
    odd = ROW.replace('"output": "1"', '"output": "\\ud800"')
    result = browser.run("\ufeff" + EXACT, "\ufeff" + ROW, odd)
    result.encode("utf-8")  # must survive the trip to JavaScript
    assert json.loads(result)["verdict"]["reasons"] == ["too_few_samples"]
