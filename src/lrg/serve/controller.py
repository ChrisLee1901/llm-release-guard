"""Drives one canary: weights 10, 50, 100, probe questions to both releases, a decision at each look.

Everything needed to continue after a restart is in the Store, which the gateway writes to as well.
"""

import hashlib
import http.client
import json
import time
import urllib.request
from collections.abc import Callable, Sequence
from contextlib import suppress
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from lrg.core.canary import decide_look, unpaired_worse
from lrg.core.config import release_id
from lrg.core.gate import score_pairs
from lrg.core.io import InputError, pair, read_rows
from lrg.core.types import Contract, Decision, Release, Row, Verdict
from lrg.run.client import TIMEOUT, chat
from lrg.run.prompt import Examples, build_request
from lrg.run.runner import load_split, result_row
from lrg.run.server import warm_up
from lrg.serve.store import Side, Store

WEIGHTS = {1: 10, 2: 50, 3: 100}
SIDES: tuple[Side, Side] = ("stable", "canary")
BREAKER = 5  # failures in a row
MIN_LIVE = 50  # live requests per side before they are compared
LIVE_ALPHA = 0.01 / 3
PAUSE_S = 60
MAX_PAUSES = 5
CHECKS = 5
QUESTION = "đặt báo thức lúc bảy giờ sáng"


def confirm_rollback(
    store: Store, rollout_id: int, stable_id: str, gateway_url: str | None, since: float, clock=time.monotonic
) -> dict:
    """Ask the gateway who answers now, and record it with the time since the decision."""
    if gateway_url is None:
        data: dict = {"verified": False, "why": "no gateway url"}
    else:
        served: list[str | None] = []
        body = json.dumps({"messages": [{"role": "user", "content": QUESTION}]}).encode()
        for _ in range(CHECKS):
            try:
                request = urllib.request.Request(
                    gateway_url + "/v1/chat/completions", body, {"Content-Type": "application/json"}
                )
                with urllib.request.urlopen(request, timeout=TIMEOUT) as reply:
                    served.append(reply.headers.get("X-LRG-Release"))
            except (OSError, ValueError, http.client.HTTPException):
                served.append(None)
        data = {"verified": served == [stable_id] * CHECKS, "releases": served, "seconds": round(clock() - since, 3)}
    store.append_event("rollback_check", data, rollout_id)
    return data


def abort(store: Store, *, gateway_url: str | None = None, clock=time.monotonic) -> dict:
    """End the active rollout by hand; a running controller sees it before its next call."""
    rollout = store.active()
    if rollout is None:
        raise ValueError("no rollout is active")
    since = clock()
    store.finish(rollout["id"], "ROLLBACK", ["manual_abort"])
    return confirm_rollback(store, rollout["id"], rollout["stable_id"], gateway_url, since, clock)


