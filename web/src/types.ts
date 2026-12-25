// Shapes written by scripts/export_replay.py and src/lrg/core/browser.py.
import { CONTRACTS } from "./contracts";
import type { Lang } from "./i18n";

export interface Metric {
  name: string;
  n: number;
  stable: number;
  candidate: number;
  delta: number;
  low: number;
  high: number;
}

export interface Verdict {
  decision: string;
  reasons: string[];
  metrics: Metric[];
  slices: Metric[];
  n: number;
  contract: string;
  stable_id: string;
  candidate_id: string;
}

export interface Failure {
  id?: string;
  input: string;
  expected: unknown;
  stable: string;
  candidate: string;
}

export interface Rules {
  margin: number;
  alpha: number;
  min_samples: number;
  primary: string[];
}

type Text = Record<Lang, string>;

export interface ReplayRecord {
  id: string;
  title: Text;
  contract: string;
  change: Text;
  recorded_at: string;
  hardware: string;
  model: { stable: string; candidate: string };
  verdict: Verdict;
  failures: Failure[];
  failures_total: number;
}

export interface Index {
  records: { id: string; title: Text; contract: string; decision: string }[];
}

interface Scores {
  name: string;
  stable: number;
  candidate: number;
}
export type Step = { at_s: number } & (
  | { kind: "weight"; weight: number }
  | { kind: "look"; look: number; n: number; decision: string | null; scores: Scores[] }
  | { kind: "finish"; decision: string; reasons: string[] }
  | { kind: "rollback_check"; verified: boolean; answers: number; seconds: number }
);

export interface Rollout {
  id: string;
  title: Text;
  change: Text;
  model: { stable: string; candidate: string };
  decision: string;
  reasons: string[];
  requests: { sent: number; failed: number };
  steps: Step[];
  metrics: Metric[];
}

/** Written by scripts/export_canary.py. */
export interface CanaryRecord {
  contract: string;
  recorded_at: string;
  hardware: string;
  traffic: "simulated";
  rollouts: Rollout[];
}

export const SIDES = ["held-out", "tune", "all"] as const;
export const GATES = ["alive", "ops", "mean", "repo"] as const;
export const LAYERS = ["repo", "canary", "both"] as const;
export type Side = (typeof SIDES)[number];
export type Gate = (typeof GATES)[number];
export type Layer = (typeof LAYERS)[number];

export interface Tally {
  releases: number;
  bad: number;
  good: number;
  caught: number;
  missed: number;
  held_bad: number;
  false_block: number;
  false_block_n: number;
  passed: number;
  held_good: number;
  ops_right: number;
  caught_95: [number, number] | null;
  false_block_95: [number, number] | null;
}

export interface Tested {
  name: string;
  side: string;
  massive: boolean;
  label: string | null;
  not_runnable: boolean;
  missing: string[];
  n: Record<string, number>;
  drops: Record<string, { drop: number; low: number; high: number }>;
  gates: Partial<Record<Gate | Layer, { decision: string }>>;
}

/** The part of docs/results.json (experiments/gate/analyze.py) that the page shows. */
export interface Report {
  run: { pilot: boolean | null; llama_cpp: string | null; sessions: { date: string; gpus: string[] | null }[] };
  model: string[];
  complete: boolean;
  too_many_identical: boolean;
  versus: Record<"alive" | "ops" | "mean", string>;
  counts: Record<Side, Record<Gate, Tally>>;
  counts_changed: Record<Side, Record<Gate, Tally>>;
  canary_counts: Record<Side, Record<Layer, Tally>>;
  rollback: { n: number; median_s: number | null; max_s: number | null; unverified: string[] };
  releases: Tested[];
}

type Check = (v: unknown) => boolean;
const str: Check = (v) => typeof v === "string";
const num: Check = (v) => typeof v === "number" && Number.isFinite(v);
const list =
  (item: Check): Check =>
  (v) =>
    Array.isArray(v) && v.every(item);
