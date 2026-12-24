"""Shared data types. Defined here only."""

from dataclasses import dataclass
from typing import Any, Literal

Decision = Literal["PROMOTE", "HOLD", "ROLLBACK", "PAUSE"]


@dataclass(frozen=True)
class Row:
    """One JSONL line, also the format of a user's uploaded file."""

    id: str
    input: str
    output: str
    expected: Any = None
    tool_calls: tuple[dict, ...] = ()
    finish_reason: str = "stop"
    latency_ms: float | None = None
    completion_tokens: int | None = None
    error: str | None = None
    slices: tuple[str, ...] = ()


@dataclass(frozen=True)
class Score:
    id: str
    values: dict[str, float]  # each in [0, 1], higher is better
    hard_fail: bool = False  # broken format or violated invariant
    reasons: tuple[str, ...] = ()


@dataclass(frozen=True)
class MetricResult:
    name: str
    n: int
    stable: float
    candidate: float
    delta: float
    low: float  # interval of (candidate - stable)
    high: float


@dataclass(frozen=True)
class Verdict:
    decision: Decision
    reasons: tuple[str, ...]
    metrics: tuple[MetricResult, ...]
    slices: tuple[MetricResult, ...]
    n: int
    contract: str
    stable_id: str
    candidate_id: str


@dataclass(frozen=True)
class ScoredPair:
    """The only thing the statistics see."""

    id: str
    stable: Score
    candidate: Score
    stable_error: bool  # Row.error is not empty
    candidate_error: bool
    stable_latency_ms: float | None
    candidate_latency_ms: float | None
    stable_tokens: int | None
    candidate_tokens: int | None
    slices: tuple[str, ...]


@dataclass(frozen=True)
class Failure:
    """A row the candidate gets wrong and the stable release gets right, for display."""

    id: str
    input: str
    expected: Any
    stable: str
    candidate: str
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class Contract:
    name: str
    family: str
    margin: float
    alpha: float
    min_samples: int
    primary: tuple[str, ...]
    slices: tuple[str, ...]
    latency_p95_ratio: float | None
    tokens_ratio: float | None
    options: dict[str, Any]
    known_bad: str | None


@dataclass(frozen=True)
class Release:
    """Keeps the tables of the release TOML file."""

    name: str
    contract: str
    model: dict[str, Any]
    prompt: dict[str, Any]
    sampling: dict[str, Any]
    server: dict[str, Any]
