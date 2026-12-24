"""Read JSONL result files (they may be uploaded by a user) and pair two of them."""

from dataclasses import replace

from lrg.core.text import loads
from lrg.core.types import Row


class InputError(ValueError):
    def __init__(self, message: str, line: int | None = None):
        super().__init__(f"dòng {line}: {message}" if line else message)
        self.line = line


def _is(*types):
    return lambda v: isinstance(v, types) and not isinstance(v, bool)


def _size(*types):
    # NaN and infinity would make every "too slow" comparison false
    return lambda v: _is(*types)(v) and 0 <= v <= 1e12


def _list_of(kind):
    return lambda v: isinstance(v, list) and all(isinstance(x, kind) for x in v)


# optional fields; null or absent gives the Row default
OPTIONAL = {
    "tool_calls": _list_of(dict),
    "finish_reason": _is(str),
    "latency_ms": _size(int, float),
    "completion_tokens": _size(int),
    "error": _is(str),
    "slices": _list_of(str),
}


def _row(text, number):
    try:
        d = loads(text)
    except ValueError as e:
        raise InputError(f"JSON hỏng ({e})", number) from e
    if not isinstance(d, dict):
        raise InputError("mỗi dòng phải là một JSON object", number)
    if _is(int)(d.get("id")):
        d["id"] = str(d["id"])
    for key in ("id", "input", "output"):
        if not isinstance(d.get(key), str):
            raise InputError(f"thiếu hoặc sai kiểu {key!r} (cần chuỗi)", number)
    fields = {}
    for key, valid in OPTIONAL.items():
        if (value := d.get(key)) is not None:
            if not valid(value):
                raise InputError(f"sai kiểu hoặc giá trị {key!r}", number)
            fields[key] = tuple(value) if isinstance(value, list) else value
    return Row(d["id"], d["input"], d["output"], d.get("expected"), **fields)


def read_rows(text: str) -> list[Row]:
    rows, seen = [], set()
    # split on "\n" only: splitlines() would also cut at U+2028 inside a JSON string
    for number, line in enumerate(text.removeprefix("\ufeff").split("\n"), 1):
        if not line.strip():
            continue
        row = _row(line.strip(), number)
        if row.id in seen:
            raise InputError(f"id {row.id!r} bị trùng", number)
        seen.add(row.id)
        rows.append(row)
    if not rows:
        raise InputError("file rỗng")
    return rows


def pair(stable: list[Row], candidate: list[Row]) -> list[tuple[Row, Row]]:
    """In stable order. A row the candidate lacks becomes an error row; data that differs is rejected."""
    others = {r.id: r for r in candidate}
    if unknown := others.keys() - {r.id for r in stable}:
        raise InputError(f"candidate có id lạ: {', '.join(sorted(unknown)[:5])}")
    pairs = []
    for s in stable:
        c = others.get(s.id) or Row(s.id, s.input, "", error="missing")
        if c.input != s.input:
            raise InputError(f"id {s.id!r}: input hai file khác nhau")
        if s.expected is not None and c.expected is not None and s.expected != c.expected:
            raise InputError(f"id {s.id!r}: expected hai file khác nhau")
        # both sides are scored against the same answer and counted in the same slices
        expected = c.expected if s.expected is None else s.expected
        slices = s.slices or c.slices
        pairs.append((replace(s, expected=expected, slices=slices), replace(c, expected=expected, slices=slices)))
    return pairs