const shape =
  (fields: Record<string, Check>): Check =>
  (v) =>
    typeof v === "object" && v !== null && Object.entries(fields).every(([k, ok]) => ok((v as Record<string, unknown>)[k]));

const text = shape({ vi: str, en: str });
const metric = shape({ name: str, n: num, stable: num, candidate: num, delta: num, low: num, high: num });
const verdict = shape({
  decision: str,
  reasons: list(str),
  metrics: list(metric),
  slices: list(metric),
  n: num,
  contract: str,
});
const record = shape({
  id: str,
  title: text,
  contract: (v) => str(v) && Object.hasOwn(CONTRACTS, v as string),
  change: text,
  recorded_at: str,
  hardware: str,
  model: shape({ stable: str, candidate: str }),
  verdict,
  failures: list(shape({ input: str, stable: str, candidate: str })),
  failures_total: num,
});
const index = shape({ records: list(shape({ id: str, title: text, contract: str, decision: str })) });

const bool: Check = (v) => typeof v === "boolean";
const maybe =
  (item: Check): Check =>
  (v) =>
    v === null || item(v);
const every =
  (item: Check): Check =>
  (v) =>
    typeof v === "object" && v !== null && !Array.isArray(v) && Object.values(v).every(item);
const each = (keys: readonly string[], item: Check) => shape(Object.fromEntries(keys.map((k) => [k, item])));

const STEPS: Record<string, Check> = {
  weight: shape({ weight: num }),
  look: shape({ look: num, n: num, decision: maybe(str), scores: list(shape({ name: str, stable: num, candidate: num })) }),
  finish: shape({ decision: str, reasons: list(str) }),
  rollback_check: shape({ verified: bool, answers: num, seconds: num }),
};
const step: Check = (v) => {
  if (!shape({ at_s: num, kind: str })(v)) return false;
  const { kind } = v as { kind: string };
  return Object.hasOwn(STEPS, kind) && STEPS[kind]!(v);
};
const canary = shape({
  contract: (v) => str(v) && Object.hasOwn(CONTRACTS, v as string),
  recorded_at: str,
  hardware: str,
  traffic: (v) => v === "simulated", // the page says so
  rollouts: list(
    shape({
      id: str,
      title: text,
      change: text,
      model: shape({ stable: str, candidate: str }),
      decision: str,
      reasons: list(str),
      requests: shape({ sent: num, failed: num }),
      steps: list(step),
      metrics: list(metric),
    }),
  ),
});

const share = maybe((v) => list(num)(v) && (v as number[]).length === 2);
const tally = shape({
  ...Object.fromEntries(
    ["releases", "bad", "good", "caught", "missed", "held_bad", "false_block", "false_block_n", "passed", "held_good", "ops_right"].map(
      (k) => [k, num],
    ),
  ),
  caught_95: share,
  false_block_95: share,
});
const report = shape({
  run: shape({
    pilot: maybe(bool),
    llama_cpp: maybe(str),
    sessions: list(shape({ date: str, gpus: maybe(list(str)) })),
  }),
  model: list(str),
  complete: bool,
  too_many_identical: bool,
  versus: each(["alive", "ops", "mean"], str),
  counts: each(SIDES, each(GATES, tally)),
  counts_changed: each(SIDES, each(GATES, tally)),
  canary_counts: each(SIDES, each(LAYERS, tally)),
  rollback: shape({ n: num, median_s: maybe(num), max_s: maybe(num), unverified: list(str) }),
  releases: list(
    shape({
      name: str,
      side: str,
      massive: bool,
      label: maybe(str),
      not_runnable: bool,
      missing: list(str),
      n: every(num),
      drops: every(shape({ drop: num, low: num, high: num })),
      gates: every(shape({ decision: str })),
    }),
  ),
});

export const isCanary = (v: unknown): v is CanaryRecord => canary(v);
export const isReport = (v: unknown): v is Report => report(v);
export const isRecord = (v: unknown): v is ReplayRecord => record(v);
export const isIndex = (v: unknown): v is Index => index(v);
