# Add a contract for your own data in 15 minutes

A **contract** says what "not worse" means for one kind of output. You give the gate a contract and two result files,
one from the release in use (**stable**) and one from the new one (**candidate**), made on the same inputs. It answers
`PROMOTE`, `ROLLBACK`, `HOLD` or `PAUSE`. It never calls a model to judge: the rules are code.

You need [git](https://git-scm.com/) and [uv](https://docs.astral.sh/uv/). No GPU and no model. Run every command from
the root of the repository; each is one line and works in bash and PowerShell.

```
git clone https://github.com/ChrisLee1901/llm-release-guard
cd llm-release-guard
```

Keep your own files in a folder of their own, `my-contract/` below. Do not put a new file in `contracts/`: the
repository's tests expect only its own contracts there.

## The example

A shop sorts customer messages into three labels: `order_status`, `refund`, `opening_hours`. The answers below are
made up by a few lines of code, not by a model, so that you can see each decision. Create these two files.

`my-contract/contract.toml`

```toml
name = "shop-intent"
family = "exact"              # the output is one value: a label, a number
margin = 0.05                 # a drop of 5 points or more must never pass
alpha = 0.05                  # one-sided error level
min_samples = 300             # fewer paired rows than this: HOLD
primary = ["match"]           # the metric of this family
slices = ["no_diacritics", "long", "has_number"]
```

`my-contract/make_rows.py`

```python
import json
import unicodedata
from pathlib import Path

HERE = Path(__file__).parent
MESSAGES = {
    "order_status": "đơn hàng {n} của tôi đang ở đâu",
    "refund": "tôi muốn hoàn tiền cho đơn {n}",
    "opening_hours": "cửa hàng mở cửa lúc mấy giờ",
}


def plain(text):
    """The text as typed without Vietnamese marks."""
    text = unicodedata.normalize("NFD", text.replace("đ", "d"))
    return "".join(c for c in text if not unicodedata.combining(c))


def tags(text):
    """The slices of one input. Copy this into the code that writes your own files."""
    found = []
    if text.isascii():
        found.append("no_diacritics")
    if len(text) >= 80:
        found.append("long")
    if any(c.isdigit() for c in text):
        found.append("has_number")
    return found


rows = []
for i in range(300):
    label = list(MESSAGES)[i % 3]
    text = MESSAGES[label].format(n=1000 + i)
    if i % 5 == 0:
        text += ", mình đã nhắn hỏi từ hôm qua mà chưa thấy ai trả lời, shop xem giúp mình với nhé"
    if i % 4 == 0:
        text = plain(text)
    rows.append((i, text, label))


def write(name, is_wrong):
    with open(HERE / f"{name}.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for i, text, label in rows:
            output = "other" if is_wrong(i, label) else label
            row = {"id": str(i), "input": text, "expected": label, "output": output, "slices": tags(text)}
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


write("stable", lambda i, label: i % 10 == 0)  # the release in use: 90% right
write("rerun", lambda i, label: i % 10 == 0)  # the same release run again
write("good", lambda i, label: i % 10 == 1)  # other mistakes, same rate
write("bad", lambda i, label: label == "refund")  # never says "refund"
write("uneven", lambda i, label: i % 20 in (4, 8))  # as good overall, worse on text without marks
```

Make the files, then compare:

```
uv run python my-contract/make_rows.py
uv run lrg gate --contract my-contract/contract.toml --stable my-contract/stable.jsonl --candidate my-contract/good.jsonl
uv run lrg gate --contract my-contract/contract.toml --stable my-contract/stable.jsonl --candidate my-contract/bad.jsonl
uv run lrg gate --contract my-contract/contract.toml --stable my-contract/stable.jsonl --candidate my-contract/uneven.jsonl
```

| Candidate | Decision | Reason | Exit code |
|---|---|---|---|
| `good` | `PROMOTE` | `not_worse` | 0 |
| `bad` | `ROLLBACK` | `worse:match` | 1 |
| `uneven` | `HOLD` | `slice_drop:no_diacritics` | 2 |

The report is in Vietnamese; the decision and the reason codes are the words above. The exit code is `$?` in bash and
`$LASTEXITCODE` in PowerShell. Bad input exits with 3, so a mistake never looks like a decision. Add
`--json my-contract/verdict.json` to save the numbers.

Then check that your contract tells a good release from a broken one. It passes when the rerun gets `PROMOTE` and the
broken release gets `ROLLBACK`:

```
uv run lrg selftest --contract my-contract/contract.toml --stable my-contract/stable.jsonl --rerun my-contract/rerun.jsonl --bad my-contract/bad.jsonl
```

## The same with your data

**1. Pick inputs.** At least `min_samples` of them (100 is the smallest allowed), from the traffic you care about, with
the right answers. Keep this set fixed, and do not tune your prompt on it.

**2. Write one file per release**, one JSON object per line, UTF-8, from whatever runs your model:

```json
{"id": "q1", "input": "đơn 1001 của tôi đâu", "expected": "order_status", "output": "order_status"}
```

`id`, `input` and `output` are required strings, and `id` is unique. Both files use the same `id` and `input`.
Optional: `slices` (list of strings), `tool_calls` (list of `{"name": ..., "arguments": {...}}`), `finish_reason`
(string), `latency_ms` and `completion_tokens` (numbers), `error` (a string such as `"timeout"`, not `true`). Set `error`
when the request failed (timeout, server down) and keep `"output": ""`. A candidate row that is missing counts as an
error.

**3. Choose the family** by the shape of the output:

| `family` | Output | `primary` | `expected` |
|---|---|---|---|
| `exact` | one label or number | `match` | the value, or a list of accepted values |
| `structured` | a JSON object | `valid`, or a key of `expected` (a key holding an object is `<key>_f1`) | the object |
| `structured` with `mode = "tool_call"` | tool calls, in `tool_calls` | `call` | `{"name": ..., "arguments": {parameter: [accepted values]}}` |
| `short_text` | a few words | `f1` | the answer, or a list of answers |
| `free_text` | prose | `ok` (format rules, not quality) | optional reference text |
| `custom` | anything else | the names your function returns | whatever your function reads |

Options per family, such as number formats, date forms or banned phrases, are listed in
[`contracts/README.md`](../contracts/README.md). An unknown key is refused. A `custom` contract has
`[options] function = "my-contract/score.py:score"`: the function gets one row and returns `{metric: number from 0 to 1}`,
with the names listed in `primary`. The row is an object, not a dict: read `row.id`, `row.input`, `row.output`,
`row.expected`, `row.slices`, `row.tool_calls`. For example,
`def score(row): return {"short": float(len(row.output) < 10)}`. The file must be inside the folder you run from.

**4. Set the thresholds before you look at any result.** `margin` is the drop you refuse to accept. `ROLLBACK` happens
when a metric is clearly worse (the interval of the difference lies entirely below 0), even by less than `margin`;
`PROMOTE` needs proof that the drop is smaller than `margin`; everything between is `HOLD`. With few rows, or a
`margin` as large as your stable score, you get `HOLD`. To also limit speed and length, add this and give `latency_ms`
and `completion_tokens` in both files:

```toml
[limits]
latency_p95_ratio = 1.5
tokens_ratio = 1.5
```

**5. Run `lrg gate`**, and `lrg selftest` once with a release you broke on purpose.

## Slices

A slice is a group of rows that must not get worse while the average hides it. You tag each row yourself with the
`slices` field, a list of names; `tags()` above covers three common ones (no diacritics, long input, contains a
number). Name up to six in the contract. A slice is checked only when it has at least 30 rows. The gate takes a row's
slices from the stable file, and from the candidate file when the stable row has none.

## Drops that add up

Each release may be a little worse than the one before and still pass. To stop that, keep the result file of one
approved release, the **anchor**, and pass it as well:

```
uv run lrg gate --contract my-contract/contract.toml --stable my-contract/stable.jsonl --candidate my-contract/good.jsonl --anchor my-contract/stable.jsonl
```

The candidate is then also `HOLD` (`anchor_drop:<metric>`) when it cannot be shown to be within `margin` of the anchor.
The anchor file must hold every `id` of the candidate file. Here stable is its own anchor; in real use you keep the old
file while stable moves on, and replace it only as a written decision.

## Measured detection of the built-in contracts

Qwen3.5-0.8B on 2x Tesla T4 (Kaggle), 2026-12-25. Releases were listed before the run
([preregistration and results](adr/0007-phase8-preregistration.md), in Vietnamese). "Bad" and "harmless" say how a
release was made, not how much it really drops.

| Contract | Rows | Bad releases rolled back | Harmless releases promoted |
|---|---|---|---|
| `massive-json` | 600 | 3 of 3 | 1 of 2 (`good-q6` rolled back) |
| `massive-intent` | 600 | 2 of 3 (contradictory prompt missed) | 2 of 2 |
| `qa-short-v2` | 600 | 2 of 3 (temperature 1.5 missed) | 2 of 2 |
| `tool-call-v2` | 300 | 2 of 3 (contradictory prompt missed) | 2 of 2 |
| `summary-free-v2` | 300 | 3 of 3 | 2 of 2 |

None of the three missed releases showed a measurable drop in the contract's metric (+1.0, -0.8 and -1.0 points).
One of them is still a real miss: with temperature 1.5 the `qa-short-v2` answers contain the gold answer about 10
points less often, which `f1` on wordy answers does not show (checked after the run, not preregistered). In
`summary-free-v2`, `ok` mostly measures truncation and invented numbers, not how good a summary is. These are small
counts: they are not a detection rate.
