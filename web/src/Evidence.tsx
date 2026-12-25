import { useState, type ReactNode } from "react";
import { hasKey, useI18n } from "./i18n";
import { IntervalChart } from "./IntervalChart";
import type { Failure, Metric, Rules, Verdict } from "./types";
import { Output, printable } from "./ui";

export function Reasons({ codes }: { codes: string[] }) {
  const { t } = useI18n();
  return (
    <section>
      <h3>{t("reasons")}</h3>
      <ul className="reasons">
        {codes.map((code) => {
          const [kind = "", ...rest] = code.split(":");
          const key = `reason.${kind}`;
          return (
            <li key={code}>
              {hasKey(key) && `${t(key, { name: printable(rest.join(":")) })} `}
              <code>{printable(code)}</code>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

export function Failures({
  failures,
  total,
  decision,
  withheld = false,
  lang,
}: {
  failures: Failure[];
  total: number;
  decision: string;
  withheld?: boolean;
  lang?: string;
}) {
  const { t, int } = useI18n();
  const [all, setAll] = useState(false);
  const shown = all ? failures : failures.slice(0, 3);
  let count = t("failures.count", { shown: int(failures.length), total: int(total) });
  if (withheld) count = t("failures.hidden", { total: int(total) });
  else if (!total) count = t("failures.none");
  return (
    <section>
      <h3>{t("failures.title")}</h3>
      <p>
        {count} {decision === "PROMOTE" && total > 0 && t("failures.promote")}
      </p>
      <ol className="failures">
        {shown.map((f, i) => (
          <li key={i}>
            <FailureCase failure={f} lang={lang} />
          </li>
        ))}
      </ol>
      {failures.length > 3 && (
        <button type="button" className="button" aria-expanded={all} onClick={() => setAll(!all)}>
          {all ? t("failures.less") : t("failures.more", { n: failures.length - 3 })}
        </button>
      )}
    </section>
  );
}

/** `lang` is the language of the rows, so that a screen reader picks the right voice; unknown for a user's files. */
export function FailureCase({ failure, lang }: { failure: Failure; lang?: string }) {
  const { t } = useI18n();
  return (
    <div className="failure">
      <Output label={t("failures.input") + (failure.id ? ` (id ${failure.id})` : "")} value={failure.input} lang={lang} />
      <Output label={t("failures.expected")} value={failure.expected} lang={lang} />
      <Output label={t("failures.stable")} value={failure.stable} lang={lang} />
      <Output label={t("failures.candidate")} value={failure.candidate} lang={lang} />
    </div>
  );
}

export function MainChart({ metrics, rules }: { metrics: Metric[]; rules: Rules }) {
  const { t, percent } = useI18n();
  return (
    <>
      <IntervalChart metrics={metrics} primary={rules.primary} margin={rules.margin} />
      <p className="small">{t("chart.note", { level: percent(1 - 2 * rules.alpha) })}</p>
    </>
  );
}

/** Reasons, chart and slices of one verdict; the same for a replay and for a user's own files. */
export function Evidence({ verdict, rules, note }: { verdict: Verdict; rules: Rules; note?: ReactNode }) {
  const { t } = useI18n();
  return (
    <>
      <Reasons codes={verdict.reasons} />
      {note && <p className="note">{note}</p>}
      {verdict.metrics.length > 0 && (
        <section>
          <h3>{t("chart.title")}</h3>
          <MainChart metrics={verdict.metrics} rules={rules} />
        </section>
      )}
      {verdict.slices.length > 0 && (
        <details className="slices">
          <summary>{t("slices")}</summary>
          <IntervalChart metrics={verdict.slices} />
          <p className="small">{t("chart.slices.note")}</p>
        </details>
      )}
    </>
  );
}
