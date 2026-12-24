"""The `lrg` command. Subcommands arrive with the phases that need them.

Exit codes of `gate`: 0 PROMOTE, 1 ROLLBACK, 2 HOLD or PAUSE, 3 bad input. A crash must never look like a
decision, so every failure ends in 3.
"""

import argparse
import hashlib
import io
import sys
from importlib.metadata import version
from pathlib import Path

from lrg.core.config import load_contract, load_release
from lrg.core.gate import decide, find_failures
from lrg.core.io import InputError, pair, read_rows
from lrg.core.report import MAX_FAILURES, printable, verdict_json, verdict_markdown
from lrg.run.runner import load_split, run_split
from lrg.run.server import llama_server

EXIT = {"PROMOTE": 0, "ROLLBACK": 1, "HOLD": 2, "PAUSE": 2}
BAD_INPUT = 3


class Parser(argparse.ArgumentParser):
    def error(self, message):  # argparse exits 2, which would read as HOLD
        self.print_usage(sys.stderr)
        self.exit(BAD_INPUT, f"{self.prog}: {message}\n")


def _load(load, path):
    """Name the file in the message; OSError already does."""
    try:
        return load(path)
    except ValueError as e:
        raise InputError(f"{path}: {e}") from e


def _rows(path):
    return _load(lambda p: read_rows(p.read_text(encoding="utf-8-sig")), path)


def _file_id(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:12]


def _decide(contract, stable, path, anchor=None):
    candidate = _rows(path)
    pairs = pair(stable[1], candidate)
    verdict = decide(
        contract,
        pairs,
        stable_id=_file_id(stable[0]),
        candidate_id=_file_id(path),
        anchor=None if anchor is None else pair(_rows(anchor), candidate),
    )
    return verdict, pairs


def _gate(args):
    contract = _load(load_contract, args.contract)
    verdict, pairs = _decide(contract, (args.stable, _rows(args.stable)), args.candidate, args.anchor)
    report = verdict_markdown(verdict, find_failures(contract, pairs, MAX_FAILURES), "vi")
    if args.json:
        args.json.write_text(verdict_json(verdict) + "\n", encoding="utf-8")
    print(report, end="")
    return EXIT[verdict.decision]


def _selftest(args):
    contract = _load(load_contract, args.contract)
    stable = (args.stable, _rows(args.stable))
    failed = 0
    for flag, path, want in (("--rerun", args.rerun, "PROMOTE"), ("--bad", args.bad, "ROLLBACK")):
        verdict, _ = _decide(contract, stable, path)
        if verdict.decision != want:
            failed = 1
            reasons = printable(", ".join(verdict.reasons))
            print(f"selftest hỏng: {flag} cần {want}, ra {verdict.decision} ({reasons})")
    if not failed:
        print("selftest qua: chạy lại cho PROMOTE, bản lỗi cho ROLLBACK")
    return failed


def _run(args):
    release = _load(load_release, args.release)
    items = load_split(args.split)
    with llama_server(release, args.port) as url:
        summary = run_split(release, items, url, args.out)
    print(f"{summary.release_id}: {summary.total} câu, gọi {summary.called}, lỗi {summary.errors}")
    return 0


def _parser():
    parser = Parser(prog="lrg", description="Release gate for LLM changes.")
    parser.add_argument("--version", action="version", version=version("llm-release-guard"))
    commands = parser.add_subparsers(required=True, metavar="command")
    command = commands.add_parser("run", help="call the model of a release", description="call the model of a release")
    command.set_defaults(run=_run)
    command.add_argument("--release", type=Path, required=True)
    command.add_argument("--split", required=True, help="a file in data/splits, without .jsonl")
    command.add_argument("--out", type=Path, required=True, help="JSONL; an unfinished file is continued")
    command.add_argument("--port", type=int, default=8081)
    for name, run, flags, summary in (
        ("gate", _gate, ("contract", "stable", "candidate"), "compare two result files"),
        ("selftest", _selftest, ("contract", "stable", "rerun", "bad"), "check a contract tells good from bad"),
    ):
        command = commands.add_parser(name, help=summary, description=summary)
        command.set_defaults(run=run)
        for flag in flags:
            command.add_argument(f"--{flag}", type=Path, required=True)
        if name == "gate":
            command.add_argument("--anchor", type=Path, help="results of the original release")
            command.add_argument("--json", type=Path, help="write the verdict to this file")
    return parser


def main(argv: list[str] | None = None) -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):
        # a Windows console defaults to cp1252, and model output may hold lone surrogates
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        args = _parser().parse_args(argv)
        code = args.run(args)
    except (ValueError, OSError) as e:  # ConfigError and InputError are ValueErrors
        print(f"lrg: {printable(str(e))}", file=sys.stderr)
        code = BAD_INPUT
    except Exception as e:  # anything else would exit 1, which reads as ROLLBACK
        print(f"lrg: lỗi không lường trước: {e!r}", file=sys.stderr)
        code = BAD_INPUT
    sys.exit(code)
