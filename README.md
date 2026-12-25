# llm-release-guard

A new prompt, quantization or chat template can make an LLM feature worse while every request still returns `200 OK`
and well-formed JSON. `llm-release-guard` compares the new release with the one in use on the same rows and blocks it
when it is worse, at zero cost: no paid API and no LLM judging another LLM.

**[Live demo](https://chrislee1901.github.io/llm-release-guard/)** · replay 8 recorded releases, or drop your own two
result files and run the gate in your browser. [Tiếng Việt](README.vi.md)

## Results

**On our held-out test, a simple average-score check did better than this repo's gate.** Both caught 8 of 8 harmful
releases. The simple check (roll back if a main score falls more than 5 points) blocked 0 of 6 good ones; this repo's
gate blocked 1 of 6.

| Gate (held-out releases) | Harmful caught | Good ones blocked |
|---|---|---|
| Only checks that the server answers | 0/8 | 0/6 |
| Errors, latency and token count | 4/8 | 0/6 |
| Average score drops more than 5 points | 8/8 | 0/6 |
| This repo's paired gate | 8/8 | 1/6 |

The difference is one release, so this is a count, not a statistical conclusion (95% Wilson intervals for false blocks:
0-39% and 3-56%). "Harmful" means a drop of more than 5 points on separate rows, a definition that favours the simple
check. Two more held-out releases, with drops of 3.3 and 4.4 points, are in neither count: this repo's gate blocked both
and the simple check passed both.

Setup: 16 held-out releases out of 40, all made by the author; `Qwen3.5-0.8B` (`Q8_0` baseline), llama.cpp `b13701`,
2x Tesla T4 on Kaggle, 2026-12-25 (UTC). The rules were locked in the public tag
[`protocol-v1`](experiments/gate/protocol.md) before the run. In 15 canary rollbacks without live traffic, the gateway was
confirmed back on the old release in a median of 1.06 s (max 1.13 s) after the decision.
[All numbers](docs/results.md) and [what to know before quoting them](docs/results-notes.md) (in Vietnamese).

![A recorded canary rollout with simulated traffic: the candidate gets 10%, the gate answers ROLLBACK at 2:46 and the gateway is back on the old release](docs/images/rollback.gif)

A recorded run replayed step by step (not live), simulated traffic, one case with an easy fault. It is a separate run from the
15 rollbacks above; here the confirmation took 1.74 s.

## Try it in three commands

You need [git](https://git-scm.com/) and [uv](https://docs.astral.sh/uv/). No GPU, no model download.

```bash
git clone https://github.com/ChrisLee1901/llm-release-guard
cd llm-release-guard
uv run lrg gate --contract examples/contract.toml --stable examples/stable.jsonl --candidate examples/bad.jsonl
```

It prints `ROLLBACK` with the metric that dropped (0.920 to 0.770) and the rows that broke, and exits with code 1.
Use `examples/good.jsonl` as the candidate to get `PROMOTE` and exit code 0. The example files are made up by
hand-written rules, not model output. The report printed by the CLI is in Vietnamese; the web demo is bilingual.

## What the gate decides

| Decision | When | Exit code |
|---|---|---|
| `PROMOTE` | Every main metric is shown to be within `margin` of the stable release, and nothing else is wrong | 0 |
| `ROLLBACK` | A metric or the error rate is clearly worse (paired interval entirely below 0), or p95 latency or mean tokens exceed their limit | 1 |
| `HOLD` | Not enough evidence: too few rows, a wide interval, a group of rows that dropped, missing latency or token numbers | 2 |
| `PAUSE` | 5% or more of the stable release's requests failed (`error` is set, for example a timeout), so the comparison means nothing | 2 |

Bad input or a crash exits with code 3, so a failure never looks like a decision.

![Architecture: the offline check and the canary controller share the same gate code](docs/images/architecture.svg)

The same Python code (`src/lrg/core/`, standard library only) runs in the CLI, in GitHub Actions and in the browser.

## Use your own data

The full walkthrough with a runnable example, slices and the anchor release: [`docs/contracts.md`](docs/contracts.md).

1. Run your two releases on the same inputs and write one JSON object per line:

   ```json
   {"id": "q1", "input": "Tính 52 + 97", "expected": 149, "output": "149"}
   ```

   `id`, `input` and `output` are required. `expected` is also required for `exact`, `structured` and `short_text`.
   Optional: `tool_calls`, `finish_reason`, `latency_ms`, `completion_tokens`, `error`, `slices`.
2. Pick a contract in [`contracts/`](contracts/README.md), or copy one. It names the kind of output (`exact`,
   `structured`, `short_text`, `free_text`, `custom`), the main metrics, `margin` and limits. A contract with
   `[limits]` needs `latency_ms` and `completion_tokens` in the files, otherwise the gate answers `HOLD`.
3. Run `uv run lrg gate --contract my.toml --stable old.jsonl --candidate new.jsonl`, or drop the files into the
   [web demo](https://chrislee1901.github.io/llm-release-guard/#/try), where they never leave your browser (`custom` contracts run only in the CLI).

`min_samples` must be at least 100.

## Install 1.0.0

```bash
uv tool install https://github.com/ChrisLee1901/llm-release-guard/releases/download/v1.0.0/llm_release_guard-1.0.0-py3-none-any.whl
```

`SHA256SUMS` next to the wheel on the [release page](https://github.com/ChrisLee1901/llm-release-guard/releases/tag/v1.0.0)
checks the download. The same code is also an image, with your files mounted into it:

```bash
docker run --rm -v "$PWD:/work" -w /work ghcr.io/chrislee1901/llm-release-guard:1.0.0 \
  lrg gate --contract my.toml --stable old.jsonl --candidate new.jsonl
```

## Run the whole stack with Docker Compose

Gateway, canary controller, two model servers and simulated traffic on your machine. It builds its own image from your checkout, not the published one.

You need git and Docker with Compose 2.20 or newer. The two model servers run on the CPU.

```bash
git clone https://github.com/ChrisLee1901/llm-release-guard
cd llm-release-guard
docker compose --profile real up --build
```

- **Download:** about 1.2 GB: the model (`Qwen3.5-0.8B-Q8_0.gguf`, 812 MB, checked against its SHA-256), the llama.cpp
  server image (316 MB compressed, amd64), the Python image (43 MB), the build tool image (25 MB) and a few Python
  packages.
- **RAM:** the running containers are capped at about 5.6 GiB in total (2 GiB for each model server, the rest for the
  gateway, the controller and the traffic). How much they use with real models has not been measured.
- **What happens:** the gateway answers on `http://127.0.0.1:8080/v1/chat/completions`, **simulated** traffic
  (0.1 request/s) is sent to it, and the controller moves a canary through 10%, 50% and 100%. The default canary is the
  broken release with half of the labels removed, so it is meant to end in `ROLLBACK`. Set `CANARY_RELEASE` (see
  [`.env.example`](.env.example)) to try another. A rollout asks up to 900 rows per release, which takes a long time on
  a CPU; the duration has not been measured.
- **Both model servers share one CPU**, so their latencies are noisy and a good canary can be rolled back for latency.
- **No model result in this README was measured under Docker.** CI checks this stack with stand-in model servers only. The Docker image is llama.cpp `b13681`; the measured results used
  `b13701`, which has no published server image tag.

While it runs, in a second terminal:

```bash
docker compose exec gateway lrg canary status --db /state/lrg.db
docker compose exec gateway lrg canary abort --db /state/lrg.db --gateway-url http://127.0.0.1:8080
```

Ctrl+C or a killed controller **leaves the canary weight as it was**: the next `up` first takes it back to 0 and
continues the rollout, or use `abort`. A finished rollout is not run again. To start over, or after changing a release,
run `docker compose --profile real down` and `docker volume rm llm-release-guard_state`.

**Dashboard:** put `GRAFANA_PASSWORD=...` in `.env`, add `--profile obs` to `up`, and open `http://127.0.0.1:3000`
(user `admin`). RAM of the stack in CI with stand-in model servers: 869 MiB (PR #14, 2026-12-25), not the RAM of a real
run. [Picture of the dashboard](docs/images/dashboard-fake-model.png): fake model, simulated traffic.

**With your own GPU** (not tested on a GPU machine): start two `llama-server` processes that the containers can reach,
set `STABLE_URL` and `CANARY_URL` in `.env`, and run `docker compose --profile gpu up --build`. Start each server with
the model, context size and chat template of its release.

## Contract self-test

`Qwen3.5-0.8B-Q8_0` on 2x Tesla T4 (Kaggle), llama.cpp `b13701`, run on 2026-12-24 (UTC). Thresholds, models and the
deliberately broken releases were
[written down before the run](docs/adr/0003-contracts.md) (in Vietnamese).

| Contract | Kind of output | Rows | Metric | Stable | Broken release | Decision |
|---|---|---|---|---|---|---|
| `massive-json` | JSON with intent and slots | 600 | `intent` | 0.803 | 0.150 (half of the labels removed) | `ROLLBACK` |
| `massive-intent` | one label | 600 | `match` | 0.760 | 0.167 (half of the labels removed) | `ROLLBACK` |
| `qa-short` | short answer | 100 | `f1` | 0.369 | 0.070 (passage not sent) | `ROLLBACK` |
| `summary-free` | free text | 100 | `ok` | 0.880 | 0.000 (`max_tokens = 16`) | `ROLLBACK` |
| `tool-call` | tool call | 100 | `call` | 0.820 | 0.000 (tool renamed) | `ROLLBACK` |

Rerunning each stable release gave identical outputs and `PROMOTE`. Smaller changes on `massive-json`, 600 rows:

| Candidate | `intent` | `slots_f1` | Decision |
|---|---|---|---|
| Reworded prompt | 0.795 (-0.008) | 0.619 (+0.019) | `PROMOTE` |
| Larger quantization | 0.805 (+0.002) | 0.601 (+0.001) | `PROMOTE` |
| Smaller quantization (Q2) | 0.690 (-0.113) | 0.359 (-0.242) | `ROLLBACK` |
| Calendar group missing from the schema | 0.687 (-0.117) | 0.561 (-0.039) | `ROLLBACK` |
| Wrong chat template | 0.767 (-0.037) | 0.582 (-0.019) | `ROLLBACK` |
| Wrong chat template, 100 rows only | 0.720 (-0.060) | 0.592 (+0.020) | `HOLD` |

## In CI

Every pull request that touches prompts, releases, contracts, data or the gate code runs one release,
[`releases/ci/stable.toml`](releases/ci/stable.toml), from the base branch and from the PR on the same GitHub runner CPU
(`Qwen3.5-0.8B-Q4_K_M`, 100 rows, about 6 to 10 minutes) and compares them. Changes to other releases are not run in CI.
Two closed pull requests, run on 2026-12-25 (UTC), show it working:

- [#5, reworded prompt](https://github.com/ChrisLee1901/llm-release-guard/pull/5): the model check passes.
- [#6, half of the labels removed](https://github.com/ChrisLee1901/llm-release-guard/pull/6): the unit tests stay
  green and the model check fails with `ROLLBACK`, `intent` 0.750 to 0.140.

## Limitations

- **A drop smaller than `margin` can still be blocked.** The wrong chat template lost 3.7 points (90% two-sided interval 2.0 to
  5.4) against a 5-point margin and was rolled back: the gate rolls back when the interval is entirely below 0;
  `margin` only separates `PROMOTE` from `HOLD`. In [simulation](docs/gate-power.md) (in Vietnamese), a true 2-point drop on 600 rows is rolled back 32% (one main metric)
  to 46% (two) of the time when 10% of the rows change their result, and 19% to 100% when 20% down to 2% of them do.
- **Contracts with 100 rows only catch large drops**, about 15 points or more. In CI, a `HOLD` caused only by a wide interval passes with a warning; any other `HOLD` fails.
- **`qa-short` starts from a low score** (F1 0.37). It catches a lost passage; it does not show the model answers well,
  and because the model often writes a full sentence, shorter answers alone can raise the F1.
- **`ok` for free text is a set of format rules**, not a quality score. A fluent but wrong summary passes.
- **The self-test is easy.** The broken releases are broken almost by construction, so passing shows the contracts are
  wired correctly, not that they catch small regressions.
- **The false-alarm rate is measured on few releases** (see [Results](#results)): 1 of 6 held-out good releases, none
  of them for short or free-text answers.
- One small model, one kind of hardware, mostly Vietnamese data. Numbers do not transfer to other models.
- The canary has only seen simulated traffic, never real users
  ([measured run](docs/adr/0004-canary.md), in Vietnamese).
- Six incident drills (server killed, both killed, slow canary, controller restart, two broken releases) ran once each with
  the real model and ended as expected ([results](docs/adr/0005-drills.md), [runbook](docs/runbook.md), in Vietnamese).

## Development

```bash
uv sync --all-extras
uv run ruff check . && uv run pyright && uv run pytest -q
pnpm -C web install && pnpm -C web dev
```

## Related work

Other projects on the same problem: [llm-canary](https://github.com/OshiSharma1222/llm-canary),
[spectral-canary-works](https://github.com/AlexRosen23/spectral-canary-works),
[gatedrag](https://github.com/Lakshmi-Chakradhar-Vijayarao/gatedrag-release),
[regressgate](https://github.com/tantn89/regressgate),
[prompt-regression-gate](https://github.com/mbiskho/prompt-regression-gate).

## License

Code: [MIT](LICENSE). Data keeps the license of its source: [`data/ATTRIBUTION.md`](data/ATTRIBUTION.md).
