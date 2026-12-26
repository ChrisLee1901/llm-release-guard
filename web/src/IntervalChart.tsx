import { useLayoutEffect, useRef, useState } from "react";
import { hasKey, useI18n } from "./i18n";
import type { Metric } from "./types";
import { printable } from "./ui";

const HEADER = 44;
const FOOTER = 44;
const CHAR = 7.3; // width of one 12px JetBrains Mono character, rounded up

/** About four round tick values (steps of 1, 2 or 5 x 10^n) inside [low, high]. */
export function ticks(low: number, high: number) {
  const raw = (high - low) / 4;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map((m) => m * power).find((s) => s >= raw * 0.999)!;
  const digits = Math.max(0, -Math.floor(Math.log10(step * 1.001)));
  const values = [];
  for (let i = Math.ceil(low / step); i * step <= high; i++) values.push(i * step);
  return { values, digits };
}

export function domain(metrics: Metric[], margin: number | null) {
  const low = Math.min(...metrics.map((m) => m.low), margin === null ? 0 : -margin);
  const high = Math.max(...metrics.map((m) => m.high), 0);
  const pad = (high - low || 0.1) * 0.06;
  return [low - pad, high + pad] as const;
}

export function useWidth() {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(640);
  useLayoutEffect(() => {
    const node = ref.current!;
    const measure = () => node.clientWidth && setWidth(node.clientWidth);
    measure();
    if (typeof ResizeObserver === "undefined") return; // jsdom
    const observer = new ResizeObserver(measure);
    observer.observe(node);
    return () => observer.disconnect();
  }, []);
  return [ref, width] as const;
}

/**
 * Difference candidate - stable with its interval, one row per metric. `margin` is drawn only across the
 * metrics named in `primary`, because the gate compares only those with it. The picture never states a verdict.
 */
