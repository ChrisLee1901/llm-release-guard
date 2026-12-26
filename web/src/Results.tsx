import { hasKey, useI18n, type Key } from "./i18n";
import { REPO } from "./sources";
import { GATES, isReport, LAYERS, SIDES, type Gate, type Report, type Tally, type Tested } from "./types";
import { Loaded, printable } from "./ui";
import { useJson } from "./useJson";
import { VerdictBadge } from "./VerdictBadge";

// Empty until analyze.py has written docs/results.json: the build then ships that very file, nothing is copied by hand.
const files = import.meta.glob<string>("../../docs/results.json", { query: "?url", import: "default", eager: true });
const PUBLISHED = Object.values(files)[0]?.slice(import.meta.env.BASE_URL.length) ?? null;

export function Results({ path = PUBLISHED }: { path?: string | null }) {
  const { t } = useI18n();
  return (
    <>
      <h1 tabIndex={-1}>{t("results.title")}</h1>
      <p>{t("results.lede")}</p>
      <p className="small">
        <a href={`${REPO}/blob/main/experiments/gate/protocol.md`}>{t("results.protocol")}</a>
        {path !== null && (
          <>
            {" · "}
            <a href={`${REPO}/blob/main/docs/results.md`}>{t("results.full")}</a>
            {" · "}
            <a href={`${REPO}/blob/main/docs/results-notes.md`}>{t("results.notes")}</a>
          </>
        )}
      </p>
      {path === null ? (
        <section>
          <h2>{t("results.none")}</h2>
          <p>{t("results.none.why")}</p>
        </section>
      ) : (
        <Published path={path} />
      )}
    </>
  );
}

function Published({ path }: { path: string }) {
  return <Loaded load={useJson(path, isReport)}>{(report) => <Numbers report={report} />}</Loaded>;
}

const unique = (values: string[]) => [...new Set(values)];

function Numbers({ report }: { report: Report }) {
  const { t, num, int } = useI18n();
  const { run, releases, rollback } = report;
  const main = report.too_many_identical ? report.counts_changed : report.counts;
  const missing = releases.filter((r) => r.missing.length > 0).length;
  const span = (part: string) => {
    const n = releases.flatMap((r) => r.n[part] ?? []);
    if (!n.length) return t("results.unknown");
    const [low, high] = [Math.min(...n), Math.max(...n)];
    return low === high ? int(low) : `${int(low)}–${int(high)}`;
  };
  // "0, Tesla T4, 580.178.04, 15360 MiB" -> "Tesla T4"
  const cards = run.sessions.map(({ gpus }) =>
    gpus ? `${gpus.length}x ${unique(gpus.map((g) => g.split(", ")[1] ?? g)).join(", ")}` : t("results.unknown"),
  );
  return (
    <>
      {run.pilot && <p className="note">{t("results.pilot")}</p>}
      {!report.complete && (
        <p className="note">{t("results.incomplete", { missing: int(missing), total: int(releases.length) })}</p>
      )}
      <p className="small">
        {printable(
          t("results.conditions", {
            dates: unique(run.sessions.map((s) => s.date)).join(", ") || t("results.unknown"),
            gpus: unique(cards).join("; ") || t("results.unknown"),
            llama: run.llama_cpp ?? t("results.unknown"),
            models: report.model.join(", "),
            releases: int(releases.length),
            gate: span("gate"),
            truth: span("truth"),
          }),
        )}
      </p>
      <Versus report={report} />
      <section>
        <h2>{t("results.main")}</h2>
        {report.too_many_identical && <p>{t("results.identical")}</p>}
        <RateChart counts={main["held-out"]} />
        <p className="small">{t("results.chart.note")}</p>
        <Counts title={t("results.main")} head="results.gate" names={GATES} counts={main["held-out"]} />
        <p className="small">{t("results.main.note")}</p>
        <details>
          <summary>{t("results.other")}</summary>
          {(["all", "changed"] as const).flatMap((kind) =>
            SIDES.map((side) => {
              const title = t(`results.counted.${kind}`, { side: t(`results.side.${side}`) });
              const counts = kind === "all" ? report.counts : report.counts_changed;
              return (
                <section key={kind + side}>
                  <h3>{title}</h3>
                  <Counts title={title} head="results.gate" names={GATES} counts={counts[side]} />
                </section>
              );
            }),
          )}
        </details>
      </section>
      <section>
        <h2>{t("results.layers")}</h2>
        <Counts title={t("results.layers")} head="results.layer" names={LAYERS} counts={report.canary_counts["held-out"]} />
        <p className="small">{t("results.layers.note")}</p>
        <p>
          {rollback.median_s !== null && rollback.max_s !== null
            ? t("results.rollback", { median: num(rollback.median_s, 2), max: num(rollback.max_s, 2), n: int(rollback.n) })
            : t("results.rollback.none")}{" "}
          {rollback.unverified.length > 0 &&
            t("results.rollback.unverified", { names: printable(rollback.unverified.join(", ")) })}
        </p>
      </section>
      <Releases releases={releases} />
    </>
  );
}

