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

- **The three contracts with 100 rows only catch large drops**, about 10 points and more. A smaller drop usually ends in
  `HOLD` or `PROMOTE`. That is why each has one main metric and a wide margin.
- **`slots_f1` is the mean over rows.** A row that has no slots, answered without slots, scores 1. In `smoke`, 30 of 100
  rows have no slots, so this number is higher than the micro F1 (57% against 50% for the Phase 0 release). The two must
  not be mixed or compared.
- **`ok` in `summary-free` is a set of rules**, not a quality score: not empty, not cut off, no phrase repeated five times,
  written in Vietnamese, no number that is missing from the source text. A fluent but wrong summary passes.
- `call` needs the right function name and every argument to match. `tool-call` is in English.
- **`ci-massive` is for pull requests only.** It compares `releases/ci/stable.toml` on the base branch and on the PR, on
  the CPU of a GitHub runner, and like the others with 100 rows it only catches large drops.
- `[limits]` compares p95 latency and mean tokens. Both releases must run on the same kind of GPU.

`schemas/` holds the JSON schemas that releases send to llama-server. `[selftest] known_bad` names the release that
`lrg selftest` must reject.
