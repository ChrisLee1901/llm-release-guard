"""What the web page calls inside Pyodide: text in, JSON text out. No file, network or process access."""

import hashlib
import json
from dataclasses import asdict

from lrg.core.config import ConfigError, parse_contract
from lrg.core.gate import decide, find_failures
from lrg.core.io import InputError, pair, read_rows
from lrg.core.report import verdict_json, verdict_markdown

MAX_FAILURES = 20


def _file_id(text):
    """Same id as `lrg gate` gives the file."""
    return hashlib.sha256(text.replace("\r\n", "\n").encode()).hexdigest()[:12]


def _as_read(text):
    """The text as `lrg gate` gets it from the file: no byte order mark, every line ending is a newline."""
    return text.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")


def _run(contract_toml, stable, candidate, at):
    at("contract")
    contract = parse_contract(_as_read(contract_toml))
    if contract.family == "custom":
        raise ConfigError('family = "custom" chỉ chạy qua CLI, không chạy trong trình duyệt')
    at("stable")
    old = read_rows(_as_read(stable))
    at("candidate")
    new = read_rows(_as_read(candidate))
    at(None)
    pairs = pair(old, new)
    verdict = decide(contract, pairs, stable_id=_file_id(stable), candidate_id=_file_id(candidate))
    failures = find_failures(contract, pairs, len(pairs))
    return {
        "ok": True,
        "verdict": json.loads(verdict_json(verdict)),
        "contract": {k: getattr(contract, k) for k in ("margin", "alpha", "min_samples", "primary")},
        "failures": [asdict(f) for f in failures[:MAX_FAILURES]],
        "failures_total": len(failures),
        "markdown": {lang: verdict_markdown(verdict, failures, lang) for lang in ("vi", "en")},
    }


def run(contract_toml: str, stable: str, candidate: str) -> str:
    """{ok: true, verdict, contract, failures, failures_total, markdown} or {ok: false, error, where, line}.

    where = the input that was being read: "contract", "stable", "candidate", or null for the two files together.
    """
    where = None

    def at(name):
        nonlocal where
        where = name

    try:
        result = _run(contract_toml, stable, candidate, at)
    except ValueError as e:  # InputError and ConfigError are ValueErrors
        result = {"ok": False, "error": str(e), "where": where, "line": e.line if isinstance(e, InputError) else None}
    except Exception as e:  # e.g. RecursionError; never a verdict
        result = {"ok": False, "error": f"lỗi không lường trước: {e!r}", "where": where, "line": None}
    # ASCII only, so a lone surrogate in model output cannot break the trip to JavaScript
    return json.dumps(result)
