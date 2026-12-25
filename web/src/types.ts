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

export const isRecord = (v: unknown): v is ReplayRecord => record(v);
export const isIndex = (v: unknown): v is Index => index(v);
