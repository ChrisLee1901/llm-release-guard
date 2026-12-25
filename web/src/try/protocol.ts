import type { Failure, Rules, Verdict } from "../types";

export interface Job {
  contract: string;
  stable: string;
  candidate: string;
}

/** What lrg.core.browser.run returns. */
export type Answer =
  | {
      ok: true;
      verdict: Verdict;
      contract: Rules;
      failures: Failure[];
      failures_total: number;
      markdown: { vi: string; en: string };
    }
  | { ok: false; error: string; where: "contract" | "stable" | "candidate" | null; line: number | null };

export type Message = { type: "ready" } | { type: "load-failed" } | { type: "answer"; json: string } | { type: "crash" };
