# Data attribution

The MIT licence of this repository covers the code. Each data file in `data/splits/` (and
`kaggle/data/`) stays under the licence of its source, listed here.

The replay records of the web demo (`web/public/data/`) quote rows of MASSIVE (`massive-*`, CC BY 4.0), XQuAD (`qa-short-*`: questions, answers
and model outputs derived from the passages, CC BY-SA 4.0, shared under the same licence) and BFCL
(`tool-call-*`, Apache 2.0), with the sources and changes listed below, next to the outputs of Qwen models.
`summary-free-*` holds numbers only: no WikiLingua text.

The sample files of the web demo (`web/public/samples/*.jsonl`) are rows of MASSIVE (`offline` and `smoke` below,
CC BY 4.0) with the recorded output of a Qwen model added to each row.

The Docker image built from `Dockerfile` carries `examples`, `smoke`, `offline` and `probe1`-`3` (MASSIVE, CC BY 4.0,
below) together with this file.

## MASSIVE 1.1 (vi-VN)

- Files: `examples`, `smoke`, `offline`, `probe1`-`3`, `truth`, `kaggle/data/*.jsonl`; the same rows packed inside
  `kaggle/phase0.ipynb`; `kaggle/phase0_smoke.json` (model outputs that quote them)
- Source: <https://github.com/alexa/massive>, Copyright Amazon.com Inc. or its affiliates; translated
  and localised from SLURP (<https://github.com/pswietojanski/slurp>, CC BY 4.0).
- Licence: CC BY 4.0, <https://creativecommons.org/licenses/by/4.0/>
- Changes: deduplicated (NFC + lowercase), split with seed 20261225, `annot_utt` converted to
  `{"intent", "slots"}`, other fields dropped. `experiments/gate/examples/*.jsonl` hold the inputs of `examples` with
  labels changed on purpose (30% wrong intents; old coarse labels), for the experiment in `experiments/gate/protocol.md`.

## XQuAD (Vietnamese)

- Files: `xquad.jsonl`, `xquad600.jsonl`, `xquad_truth.jsonl`
- Source: <https://github.com/google-deepmind/xquad>, `xquad.vi.json` at commit `7d30520c7175`, by
  Google DeepMind (Artetxe, Ruder and Yogatama, 2020); passages and questions derived from SQuAD 1.1.
- Licence: CC BY-SA 4.0, <https://creativecommons.org/licenses/by-sa/4.0/>. All files are
  shared under the same licence.
- Changes: 100 questions, then 600 of the remaining ones, sampled with seed 20261225 from those whose question and
  passage fit 4,000 characters; duplicate answer strings removed; reshaped to one JSON line per question;
  `xquad_truth.jsonl` is every question left.

## BFCL v3

- Files: `bfcl.jsonl` (category `simple`), `bfcl300.jsonl` (`simple`, `multiple`, `parallel`, `parallel_multiple`),
  `bfcl_truth.jsonl` (the same four)
- Source: <https://huggingface.co/datasets/gorilla-llm/Berkeley-Function-Calling-Leaderboard> at
  revision `61fc0608cfd8`, by the Gorilla project (<https://github.com/ShishirPatil/gorilla>, UC Berkeley).
- Licence: Apache 2.0, <https://www.apache.org/licenses/LICENSE-2.0>, copy in [`LICENSE-APACHE-2.0`](LICENSE-APACHE-2.0)
- Changes: questions joined with `possible_answer/` by id; type `dict` renamed to `object`, `float`
  to `number`, `tuple` to `array`, `any` removed; dots in function names replaced by `_` in the
  question, the function definition and the answer; rows with nested-object answers or a mismatched
  answer name dropped; 100 sampled with seed 20261225 for `bfcl.jsonl`, then 75 others of each category for
  `bfcl300.jsonl` and 71 more for `bfcl_truth.jsonl`; the category is kept in `slices`.

## WikiLingua (Vietnamese), not distributed here

- Files: `wikilingua.jsonl`, `wikilingua300.jsonl`, `wikilingua_truth.jsonl`, built on your machine by `scripts/build_data.py`, gitignored
- Source: <https://github.com/esdurmus/Wikilingua> (Ladhak et al., 2020), read through
  <https://huggingface.co/datasets/esdurmus/wiki_lingua> at revision `ea3db3510cbd`; articles by wikiHow (<https://www.wikihow.com>).
- Licence: CC BY-NC-SA 3.0, <https://creativecommons.org/licenses/by-nc-sa/3.0/>, as stated by the
  original repository. The Hugging Face card is tagged CC BY 3.0; we follow the original, so no
  extracted text is committed.
- Changes: one section per article that fits 4,000 characters, 100 sampled with seed 20261225 from the first 200
  articles, then 300 and 1,000 from the others; section text becomes `input`, its one-line summary `expected`.
