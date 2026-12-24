import json
import re
import shutil
from pathlib import Path

import pytest

from lrg import cli
from lrg.core.config import load_contract
from lrg.core.gate import find_failures
from lrg.core.io import pair, read_rows
from lrg.core.report import verdict_markdown
from lrg.core.types import Failure, MetricResult, Verdict

EXAMPLES = Path(__file__).parents[1] / "examples"


def run(*args):
    with pytest.raises(SystemExit) as e:
        cli.main([str(a) for a in args])
    return e.value.code


def gate(candidate, *extra, stable=EXAMPLES / "stable.jsonl", contract=EXAMPLES / "contract.toml"):
    return run("gate", "--contract", contract, "--stable", stable, "--candidate", candidate, *extra)


def head(tmp_path, name, n=50):
    path = tmp_path / f"{name}.jsonl"
    lines = (EXAMPLES / f"{name}.jsonl").read_text(encoding="utf-8").splitlines(keepends=True)
    path.write_text("".join(lines[:n]), encoding="utf-8")
    return path


@pytest.mark.parametrize("name, code, decision", [("good", 0, "PROMOTE"), ("bad", 1, "ROLLBACK")])
def test_gate(tmp_path, capsys, name, code, decision):
    out = tmp_path / "verdict.json"
    assert gate(EXAMPLES / f"{name}.jsonl", "--json", out) == code
    verdict = json.loads(out.read_text(encoding="utf-8"))
    assert verdict["decision"] == decision
    assert verdict["n"] == 300
    assert verdict["stable_id"] != verdict["candidate_id"]
    assert decision in capsys.readouterr().out


def test_hold(tmp_path):
    assert gate(head(tmp_path, "good"), stable=head(tmp_path, "stable")) == 2


def test_anchor(capsys):
    assert gate(EXAMPLES / "good.jsonl", "--anchor", EXAMPLES / "stable.jsonl") == 0
    assert gate(EXAMPLES / "bad.jsonl", "--anchor", EXAMPLES / "stable.jsonl") == 1


@pytest.mark.parametrize(
    "text, message",
    [
        ('{"id": "q000", "input": "x", "output": "1"}\nnot json\n', "dòng 2"),
        ('{"id": "nope", "input": "x", "output": "1"}\n', "id lạ"),
        ("", "rỗng"),
    ],
)
def test_bad_input(tmp_path, capsys, text, message):
    path = tmp_path / "c.jsonl"
    path.write_text(text, encoding="utf-8")
    assert gate(path) == 3
    err = capsys.readouterr().err
    assert message in err
    assert "Traceback" not in err


def test_bad_files_and_usage(tmp_path, capsys):
    broken = tmp_path / "c.toml"
    broken.write_text("name =", encoding="utf-8")
    assert gate(tmp_path / "missing.jsonl") == 3
    assert gate(EXAMPLES / "good.jsonl", contract=broken) == 3
    assert gate(EXAMPLES / "good.jsonl", "--json", tmp_path) == 3  # a folder cannot be written
    assert run("gate") == 3  # argparse would exit 2, which reads as HOLD
    assert run("gate", "--typo") == 3
    assert run() == 3
    assert "Traceback" not in capsys.readouterr().err


def test_unexpected_error_is_not_a_rollback(monkeypatch, capsys):
    def boom(*a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr(cli, "decide", boom)
    assert gate(EXAMPLES / "good.jsonl") == 3
    assert "boom" in capsys.readouterr().err


def selftest(rerun, bad):
    return run(
        "selftest",
        "--contract",
        EXAMPLES / "contract.toml",
        "--stable",
        EXAMPLES / "stable.jsonl",
        "--rerun",
        EXAMPLES / f"{rerun}.jsonl",
        "--bad",
        EXAMPLES / f"{bad}.jsonl",
    )


@pytest.mark.parametrize(
    "rerun, bad, code, failed",
    [("good", "bad", 0, []), ("bad", "bad", 1, ["--rerun"]), ("good", "good", 1, ["--bad"])],
)
def test_selftest(capsys, rerun, bad, code, failed):
    assert selftest(rerun, bad) == code
    out = capsys.readouterr().out
    assert [flag for flag in ("--rerun", "--bad") if flag in out] == failed


def test_failures_are_what_only_the_candidate_gets_wrong():
    contract = load_contract(EXAMPLES / "contract.toml")
    rows = pair(*(read_rows((EXAMPLES / f"{n}.jsonl").read_text(encoding="utf-8")) for n in ("stable", "bad")))
    failures = find_failures(contract, rows, 1000)
    assert len(failures) == 45
    assert all(f.stable == str(f.expected) != f.candidate for f in failures)
    assert len(find_failures(contract, rows, 3)) == 3


@pytest.mark.parametrize("lang", ["vi", "en"])
def test_markdown_keeps_model_output_inside_the_fence(lang):
    hostile = "```\n# not a heading\n````\n<script>"
    failures = [Failure(f"id{i}", "in", "exp", "ok", hostile, ()) for i in range(7)]
    text = verdict_markdown(Verdict("HOLD", ("inconclusive:match",), (), (), 300, "c", "s", "k"), failures, lang)
    assert "HOLD" in text
    assert text.count("\n`````\n") == 10  # five failures, opened and closed
    assert "id4" in text
    assert "id5" not in text


def test_examples_are_usable_from_another_folder(tmp_path, monkeypatch):
    for f in EXAMPLES.iterdir():
        shutil.copy(f, tmp_path)
    monkeypatch.chdir(tmp_path)
    assert gate("good.jsonl", stable=Path("stable.jsonl"), contract=Path("contract.toml")) == 0


def test_a_crash_before_the_command_runs_is_not_a_rollback(monkeypatch):
    def missing(name):
        raise ModuleNotFoundError(name)

    monkeypatch.setattr(cli, "version", missing)
    assert gate(EXAMPLES / "good.jsonl") == 3


def test_markdown_shows_names_from_files_as_plain_text():
    name = "x`|\n# <img src=x> ![a](http://b)"
    m = MetricResult(name, 300, 1.0, 1.0, 0.0, 0.0, 0.0)
    text = verdict_markdown(Verdict("HOLD", (name,), (m,), (m,), 300, name, "s", "k"), [], "en")
    assert "\n# <img" not in text
    for line in text.splitlines():
        if "<img" in line:
            outside = re.sub(r"`[^`]*`", "", line)
            assert "<img" not in outside and "![" not in outside
            assert not line.startswith("|") or len(re.findall(r"(?<!\\)\|", line)) == 6


def test_control_characters_never_reach_the_terminal(tmp_path, capsys):
    hostile = "\x1b]0;owned\x07\x1b[2J\r\x9b1m\u202eabc"
    text = verdict_markdown(
        Verdict("HOLD", ("x",), (), (), 300, "c", "s", "k"), [Failure("i", "a\nb\tc", "e", "ok", hostile, ())], "vi"
    )
    assert "a\nb\tc" in text
    path = tmp_path / "c.jsonl"
    path.write_text(json.dumps({"id": hostile, "input": "x", "output": "1"}), encoding="utf-8")
    assert gate(path) == 3
    err = capsys.readouterr().err
    assert "id lạ" in err
    assert not set(hostile) - set("]0;owned[2J1mabc") & set(text + err)
