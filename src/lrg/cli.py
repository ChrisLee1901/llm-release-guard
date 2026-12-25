"""The `lrg` command. Subcommands arrive with the phases that need them.

Exit codes of `gate`: 0 PROMOTE, 1 ROLLBACK, 2 HOLD or PAUSE, 3 bad input. A crash must never look like a
decision, so every failure ends in 3.
"""

import argparse
import hashlib
import io
import json
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from lrg.core.config import load_contract, load_release, release_id
from lrg.core.gate import decide, find_failures
from lrg.core.io import InputError, pair, read_rows
from lrg.core.report import MAX_FAILURES, printable, verdict_json, verdict_markdown
from lrg.run.runner import load_split, run_split
from lrg.run.server import llama_server
from lrg.serve.controller import Controller, abort
from lrg.serve.store import Store

PROBE_ROWS = 300  # per look, as data/splits/README.md says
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


def _canary_start(args):
    stable, canary = (_load(load_release, p) for p in (args.stable, args.canary))
    if stable.contract != canary.contract:
        raise InputError(f"hai release khác contract: {stable.contract}, {canary.contract}")
    contract = _load(load_contract, Path("contracts") / f"{stable.contract}.toml")
    probes = [load_split(f"probe{look}") for look in (1, 2, 3)]
    ids = {row["id"] for rows in probes for row in rows}
    if any(len(rows) != PROBE_ROWS for rows in probes) or len(ids) != 3 * PROBE_ROWS:
        raise InputError(f"cần 3 phần probe, mỗi phần {PROBE_ROWS} câu, id không trùng nhau")
    store = Store(args.db)
    try:
        controller = Controller(
            store,
            contract,
            (stable, args.stable_url),
            (canary, args.canary_url),
            probes,
            gateway_url=args.gateway_url,
        )
        decision = controller.run(new=args.new)
        check = [
            e for e in store.events() if e["kind"] == "rollback_check" and e["rollout_id"] == controller.rollout_id
        ]
    finally:
        store.close()
    if controller.reused:
        print(f"lượt {controller.rollout_id} đã kết thúc từ trước; thêm --new để phát hành lại")
    print(f"canary: {decision}")
    if check:
        print(f"kiểm tra qua gateway: {json.dumps(check[-1]['data'])}")
    return EXIT[decision]


def _existing_store(path):
    if not path.is_file():
        raise InputError(f"không có {path}")
    return Store(path)


def _canary_status(args):
    store = _existing_store(args.db)
    rollout, pointer = store.rollout(), store.pointer()
    status: dict = {"rollout": rollout, "stable_id": pointer and pointer[0], "weight": pointer[2] if pointer else 0}
    if rollout:
        status["requests"] = store.request_counts(rollout["id"])
        status["probes"] = {side: len(store.probes(rollout["id"], side)) for side in ("stable", "canary")}
        status["last_event"] = [e for e in store.events() if e["rollout_id"] == rollout["id"]][-1]
    store.close()
    print(json.dumps(status, ensure_ascii=False, indent=2))
    return 0


def _canary_abort(args):
    store = _existing_store(args.db)
    try:
        check = abort(store, gateway_url=args.gateway_url)
    finally:
        store.close()
    print(f"đã huỷ canary; kiểm tra qua gateway: {json.dumps(check)}")
    return 0 if check["verified"] else BAD_INPUT  # the rollout is over, but nobody saw stable answer


def _gateway(args):
    import uvicorn  # the serve extra; the other commands work without it

    from lrg.serve.gateway import create_app

    backends = {}
    for path, url in ((args.stable, args.stable_url), (args.canary, args.canary_url)):
        release = _load(load_release, path)
        backends[release_id(release, Path())] = release, url
    stable = next(iter(backends))
    store = Store(args.db)  # used by the event loop, which uvicorn runs on this thread
    try:
        pointer = store.pointer()
        if pointer is None:
            store.set_stable(stable)
        elif pointer[0] not in backends:
            raise InputError(f"{args.db} đang phục vụ {pointer[0]}, không phải release nào đã cho")
        uvicorn.run(create_app(store, backends), host=args.host, port=args.port, access_log=False)
    finally:
        store.close()
    return 0


def _gateway_parser(commands):
    summary = "serve an OpenAI-compatible endpoint that follows the rollout"
    command = commands.add_parser("gateway", help=summary, description=summary)
    command.set_defaults(run=_gateway)
    command.add_argument("--db", type=Path, required=True, help="SQLite file shared with the controller")
    for flag in ("stable", "canary"):
        command.add_argument(f"--{flag}", type=Path, required=True, help="release TOML")
        command.add_argument(f"--{flag}-url", required=True, help="its llama-server")
    command.add_argument("--host", default="127.0.0.1")
    command.add_argument("--port", type=int, default=8080)


def _canary_parser(commands):
    summary = "run, watch or stop a canary rollout"
    canary = commands.add_parser("canary", help=summary, description=summary)
    actions = canary.add_subparsers(required=True, metavar="action")
    for name, run, summary in (
        ("start", _canary_start, "start a rollout, or continue the unfinished one"),
        ("status", _canary_status, "print the current or last rollout as JSON"),
        ("abort", _canary_abort, "send all traffic back to stable"),
    ):
        command = actions.add_parser(name, help=summary, description=summary)
        command.set_defaults(run=run)
        command.add_argument("--db", type=Path, required=True, help="SQLite file shared with the gateway")
        if name == "start":
            for flag in ("stable", "canary"):
                command.add_argument(f"--{flag}", type=Path, required=True, help="release TOML")
                command.add_argument(f"--{flag}-url", required=True, help="its llama-server")
        if name == "start":
            command.add_argument("--new", action="store_true", help="roll out again after a finished rollout")
        if name != "status":
            command.add_argument("--gateway-url", help="used to confirm a rollback")


def _version():
    try:
        return version("llm-release-guard")
    except PackageNotFoundError:  # run from the sources, as the Kaggle notebooks do
        return "unknown"


def _parser():
    parser = Parser(prog="lrg", description="Release gate for LLM changes.")
    parser.add_argument("--version", action="version", version=_version())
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
    _gateway_parser(commands)
    _canary_parser(commands)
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
