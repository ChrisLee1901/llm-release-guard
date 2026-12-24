import json

import pytest

from lrg.core.io import InputError, pair, read_rows
from lrg.core.types import Row


def line(i="1", **kw):
    return json.dumps({"id": i, "input": "câu", "output": "đáp", **kw}, ensure_ascii=False)


def test_reads_bom_crlf_blank_lines_and_all_fields():
    full = line("2", expected={"a": 1}, slices=["qa"], tool_calls=[{"name": "f"}], latency_ms=1.5, completion_tokens=3)
    first, second = read_rows("\ufeff" + line(note="ignored") + "\r\n\r\n" + full + "\r\n")
    assert first == Row("1", "câu", "đáp")
    assert second == Row("2", "câu", "đáp", {"a": 1}, ({"name": "f"},), "stop", 1.5, 3, None, ("qa",))


def test_unicode_line_separator_stays_inside_a_string():
    assert read_rows(line(output="a\u2028b"))[0].output == "a\u2028b"


@pytest.mark.parametrize(
    "bad, message",
    [
        ("{oops", "JSON"),
        ("[1]", "object"),
        (line("1"), "id '1'"),
        (json.dumps({"id": "3", "input": "x"}), "output"),
        (line("3", slices="qa"), "slices"),
        (line("3", latency_ms="fast"), "latency_ms"),
        (line("3", tool_calls=[1]), "tool_calls"),
        (line("3", latency_ms=float("nan")), "JSON"),
        (line("3").replace("}", ', "latency_ms": 1e999}'), "latency_ms"),
        (line("3", latency_ms=-1), "latency_ms"),
        (line("3", latency_ms=10**400), "latency_ms"),
        (line("3", completion_tokens=-1), "completion_tokens"),
        (line("3").replace("}", ', "output": "x"}'), "JSON"),
        (line("3").replace("}", ', "expected": ' + "[" * 900 + "]" * 900 + "}"), "JSON"),
    ],
)
def test_bad_line_is_reported_with_its_number(bad, message):
    with pytest.raises(InputError, match=message) as e:
        read_rows(line("1") + "\n" + line("2") + "\n" + bad)
    assert e.value.line == 3


@pytest.mark.parametrize("text", ["", "\n \n"])
def test_empty_file(text):
    with pytest.raises(InputError) as e:
        read_rows(text)
    assert e.value.line is None


def test_pair_follows_stable_and_fills_what_the_candidate_lacks():
    stable = [Row("1", "a", "x", "gold", slices=("qa",)), Row("2", "b", "y", "gold2")]
    pairs = pair(stable, [Row("1", "a", "z")])
    assert [s.id for s, _ in pairs] == ["1", "2"]
    assert pairs[0][1] == Row("1", "a", "z", "gold", slices=("qa",))
    assert pairs[1][1] == Row("2", "b", "", "gold2", error="missing")


@pytest.mark.parametrize(
    "candidate, message",
    [
        (Row("9", "a", "z"), "9"),
        (Row("1", "khác", "z"), "input"),
        (Row("1", "a", "z", "other"), "expected"),
    ],
)
def test_pair_rejects_a_candidate_from_other_data(candidate, message):
    with pytest.raises(InputError, match=message):
        pair([Row("1", "a", "x", "gold")], [candidate])