export function IntervalChart({
  metrics,
  primary = [],
  margin = null,
}: {
  metrics: Metric[];
  primary?: string[];
  margin?: number | null;
}) {
  const { t, num, signed, int } = useI18n();
  const [ref, width] = useWidth();
  const [active, setActive] = useState<number | null>(null);

  const label = (m: Metric) => (m.name === "no_error" ? t("metric.no_error") : printable(m.name));
  const help = (m: Metric) => {
    const key = `metric.${m.name.split("/").at(-1)}.help`;
    return hasKey(key) ? t(key) : "";
  };
  const means = (m: Metric) => `${num(m.stable)} → ${num(m.candidate)}`;
  const range = (m: Metric) => `[${signed(m.low)}; ${signed(m.high)}]`;
  const spoken = (m: Metric) =>
    t("chart.row", {
      name: label(m),
      stable: num(m.stable),
      candidate: num(m.candidate),
      delta: signed(m.delta),
      low: signed(m.low),
      high: signed(m.high),
      n: int(m.n),
    });

  // the metrics the margin applies to come first, so one line can cross exactly them
  const rows = [...metrics].sort((a, b) => Number(primary.includes(b.name)) - Number(primary.includes(a.name)));
  const judged = margin === null ? 0 : rows.filter((m) => primary.includes(m.name)).length;
  const bound = judged ? margin : null;

  const wide = width >= 720;
  const rowHeight = wide ? 48 : 64;
  const [left, right] = wide ? [158, width - 296] : [10, width - 10];
  const [low, high] = domain(rows, bound);
  const x = (v: number) => left + ((v - low) / (high - low)) * (right - left);
  const bottom = HEADER + rows.length * rowHeight;
  const grid = ticks(low, high);
  // text of a line sits on the side of the line that has more room
  const beside = (at: number) =>
    at > (left + right) / 2 ? { x: at - 6, textAnchor: "end" as const } : { x: at + 6, textAnchor: "start" as const };
  const room = wide ? 20 : Math.floor((width - 14 * CHAR) / CHAR) - 1;
  const short = (text: string) => (text.length > room ? `${text.slice(0, room - 1)}…` : text);
  const zeroLabel = t("chart.zero").length * CHAR;
  const shown = active === null ? undefined : rows[active];

  return (
    <div className="chart">
      <div className="chart-canvas" ref={ref} onMouseLeave={() => setActive(null)}>
        <svg
          width={width}
          height={bottom + FOOTER}
          role="group"
          aria-label={t("chart.label", { names: rows.map(label).join(", ") })}
          onKeyDown={(e) => e.key === "Escape" && setActive(null)}
        >
          <g aria-hidden="true">
            {bound !== null && (
              <rect className="tolerance" x={x(-bound)} y={HEADER} width={x(0) - x(-bound)} height={judged * rowHeight} />
            )}
            {grid.values.map((v) => (
              <g key={v}>
                <line className="grid" x1={x(v)} x2={x(v)} y1={HEADER} y2={bottom} />
                <text x={x(v)} y={bottom + 16} textAnchor="middle" className="quiet">
                  {num(v, grid.digits)}
                </text>
              </g>
            ))}
            {bound !== null && (
              <line className="margin" x1={x(-bound)} x2={x(-bound)} y1={20} y2={HEADER + judged * rowHeight} />
            )}
            <line className="zero" x1={x(0)} x2={x(0)} y1={36} y2={bottom} />
            {bound !== null && (
              <text {...beside(x(-bound))} y={14} className="quiet">
                {t("chart.margin", { value: num(-bound, 2) })}
              </text>
            )}
            {/* the margin line may pass here */}
            <rect
              className="cover"
              x={x(0) - (x(0) > (left + right) / 2 ? zeroLabel + 8 : -4)}
              y={19}
              width={zeroLabel + 4}
              height={17}
            />
            <text {...beside(x(0))} y={32}>
              {t("chart.zero")}
            </text>
            <text x={wide ? left : 0} y={bottom + 36} className="quiet">
              {t("chart.worse")}
            </text>
          </g>
          {rows.map((m, i) => {
            const top = HEADER + i * rowHeight;
            const y = top + (wide ? 24 : 46);
            return (
              <g
                key={m.name}
                className="row"
                role="img"
                tabIndex={0}
                aria-label={spoken(m)}
                onMouseEnter={() => setActive(i)}
                onFocus={() => setActive(i)}
                onBlur={() => setActive(null)}
              >
                {!wide && <rect className="cover" x={0} y={top} width={width} height={34} />}
                <rect className="row-area" x={1} y={top + 1} width={width - 2} height={rowHeight - 2} />
                <path
                  className="interval"
                  d={`M${x(m.low)} ${y}H${x(m.high)}M${x(m.low)} ${y - 6}v12M${x(m.high)} ${y - 6}v12`}
                  // drawn outward from the measurement, one row after the other; 180 + 520 ms at most
                  style={{ transformOrigin: `${x(m.delta)}px ${y}px`, animationDelay: `${Math.min(i * 60, 180)}ms` }}
                />
                <circle className="dot" cx={x(m.delta)} cy={y} r={6} />
                <text x={wide ? 6 : 4} y={wide ? y + 4 : top + 14} className="name">
                  {short(label(m))}
                </text>
                <text x={width - 4} y={top + (wide ? 20 : 14)} textAnchor="end">
                  {means(m)}
                </text>
                <text x={width - 4} y={top + (wide ? 36 : 30)} textAnchor="end">
                  {`${signed(m.delta)} ${range(m)}`}
                </text>
              </g>
            );
          })}
        </svg>
        {shown && active !== null && (
          <div className="tooltip" aria-hidden="true" style={{ top: HEADER + (active + 1) * rowHeight }}>
            <strong>{label(shown)}</strong>
            {help(shown) && <span>{help(shown)}</span>}
            <span className="data">
              {means(shown)}, {signed(shown.delta)} {range(shown)}, n = {int(shown.n)}
            </span>
          </div>
        )}
      </div>
      <details>
        <summary>{t("chart.table")}</summary>
        <div className="table-scroll" tabIndex={0} role="group" aria-label={t("chart.table")}>
          <table>
            <thead>
              <tr>
                <th scope="col">{t("table.metric")}</th>
                <th scope="col">{t("table.stable")}</th>
                <th scope="col">{t("table.candidate")}</th>
                <th scope="col">{t("table.delta")}</th>
                <th scope="col">{t("table.interval")}</th>
                <th scope="col">{t("table.n")}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((m) => (
                <tr key={m.name}>
                  <th scope="row">
                    <span className="data">{label(m)}</span>
                    {help(m) && <small>{help(m)}</small>}
                  </th>
                  <td>{num(m.stable)}</td>
                  <td>{num(m.candidate)}</td>
                  <td>{signed(m.delta)}</td>
                  <td>{range(m)}</td>
                  <td>{int(m.n)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  );
}