/** The same rule and order as `headline` in analyze.py: what beats this repository's gate comes first. */
function Versus({ report }: { report: Report }) {
  const { t } = useI18n();
  const held = report.counts["held-out"];
  const { repo } = held;
  const rows = ["other", "trade", "tie", "repo"].flatMap((kind) =>
    (["mean", "ops", "alive"] as const).filter((g) => report.versus[g] === kind).map((g) => [kind, g] as const),
  );
  return (
    <section>
      <h2>{t("results.heading")}</h2>
      {repo.bad + repo.good === 0 ? (
        <p>{t("results.versus.none")}</p>
      ) : (
        <>
          <ul className="reasons">
            {rows.map(([kind, g]) => (
              <li key={g}>
                <strong>{t(`results.versus.${kind}` as Key, { gate: t(`results.gate.${g}`) })}</strong>{" "}
                {t("results.versus.numbers", {
                  caught: held[g].caught,
                  bad: held[g].bad,
                  blocked: held[g].false_block,
                  good: held[g].false_block_n,
                  repo_caught: repo.caught,
                  repo_bad: repo.bad,
                  repo_blocked: repo.false_block,
                  repo_good: repo.false_block_n,
                })}
              </li>
            ))}
          </ul>
          <p>
            {t("results.versus.note")} {repo.bad < 5 && t("results.versus.few", { bad: repo.bad })}
          </p>
        </>
      )}
    </section>
  );
}

const RATES = [
  ["results.caught", "caught", "bad", "caught_95"],
  ["results.blocked", "false_block", "false_block_n", "false_block_95"],
] as const;

/** The two rates of each gate with their intervals, all in one colour. Hidden from readers: the table below has it all. */
export function RateChart({ counts }: { counts: Record<Gate, Tally> }) {
  const { t, int, percent } = useI18n();
  const at = (share: number) => `${share * 100}%`;
  return (
    <div className="rates" aria-hidden="true">
      {RATES.map(([title, k, n, ci]) => (
        <div className="rate-panel" key={title}>
          <strong>{t(title)}</strong>
          {GATES.map((gate) => {
            const c = counts[gate];
            const interval = c[ci];
            return (
              <div className="rate" key={gate}>
                <span className="small">{t(`results.gate.${gate}`)}</span>
                {interval ? (
                  <>
                    <svg width="100%" height="16">
                      <line className="rate-axis" x1="0" x2="100%" y1="8" y2="8" />
                      <line className="rate-range" x1={at(interval[0])} x2={at(interval[1])} y1="8" y2="8" />
                      <circle className="rate-dot" cx={at(c[k] / c[n])} cy="8" r="6" />
                    </svg>
                    <span className="data">
                      {int(c[k])}/{int(c[n])}
                    </span>
                  </>
                ) : (
                  <span className="small quiet">{t("results.empty")}</span>
                )}
              </div>
            );
          })}
          <div className="rate-scale data">
            <span>{percent(0)}</span>
            <span>{percent(1)}</span>
          </div>
        </div>
      ))}
    </div>
  );
}

function Counts<Name extends string>({
  title,
  head,
  names,
  counts,
}: {
  title: string;
  head: "results.gate" | "results.layer";
  names: readonly Name[];
  counts: Record<Name, Tally>;
}) {
  const { t, percent } = useI18n();
  const rate = (k: number, n: number, interval: [number, number] | null) =>
    interval ? `${k}/${n} = ${percent(k / n)} [${interval.map(percent).join("; ")}]` : t("results.empty");
  const columns = ["caught", "missed", "held_bad", "blocked", "passed", "held_good", "ops_right"] as const;
  return (
    <div className="table-scroll pinned" tabIndex={0} role="group" aria-label={title}>
      <table>
        <thead>
          <tr>
            <th scope="col">{t(head)}</th>
            {columns.map((c) => (
              <th scope="col" key={c}>
                {t(`results.${c}`)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {names.map((name) => {
            const c = counts[name];
            return (
              <tr key={name}>
                <th scope="row">{t(`${head}.${name}` as Key)}</th>
                <td>{rate(c.caught, c.bad, c.caught_95)}</td>
                <td>{c.missed}</td>
                <td>{c.held_bad}</td>
                <td>{rate(c.false_block, c.false_block_n, c.false_block_95)}</td>
                <td>{c.passed}</td>
                <td>{c.held_good}</td>
                <td>{c.ops_right}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function Releases({ releases }: { releases: Tested[] }) {
  const { t, num } = useI18n();
  /** A value we have words for, or the value itself. */
  const word = (kind: "side" | "label", value: string) => {
    const key = `results.${kind}.${value}`;
    return hasKey(key) ? t(key) : printable(value);
  };
  const decision = (r: Tested, gate: Gate | "canary") => {
    const verdict = r.gates[gate];
    return verdict ? <VerdictBadge decision={printable(verdict.decision)} /> : t("results.missing");
  };
  return (
    <section>
      <h2>{t("results.releases")}</h2>
      <p className="small">{t("results.releases.note")}</p>
      <div className="table-scroll pinned releases" tabIndex={0} role="group" aria-label={t("results.releases")}>
        <table>
          <thead>
            <tr>
              <th scope="col">{t("results.release")}</th>
              <th scope="col">{t("results.side")}</th>
              <th scope="col">{t("results.label")}</th>
              <th scope="col">{t("results.drop")}</th>
              {GATES.map((g) => (
                <th scope="col" key={g}>
                  {t(`results.gate.${g}`)}
                </th>
              ))}
              <th scope="col">{t("results.layer.canary")}</th>
            </tr>
          </thead>
          <tbody>
            {releases.map((r) => (
              <tr key={r.name}>
                <th scope="row">
                  <span className="data">{printable(r.name)}</span>
                </th>
                <td>{word("side", r.side)}</td>
                <td>{r.not_runnable ? t("results.label.not_runnable") : r.label ? word("label", r.label) : t("results.missing")}</td>
                <td>
                  {Object.entries(r.drops).map(([name, d]) => (
                    <div key={name}>
                      {printable(name)} {num(d.drop, 1)} [{num(d.low, 1)}; {num(d.high, 1)}]
                    </div>
                  ))}
                </td>
                {GATES.map((g) => (
                  <td key={g}>{decision(r, g)}</td>
                ))}
                <td>{r.massive && !r.not_runnable ? decision(r, "canary") : "–"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