class Controller:
    def __init__(
        self,
        store: Store,
        contract: Contract,
        stable: tuple[Release, str],
        canary: tuple[Release, str],
        probes: Sequence[Sequence[dict]],
        *,
        root: Path = Path(),
        gateway_url: str | None = None,
        timeout: float = TIMEOUT,
        sleep: Callable[[float], object] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ):
        """stable, canary: (release, llama-server base URL). probes: the rows of looks 1, 2 and 3."""
        self.store, self.contract, self.probes, self.root = store, contract, probes, root
        self.releases: dict[Side, Release] = {"stable": stable[0], "canary": canary[0]}
        self.urls: dict[Side, str] = {"stable": stable[1], "canary": canary[1]}
        self.ids: dict[Side, str] = {side: release_id(r, root) for side, r in self.releases.items()}
        if self.ids["stable"] == self.ids["canary"]:
            raise ValueError("stable and canary are the same release")
        self.gateway_url, self.timeout, self.sleep, self.clock = gateway_url, timeout, sleep, clock
        one_url = self.urls["stable"].rstrip("/") == self.urls["canary"].rstrip("/")
        if one_url and (stable[0].model, stable[0].server) != (canary[0].model, canary[0].server):
            raise ValueError("both releases have the same URL, but one llama-server cannot serve two models")
        needs = any(r.prompt.get("examples") for r in self.releases.values())
        self.examples = Examples(load_split("examples", root)) if needs else None
        for release in self.releases.values():  # one that cannot be prompted must fail before any traffic moves
            build_request(release, probes[0][0], self.examples, root)
        judged_with = json.dumps([asdict(contract), list(map(list, probes))], sort_keys=True, ensure_ascii=False)
        self.inputs = hashlib.sha256(judged_with.encode()).hexdigest()
        self.rollout_id: int | None = None
        self.reused = False  # run() only reported a rollout that had already finished

    def run(self, *, new: bool = False) -> Decision:
        """Start the rollout, or continue the active one. PAUSE leaves it active, with no canary traffic.

        A finished rollout of the same two releases is only reported, unless `new` asks for another one.
        """
        with self.store.controller_lock():
            self.rollout_id, outcome = self._open(new)
            self.reused = outcome is not None
            if outcome is not None:
                return outcome
            try:
                return self._looks(self.rollout_id)
            except Exception as e:
                ended = self.store.rollout(self.rollout_id)
                if isinstance(e, RuntimeError) and ended and ended["status"] != "active":
                    return ended["status"]  # finished from another process
                with suppress(Exception):  # the first error is the one to report
                    self.store.advance(self.rollout_id, 0)
                    self.store.append_event("error", {"error": repr(e)}, self.rollout_id)
                raise

    def _open(self, new: bool = False) -> tuple[int, Decision | None]:
        """(rollout id, None) to work on it, or (id, outcome) of one that is over."""
        stable, canary = self.ids["stable"], self.ids["canary"]
        running = self.store.active()
        if running and (running["stable_id"], running["canary_id"]) == (stable, canary):
            if self._events(running["id"], "start")[0].get("inputs") != self.inputs:
                raise ValueError("the contract or the probe rows changed since this rollout started; abort it first")
            resumed = self._events(running["id"], "resume")
            self._reset_live(resumed[-1]["after"] if resumed else 0)
            return running["id"], None
        past = self.store.latest(stable, canary)
        if past and past["status"] != "active" and not new:
            serving = self.store.pointer()
            if past["status"] == "PROMOTE" and serving and serving[0] != canary:
                raise ValueError(f"rollout {past['id']} promoted {canary}, but stable is now {serving[0]}; pass --new")
            self._check_missed(past)
            return past["id"], past["status"]
        if running:
            raise ValueError(f"rollout {running['id']} of {running['canary_id']} is still active")
        self.store.set_stable(stable)
        self._reset_live(0)
        return self.store.start(stable, canary, self.inputs), None

    def _events(self, rollout_id: int, *kinds: str) -> list[dict]:
        events = self.store.events()
        return [
            {"kind": e["kind"], "at": e["at"], **e["data"]}
            for e in events
            if e["rollout_id"] == rollout_id and e["kind"] in kinds
        ]

    def _check_missed(self, past: dict) -> None:
        """A rollback whose confirmation never got recorded is confirmed now."""
        if past["status"] != "ROLLBACK" or self._events(past["id"], "rollback_check"):
            return
        decided = datetime.fromisoformat(self._events(past["id"], "finish")[-1]["at"])
        since = self.clock() - (datetime.now(UTC) - decided).total_seconds()
        confirm_rollback(self.store, past["id"], past["stable_id"], self.gateway_url, since, self.clock)

    def _reset_live(self, cursor: int) -> None:
        self.cursor, self.live_failures, self.live_since, self.live_down = cursor, 0, 0, False

    def _paused(self, rollout_id: int) -> list[dict]:
        """The pauses that have not been followed by a resume, oldest first."""
        waiting: list[dict] = []
        for event in self._events(rollout_id, "pause", "resume"):
            waiting = [] if event["kind"] == "resume" else [*waiting, event]
        return waiting

    def _looks(self, rollout_id: int) -> Decision:
        if self.store.require_active(rollout_id)["weight"]:  # a restart: the servers may be new and cold
            self.store.advance(rollout_id, 0)
        for url in self.urls.values():
            warm_up(url)
        if waiting := self._paused(rollout_id):  # a restart must not cut the pause short
            left = PAUSE_S - (datetime.now(UTC) - datetime.fromisoformat(waiting[-1]["at"])).total_seconds()
            if left > 0:
                self.sleep(min(left, PAUSE_S))
        while True:
            rollout = self.store.require_active(rollout_id)
            look = rollout["look"]
            paused = self._paused(rollout_id)
            trip = self._servers() if paused else None
            mark = None
            if trip is None:
                if paused:  # recorded before the weight goes up: what was logged until here was the outage
                    self._reset_live(self.store.last_request())
                    dropped = sorted({i for pause in paused for i in pause["dropped"]})
                    data = {"from": paused[0]["from"], "after": self.cursor, "dropped": dropped}
                    self.store.append_event("resume", data, rollout_id)
                if rollout["weight"] != WEIGHTS[look]:
                    self.store.advance(rollout_id, WEIGHTS[look], expect=look)
                trip, mark = self._probe(rollout_id, look)
            if trip == "canary_down":
                return self._finish(rollout_id, "ROLLBACK", [trip])
            if trip is None:
                try:
                    verdict = self._decide(rollout_id, look)
                    decision = None if verdict is None else verdict.decision
                    # nothing is concluded from the live traffic of an outage
                    worse_live = decision != "PAUSE" and self._live(rollout_id, look)
                except Exception as e:  # no evidence is never a pass
                    self.store.append_event("error", {"look": look, "error": repr(e)}, rollout_id)
                    return self._finish(rollout_id, "HOLD", ["evaluator_error"])
                if decision != "PAUSE":
                    if verdict is not None and decision == "ROLLBACK":
                        return self._finish(rollout_id, "ROLLBACK", verdict.reasons)
                    if worse_live:
                        return self._finish(rollout_id, "ROLLBACK", ["errors_up"])
                    if look < 3:
                        self.store.advance(rollout_id, WEIGHTS[look + 1], look=look + 1, expect=look)
                        continue
                    if verdict is not None and decision == "PROMOTE":
                        return self._finish(rollout_id, "PROMOTE", verdict.reasons)
                    return self._finish(rollout_id, "HOLD", ["evaluator_error"] if verdict is None else verdict.reasons)

            # PAUSE: the stable release is failing too
            if self._pause(rollout_id, look, mark) > MAX_PAUSES:
                return "PAUSE"
            self.sleep(PAUSE_S)

    def _servers(self) -> str | None:
        """Before weight comes back after a pause: what still keeps the canary off."""
        item = self.probes[0][0]
        if self._ask("stable", item).error:
            return "infra_unhealthy"
        if all(self._ask("canary", item).error for _ in range(BREAKER)):
            return "canary_down"
        return None

    def _pause(self, rollout_id: int, look: int, mark: int | None) -> int:
        """Returns how many pauses this rollout has had, this one included."""
        count = len(self._events(rollout_id, "pause")) + 1
        # only the rows stable failed are asked again: what the canary alone got wrong stays on its record
        failed = sorted(i for i, row in self.store.probes(rollout_id, "stable").items() if row.error)
        # the outage began where the failure run did
        starts = [self.store.last_request(), mark, self.live_since if self.live_down else None]
        since = min(s for s in starts if s is not None)
        self.store.pause(rollout_id, failed, {"look": look, "count": count, "from": since, "dropped": failed})
        return count

    def _ask(self, side: Side, item: dict) -> Row:
        release = self.releases[side]
        reply = chat(self.urls[side], build_request(release, item, self.examples, self.root), self.timeout)
        row = result_row(release, self.ids[side], item, reply)
        try:
            return read_rows(json.dumps(row))[0]
        except InputError as e:
            return Row(item["id"], item["input"], "", row["expected"], error=f"bad reply: {e}")

    def _probe(self, rollout_id: int, look: int) -> tuple[str | None, int | None]:
        """Ask what is still missing from looks 1..look. Returns (breaker, where its failure run began in the
        live requests)."""
        items = [item for rows in self.probes[:look] for item in rows]
        answered = {side: self.store.probes(rollout_id, side) for side in SIDES}
        streaks: dict[Side, int] = {"stable": 0, "canary": 0}
        began: dict[Side, int] = {}

        def mark() -> int | None:
            return min((began[side] for side in SIDES if streaks[side]), default=None)

        if trip := self._breaker(rollout_id, streaks):
            return trip, mark()
        for item in items:
            for side in SIDES:
                if item["id"] in answered[side]:
                    continue
                self.store.require_active(rollout_id)
                row = self._ask(side, item)
                self.store.save_probe(rollout_id, side, row)
                if row.error and not streaks[side]:
                    began[side] = self.store.last_request()
                streaks[side] = streaks[side] + 1 if row.error else 0
                if trip := self._breaker(rollout_id, streaks):
                    return trip, mark()
        self.store.require_active(rollout_id)
        return None, None

    def _breaker(self, rollout_id: int, streaks: dict[Side, int]) -> str | None:
        for seq, failed in self.store.live(rollout_id, self.ids["canary"], self.cursor):
            self.cursor = seq
            if failed and not self.live_failures:
                self.live_since = seq - 1
            self.live_failures = self.live_failures + 1 if failed else 0
            if self.live_failures >= BREAKER:
                self.live_down = True
                break
        if streaks["stable"] >= BREAKER:
            return "infra_unhealthy"
        if streaks["canary"] >= BREAKER or self.live_down:
            return "infra_unhealthy" if self._ask("stable", self.probes[0][0]).error else "canary_down"
        return None

    def _decide(self, rollout_id: int, look: int) -> Verdict | None:
        items = [item for rows in self.probes[:look] for item in rows]
        stable, canary = (self.store.probes(rollout_id, side) for side in SIDES)
        pairs = pair([stable[i["id"]] for i in items], [canary[i["id"]] for i in items])
        verdict = decide_look(
            self.contract,
            score_pairs(self.contract, pairs),
            look,  # type: ignore[arg-type]
            stable_id=self.ids["stable"],
            candidate_id=self.ids["canary"],
        )
        seen = {"decision": None, "reasons": [], "metrics": []}
        if verdict is not None:
            seen = {
                "decision": verdict.decision,
                "reasons": list(verdict.reasons),
                "metrics": [asdict(m) for m in verdict.metrics],
            }
        self.store.append_event("look", {"look": look, "n": len(pairs), **seen}, rollout_id)
        return verdict

    def _live(self, rollout_id: int, look: int) -> bool:
        """Do live requests show more trouble on the canary? Counts run from the start of the rollout."""
        # Requests from the start of a failure run to the resume are left out on both sides, but only if stable
        # really failed then (a probe or a live request). Otherwise the failures were the canary's own.
        stable_failed = [seq for seq, failed in self.store.live(rollout_id, self.ids["stable"]) if failed]
        outages = [
            (e["from"], e["after"])
            for e in self._events(rollout_id, "resume")
            if e["dropped"] or any(e["from"] < seq <= e["after"] for seq in stable_failed)
        ]
        upto = self.store.last_request()

        def counts(side: Side, end: int) -> tuple[int, int]:
            return self.store.request_counts(rollout_id, skip=outages, upto=end).get(self.ids[side], (0, 0))

        stable_upto = upto
        if look == 3:  # at 100% stable only gets the canary's failures, so it stops where the earlier looks did
            earlier = [e["upto"] for e in self._events(rollout_id, "live_check") if e["look"] < 3]
            stable_upto = earlier[-1] if earlier else 0
        stable, canary = counts("stable", stable_upto), counts("canary", upto)
        skipped = min(stable[0], canary[0]) < MIN_LIVE
        data = {"look": look, "stable": stable, "canary": canary, "skipped": skipped, "upto": upto}
        self.store.append_event("live_check", data, rollout_id)
        return not skipped and unpaired_worse(canary[1], canary[0], stable[1], stable[0], LIVE_ALPHA)

    def _finish(self, rollout_id: int, outcome, reasons: Sequence[str]) -> Decision:
        since = self.clock()
        self.store.finish(rollout_id, outcome, reasons)
        if outcome == "ROLLBACK":
            confirm_rollback(self.store, rollout_id, self.ids["stable"], self.gateway_url, since, self.clock)
        return outcome
