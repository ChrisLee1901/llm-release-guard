# Contracts

A contract says what "not worse" means for one kind of output. Thresholds were fixed before the first model run: see
[`docs/adr/0003-contracts.md`](../docs/adr/0003-contracts.md). They are not changed after seeing results.

| Contract | Family | Data | Rows | Main metrics | `margin` |
|---|---|---|---|---|---|
| `massive-json` | `structured` | `offline` | 600 | `intent`, `slots_f1` | 0.05 |
| `massive-intent` | `exact` | `offline` | 600 | `match` | 0.05 |
| `qa-short` | `short_text` | `xquad` | 100 | `f1` | 0.10 |
| `summary-free` | `free_text` | `wikilingua` | 100 | `ok` | 0.10 |
| `tool-call` | `structured` (`mode = "tool_call"`) | `bfcl` | 100 | `call` | 0.10 |
| `ci-massive` | `structured` | `smoke` | 100 | `intent` | 0.10 |
| `qa-short-v2` | `short_text` | `xquad600` | 600 | `f1` | 0.05 |
| `summary-free-v2` | `free_text` | `wikilingua300` | 300 | `ok` | 0.08 |
| `tool-call-v2` | `structured` (`mode = "tool_call"`) | `bfcl300` | 300 | `call` | 0.08 |

The `-v2` contracts have more rows, other questions and a narrower margin; their thresholds and releases were fixed before
the run in [`docs/adr/0007-phase8-preregistration.md`](../docs/adr/0007-phase8-preregistration.md). The first versions stay
as they are, because the published results were made with them. `tool-call-v2` adds questions that offer several tools or
need several calls.

- **The contracts with 100 rows only catch large drops**, about 15 points and more. How large depends on how many rows
  change their result. In a simulation (one metric, 4,000 runs) a 10-point drop is caught 90% of the time when 12% of the
  rows change, 65% at 20% and 46% at 30%; a 15-point drop 96% at 20%, 89% at 25% and 81% at 30%. A drop that is not
  caught usually ends in `HOLD`. That is why each has one main metric and a wide margin.
- **`slots_f1` is the mean over rows.** A row that has no slots, answered without slots, scores 1. In `smoke`, 30 of 100
  rows have no slots, so this number is higher than the micro F1 (57% against 50% for the Phase 0 release). The two must
  not be mixed or compared.
- **`ok` in `summary-free` is a set of rules**, not a quality score: not empty, not cut off, no phrase repeated five times,
  written in Vietnamese, no number that is missing from the source text. A fluent but wrong summary passes.
- `call` needs the right function name and every argument to match. `tool-call` is in English.
- **`ci-massive` is for pull requests only.** It compares `releases/ci/stable.toml` on the base branch and on the PR, on
  the CPU of a GitHub runner. `HOLD` passes there with a warning, so a drop under about 15 points can get through.
- **Do not edit `data/splits/smoke.jsonl`.** The gate compares the same rows on both branches, so a PR that changes an
  `input` or `expected` ends in exit code 3 and stays red. To use other rows, write an ADR, then open two PRs: the first
  adds a new file such as `data/splits/smoke2.jsonl`, the second changes `--split smoke` to `--split smoke2` in both runs
  of `model-gate.yml`. No check has to be switched off.
- `[limits]` compares p95 latency and mean tokens. Both releases must run on the same kind of GPU.

## Options

Every option is off unless a contract sets it. An unknown key is refused.

| Family | Option | What it does |
|---|---|---|
| `exact` | `number_format` | `"vi"` (`1.234,5`) or `"en"` (`1,234.5`) |
| | `tolerance` | accepted absolute difference between two numbers |
| | `pattern` | regular expression that takes the answer out of the output (the last match) |
| | `unit` | `"percent"` (`5%`, `5 phần trăm`) or `"vnd"` (`1,5 triệu đồng`, `200k`, `2 tỷ`); numbers are read as `"vi"` unless `number_format` says otherwise |
| `structured` | `required` | keys the object must have |
| | `mode = "tool_call"` | score tool calls instead of the text |
| | `fields` | dotted paths such as `["address.city"]`, each scored as a metric of that name; every row's `expected` must have them |
| | `unordered` | `true`: the order of lists does not count |
| | `normalize` | `["date", "time"]`: `5/1/2026`, `ngày 5 tháng 1 năm 2026` and `2026-01-05` are equal (day first), as are `9h`, `9 giờ`, `09:00` |
| `free_text` | `language`, `check_numbers` | rules on the language and on numbers missing from the input |
| | `required_terms` | every one must appear, as whole words |
| | `banned_phrases` | none may appear, as whole words |
| `custom` | `function` | `"file.py:name"`, CLI only |

Some cases need no option, only a shape of `expected`:

- `exact`: a list means any of these labels is right.
- `short_text`: `[]` means there is no answer, and the output must say so (`không có`, `không có thông tin`,
  `không có đáp án`, `no answer`).
- `tool_call`: a list of calls means parallel calls, in any order; `[]` means the model must answer without calling a tool.

Length against the old release is `[limits] tokens_ratio` (mean tokens, upper bound only), not an option.

`schemas/` holds the JSON schemas that releases send to llama-server. `[selftest] known_bad` names the release that
`lrg selftest` must reject.
