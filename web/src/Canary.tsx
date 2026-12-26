import { Fragment, useState } from "react";
import { rules } from "./contracts";
import { MainChart, Reasons } from "./Evidence";
import { useI18n } from "./i18n";
import { useWidth } from "./IntervalChart";
import { isCanary, type Rollout, type Step } from "./types";
import { Loaded, printable } from "./ui";
import { useJson } from "./useJson";
import { VerdictBadge } from "./VerdictBadge";

type Look = Step & { kind: "look" };

export const clock = (seconds: number) =>
  `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;

export function Canary() {
  const { t, lang, int } = useI18n();
  const load = useJson("data/canary.json", isCanary);
  return (
    <>
      <h1 tabIndex={-1}>{t("canary.title")}</h1>
      <p>{t("canary.lede")}</p>
      <Loaded load={load}>
        {(record) => {
          const end = Math.max(...record.rollouts.flatMap((r) => r.steps.map((s) => s.at_s)));
          return (
            <>
              <div className="note">
                <p>{t("canary.recorded", { date: record.recorded_at, hardware: record.hardware })}</p>
                <p>{t("canary.once")}</p>
              </div>
              {record.rollouts.map((r) => (
                <article className="case rollout" key={r.id}>
                  <div className="case-head">
                    <div>
                      <h2>{r.title[lang]}</h2>
                      <VerdictBadge decision={r.decision} large />
                      <p>{r.change[lang]}</p>
                    </div>
                    <div className="case-record">
                      <p>
                        {t("replay.stable")} <code>{r.model.stable}</code>
                        <br />
                        {t("replay.candidate")} <code>{r.model.candidate}</code>
                      </p>
                    </div>
                  </div>
                  <section>
                    <h3>{t("canary.weight")}</h3>
                    <WeightChart steps={r.steps} end={end} />
                    <p className="small">
                      {t("canary.requests", { sent: int(r.requests.sent), failed: int(r.requests.failed) })}
                    </p>
                  </section>
                  <Steps rollout={r} primary={rules(record.contract).primary} />
                  <Reasons codes={r.reasons} />
                  {r.metrics.length > 0 && (
                    <section>
                      <h3>{t("canary.last")}</h3>
                      <MainChart metrics={r.metrics} rules={rules(record.contract)} />
                    </section>
                  )}
                </article>
              ))}
            </>
          );
        }}
      </Loaded>
    </>
  );
}

const TOP = 28;
const BASE = 168;
const LEFT = 48;

/** The weight over time as a step line, one dot per look. `end` is shared, so two charts have the same time scale. */
export function WeightChart({ steps, end }: { steps: Step[]; end: number }) {
  const { t, num, int } = useI18n();
  const [ref, width] = useWidth();
  const [active, setActive] = useState<number | null>(null);
  const x = (s: number) => LEFT + (s / end) * (width - LEFT - 24);
  const y = (weight: number) => BASE - (weight / 100) * (BASE - TOP);

  let weight = 0;
  let line = `M${x(0)} ${y(0)}`;
  const area = [`${x(0)},${y(0)}`]; // the same steps, closed along 0%: the fill under the line
  const looks: (Look & { weight: number })[] = [];
  for (const s of steps) {
    if (s.kind === "look") looks.push({ ...s, weight });
    // a promoted candidate keeps all traffic; any other end gives it back
    const next = s.kind === "weight" ? s.weight : s.kind === "finish" && s.decision !== "PROMOTE" ? 0 : weight;
    line += `H${x(s.at_s)}V${y(next)}`;
    area.push(`${x(s.at_s)},${y(weight)}`, `${x(s.at_s)},${y(next)}`);
    weight = next;
  }
  area.push(`${x(steps.at(-1)?.at_s ?? 0)},${BASE}`);
  const spoken = (s: Look & { weight: number }) =>
    t("canary.look.spoken", {
      time: clock(s.at_s),
      look: s.look,
      n: int(s.n),
      weight: s.weight,
      scores: s.scores
        .map((m) => t("canary.score", { name: printable(m.name), stable: num(m.stable), candidate: num(m.candidate) }))
        .join("; "),
      decision: s.decision === null ? t("canary.continue") : printable(s.decision),
    });
  // shortcut: a tick every two minutes, choose the step from `end` when a rollout lasts longer than about 15 minutes
  const minutes = Array.from({ length: Math.floor(end / 120) + 1 }, (_, i) => i * 120);

  return (
    <div className="chart">
      <div className="chart-canvas" ref={ref} onMouseLeave={() => setActive(null)}>
        <svg
          width={width}
          height={BASE + 44}
          role="group"
          aria-label={t("canary.weight.label")}
          onKeyDown={(e) => e.key === "Escape" && setActive(null)}
        >
          <g aria-hidden="true">
            <polygon className="area" points={area.join(" ")} />
            {[0, 10, 50, 100].map((w) => (
              <Fragment key={w}>
                <line className="grid" x1={LEFT} x2={width - 24} y1={y(w)} y2={y(w)} />
                <text x={LEFT - 8} y={y(w) + 4} textAnchor="end" className="quiet">
                  {w}%
                </text>
              </Fragment>
            ))}
            {minutes.map((s) => (
              <text key={s} x={x(s)} y={BASE + 18} textAnchor="middle" className="quiet">
                {clock(s)}
              </text>
            ))}
            <text x={LEFT} y={BASE + 36} className="quiet">
              {t("canary.weight.time")}
            </text>
            <path className="weight-line" d={line} pathLength={1} />
          </g>
          {looks.map((s, i) => {
            const right = x(s.at_s) > width / 2;
            return (
              <g
                key={i}
                className="row"
                role="img"
                tabIndex={0}
                aria-label={spoken(s)}
                onMouseEnter={() => setActive(i)}
                onFocus={() => setActive(i)}
                onBlur={() => setActive(null)}
              >
                <rect className="row-area" x={x(s.at_s) - 22} y={2} width={44} height={BASE + 2} />
                <circle className="dot" cx={x(s.at_s)} cy={y(s.weight)} r={5} />
                <text x={x(s.at_s) + (right ? -8 : 8)} y={y(s.weight) - 10} textAnchor={right ? "end" : "start"}>
                  {s.decision === null ? t("canary.look", { look: s.look }) : printable(s.decision)}
                </text>
              </g>
            );
          })}
        </svg>
        {active !== null && looks[active] && (
          <div className="tooltip" aria-hidden="true" style={{ top: BASE + 8 }}>
            {spoken(looks[active])}
          </div>
        )}
      </div>
    </div>
  );
}

function Steps({ rollout, primary }: { rollout: Rollout; primary: string[] }) {
  const { t, num, int } = useI18n();
  const event = (s: Step) => {
    if (s.kind === "weight") return t("canary.step.weight", { weight: s.weight });
    if (s.kind === "look") return t("canary.step.look", { look: s.look, n: int(s.n) });
    if (s.kind === "finish") return t(s.decision === "PROMOTE" ? "canary.step.promoted" : "canary.step.stable");
    return s.verified
      ? t("canary.step.verified", { answers: s.answers, seconds: num(s.seconds, 2) })
      : t("canary.step.unverified");
  };
  return (
    <section>
      <h3>{t("canary.steps")}</h3>
      <div className="table-scroll" tabIndex={0} role="group" aria-label={`${t("canary.steps")}: ${rollout.id}`}>
        <table className="steps">
          <thead>
            <tr>
              <th scope="col">{t("canary.table.time")}</th>
              <th scope="col">{t("canary.table.event")}</th>
              {primary.map((m) => (
                <th scope="col" key={m}>
                  {m}
                </th>
              ))}
              <th scope="col">{t("canary.table.decision")}</th>
            </tr>
          </thead>
          <tbody>
            {rollout.steps.map((s, i) => (
              <tr key={i}>
                <td>{clock(s.at_s)}</td>
                <th scope="row">{event(s)}</th>
                {primary.map((m) => {
                  const score = s.kind === "look" && s.scores.find((x) => x.name === m);
                  return <td key={m}>{score && `${num(score.stable)} → ${num(score.candidate)}`}</td>;
                })}
                <td>
                  {s.kind === "look" &&
                    (s.decision === null ? t("canary.continue") : <VerdictBadge decision={s.decision} />)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small">{t("canary.steps.note")}</p>
    </section>
  );
}
