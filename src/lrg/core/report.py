"""A verdict as JSON or Markdown. Model text is untrusted and only ever appears inside a code fence."""

import json
import re
from collections.abc import Sequence
from dataclasses import asdict
from typing import Literal

from lrg.core.types import Failure, Verdict

MAX_FAILURES = 5
# terminal escapes and bidirectional overrides; newline and tab stay
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")

TEXT = {
    "vi": {
        "PROMOTE": "Bản mới không tệ hơn bản cũ quá mức cho phép, được phát hành.",
        "HOLD": "Chưa đủ bằng chứng để phát hành, giữ bản cũ.",
        "ROLLBACK": "Bản mới tệ hơn bản cũ, gỡ bản mới.",
        "PAUSE": "Hạ tầng của bản cũ đang lỗi, tạm dừng và không kết luận.",
        "reasons": "Lý do",
        "rows": "Số cặp",
        "header": "| Chỉ số | Bản cũ | Bản mới | Chênh lệch | Khoảng tin cậy |",
        "slices": "Lát cắt",
        "failures": "Câu bản mới sai mà bản cũ đúng",
    },
    "en": {
        "PROMOTE": "The candidate is not worse than the stable release by more than the margin: ship it.",
        "HOLD": "Not enough evidence to ship; keep the stable release.",
        "ROLLBACK": "The candidate is worse than the stable release: remove it.",
        "PAUSE": "The stable release has infrastructure errors; paused without a conclusion.",
        "reasons": "Reasons",
        "rows": "Pairs",
        "header": "| Metric | Stable | Candidate | Difference | Interval |",
        "slices": "Slices",
        "failures": "Rows the candidate gets wrong and the stable release gets right",
    },
}


def verdict_json(v: Verdict) -> str:
    return json.dumps(asdict(v), ensure_ascii=False, indent=2, allow_nan=False)


def printable(text: str) -> str:
    return CONTROL.sub("\ufffd", text)


def _name(text):
    """A name from the contract as a code span: no markup, links or extra table cells."""
    return "`" + " ".join(printable(text).split()).replace("`", "'").replace("|", "\\|") + "`"


def _table(header, metrics):
    rows = [
        f"| {_name(m.name)} | {m.stable:.3f} | {m.candidate:.3f} | {m.delta:+.3f} | {m.low:+.3f} .. {m.high:+.3f} |"
        for m in metrics
    ]
    return [header, "|---|---|---|---|---|", *rows]


def _fenced(text):
    text = printable(text)
    fence = "`" * max(3, 1 + max(map(len, re.findall("`+", text)), default=0))
    return [fence, text, fence]


def verdict_markdown(v: Verdict, failures: Sequence[Failure], lang: Literal["vi", "en"]) -> str:
    t = TEXT[lang]
    lines = [f"# {v.decision}: {_name(v.contract)}", "", t[v.decision], ""]
    lines += [f"{t['reasons']}: {', '.join(map(_name, v.reasons))}. {t['rows']}: {v.n}."]
    if v.metrics:
        lines += ["", *_table(t["header"], v.metrics)]
    if v.slices:
        lines += ["", f"## {t['slices']}", "", *_table(t["header"], v.slices)]
    if failures:
        lines += ["", f"## {t['failures']}"]
        for f in failures[:MAX_FAILURES]:
            expected = json.dumps(f.expected, ensure_ascii=False)
            block = f"id: {f.id}\ninput: {f.input}\nexpected: {expected}\nstable: {f.stable}\ncandidate: {f.candidate}"
            if f.reasons:
                block += f"\nreasons: {', '.join(f.reasons)}"
            lines += ["", *_fenced(block)]
    return "\n".join(lines) + "\n"
