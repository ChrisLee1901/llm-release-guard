"""Drives one canary: weights 10, 50, 100, probe questions to both releases, a decision at each look.

Everything needed to continue after a restart is in the Store, which the gateway writes to as well.
"""

import http.client
import json
import time
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import asdict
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
        needs = any(r.prompt.get("examples") for r in self.releases.values())
        self.examples = Examples(load_split("examples", root)) if needs else None
        for release in self.releases.values():  # one that cannot be prompted must fail before any traffic moves
            build_request(release, probes[0][0], self.examples, root)
        self.warm = False

    def run(self) -> Decision:
        """Start the rollout, or continue the active one. PAUSE leaves it active, with no canary traffic."""
        rollout_id = self._open()
        try:
            return self._looks(rollout_id)
        except RuntimeError:
            ended = self.store.rollout(rollout_id)
            if ended is None or ended["status"] == "active":
                raise
            return ended["status"]  # finished from another process

    def _open(self) -> int:
        stable, canary = self.ids["stable"], self.ids["canary"]
        running = self.store.active()
        if running is None:
            self.store.set_stable(stable)
            rollout_id = self.store.start(stable, canary)
        elif (running["stable_id"], running["canary_id"]) == (stable, canary):
            rollout_id = running["id"]
        else:
            raise ValueError(f"rollout {running['id']} of {running['canary_id']} is still active")
        # live requests from before the last pause were an outage, not the canary's fault
        paused = [e["data"] for e in self.store.events() if e["kind"] == "pause" and e["rollout_id"] == rollout_id]
        self._reset_live(paused[-1]["after"] if paused else 0)
        return rollout_id

    def _reset_live(self, cursor: int) -> None:
        self.cursor, self.live_failures, self.live_down = cursor, 0, False

    def _looks(self, rollout_id: int) -> Decision:
        pauses = 0
        while True:
            rollout = self.store.require_active(rollout_id)
            look = rollout["look"]
            if rollout["weight"] != WEIGHTS[look]:
                self.store.advance(rollout_id, WEIGHTS[look])
            trip, streak = self._probe(rollout_id, look)
            if trip == "canary_down":
                return self._finish(rollout_id, "ROLLBACK", [trip])
            if trip is None:
                try:
                    verdict = self._decide(rollout_id, look)
                    worse_live = self._live(rollout_id, look)
                except Exception as e:  # no evidence is never a pass
                    self.store.append_event("error", {"look": look, "error": repr(e)}, rollout_id)
                    return self._finish(rollout_id, "HOLD", ["evaluator_error"])
                decision = None if verdict is None else verdict.decision
                if decision != "PAUSE":
                    if verdict is not None and decision == "ROLLBACK":
                        return self._finish(rollout_id, "ROLLBACK", verdict.reasons)
                    if worse_live:
                        return self._finish(rollout_id, "ROLLBACK", ["errors_up"])
                    if look < 3:
                        self.store.advance(rollout_id, WEIGHTS[look + 1], look=look + 1)
                        continue
                    if verdict is not None and decision == "PROMOTE":
                        return self._finish(rollout_id, "PROMOTE", verdict.reasons)
                    return self._finish(rollout_id, "HOLD", ["evaluator_error"] if verdict is None else verdict.reasons)

            # PAUSE: the stable release is failing too
            pauses += 1
            self.store.advance(rollout_id, 0)
            failed = [i for i, row in self.store.probes(rollout_id, "stable").items() if row.error]
            self.store.forget_probes(rollout_id, {*failed, *streak})  # ask these again, on both sides
            self._reset_live(self.store.last_request())
            self.store.append_event("pause", {"look": look, "count": pauses, "after": self.cursor}, rollout_id)
            if pauses > MAX_PAUSES:
                return "PAUSE"
            self.sleep(PAUSE_S)

    def _ask(self, side: Side, item: dict) -> Row:
        release = self.releases[side]
        reply = chat(self.urls[side], build_request(release, item, self.examples, self.root), self.timeout)
        row = result_row(release, self.ids[side], item, reply)
        try:
            return read_rows(json.dumps(row))[0]
        except InputError as e:
            return Row(item["id"], item["input"], "", row["expected"], error=f"bad reply: {e}")

    def _probe(self, rollout_id: int, look: int) -> tuple[str | None, list[str]]:
        """Ask what is still missing from looks 1..look. Returns (breaker, the canary rows of its failure run)."""
        items = [item for rows in self.probes[:look] for item in rows]
        answered = {side: self.store.probes(rollout_id, side) for side in SIDES}
        streaks: dict[Side, list[str]] = {"stable": [], "canary": []}
        if trip := self._breaker(rollout_id, streaks):
            return trip, streaks["canary"]
        for item in items:
            for side in SIDES:
                if item["id"] in answered[side]:
                    continue
                self.store.require_active(rollout_id)
                if not self.warm:
                    for url in self.urls.values():
                        warm_up(url)
                    self.warm = True
                row = self._ask(side, item)
                self.store.save_probe(rollout_id, side, row)
                streaks[side] = [*streaks[side], row.id] if row.error else []
                if trip := self._breaker(rollout_id, streaks):
                    return trip, streaks["canary"]
        self.store.require_active(rollout_id)
        return None, []

    def _breaker(self, rollout_id: int, streaks: dict[Side, list[str]]) -> str | None:
        for seq, failed in self.store.live(rollout_id, self.ids["canary"], self.cursor):
            self.cursor = seq
            self.live_failures = self.live_failures + 1 if failed else 0
            self.live_down |= self.live_failures >= BREAKER
        if len(streaks["stable"]) >= BREAKER:
            return "infra_unhealthy"
        if len(streaks["canary"]) >= BREAKER or self.live_down:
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
        counts = self.store.request_counts(rollout_id)
        stable, canary = (counts.get(self.ids[side], (0, 0)) for side in SIDES)
        if look == 3:  # at 100% stable only gets the canary's failures, so keep its counts from the earlier looks
            earlier = [
                e["data"]
                for e in self.store.events()
                if e["kind"] == "live_check" and e["rollout_id"] == rollout_id and e["data"]["look"] < 3
            ]
            stable = tuple(earlier[-1]["stable"]) if earlier else (0, 0)
        skipped = min(stable[0], canary[0]) < MIN_LIVE
        data = {"look": look, "stable": stable, "canary": canary, "skipped": skipped}
        self.store.append_event("live_check", data, rollout_id)
        return not skipped and unpaired_worse(canary[1], canary[0], stable[1], stable[0], LIVE_ALPHA)

    def _finish(self, rollout_id: int, outcome, reasons: Sequence[str]) -> Decision:
        since = self.clock()
        self.store.finish(rollout_id, outcome, reasons)
        if outcome == "ROLLBACK":
            confirm_rollback(self.store, rollout_id, self.ids["stable"], self.gateway_url, since, self.clock)
        return outcome
