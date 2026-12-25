// The contract files themselves are the only source of margin, alpha, min_samples and primary.
import massiveIntent from "../../contracts/massive-intent.toml?raw";
import massiveJson from "../../contracts/massive-json.toml?raw";
import qaShort from "../../contracts/qa-short.toml?raw";
import summaryFree from "../../contracts/summary-free.toml?raw";
import toolCall from "../../contracts/tool-call.toml?raw";
import type { Rules } from "./types";

export const CONTRACTS = {
  "massive-json": massiveJson,
  "massive-intent": massiveIntent,
  "qa-short": qaShort,
  "summary-free": summaryFree,
  "tool-call": toolCall,
};
export type ContractName = keyof typeof CONTRACTS;

/** shortcut: reads our own five one-line-per-key files; contracts typed by a user are parsed by lrg.core.config. */
export function rules(name: string): Rules {
  const text = Object.hasOwn(CONTRACTS, name) ? CONTRACTS[name as ContractName] : "";
  const line = (key: string) => {
    const value = new RegExp(`^${key} = (.+)$`, "m").exec(text)?.[1];
    if (!value) throw new Error(`contract ${name}: no ${key}`);
    return JSON.parse(value.trim());
  };
  return {
    margin: line("margin"),
    alpha: line("alpha"),
    min_samples: line("min_samples"),
    primary: line("primary"),
  };
}
