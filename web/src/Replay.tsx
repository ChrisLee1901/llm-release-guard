import { useEffect, useRef } from "react";
import { rules } from "./contracts";
import { Evidence, Failures } from "./Evidence";
import { hasKey, useI18n } from "./i18n";
import { ATTRIBUTION, SOURCES } from "./sources";
import { isIndex, isRecord, type Index } from "./types";
import { ErrorBox, Loaded } from "./ui";
import { useJson } from "./useJson";
import { VerdictBadge } from "./VerdictBadge";

export function Replay({ id }: { id?: string }) {
  const { t } = useI18n();
  const load = useJson("data/index.json", isIndex);
  return (
    <>
      <h1 tabIndex={-1}>{t("replay.title")}</h1>
      <p>{t("replay.lede")}</p>
      <Loaded load={load}>{(index) => <Cases index={index} id={id} />}</Loaded>
      <section className="states">
        <h2>{t("replay.states")}</h2>
        <ul className="legend">
          {["PROMOTE", "HOLD", "ROLLBACK", "PAUSE"].map((d) => (
            <li key={d}>
              <VerdictBadge decision={d} large />
              {d === "PAUSE" && <span className="small">{t("replay.nopause")}</span>}
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}

/** One link per recorded release; also the list on the first screen. */
export function CaseLinks({ records, current }: { records: Index["records"]; current?: Index["records"][number] }) {
  const { lang } = useI18n();
  return (
    <ul>
      {records.map((r) => (
        <li key={r.id}>
          <a href={`#/replay/${r.id}`} aria-current={r === current ? "page" : undefined}>
            <span>{r.title[lang]}</span>
            <VerdictBadge decision={r.decision} />
          </a>
        </li>
      ))}
    </ul>
  );
}

function Cases({ index, id }: { index: Index; id?: string }) {
  const { t, lang } = useI18n();
  // only an id from the index is ever put in a URL
  const entry = id === undefined ? index.records[0] : index.records.find((r) => r.id === id);
  return (
    <div className="replay">
      <nav aria-label={t("replay.list")} className="case-list">
        <CaseLinks records={index.records} current={entry} />
      </nav>
      <label className="case-select">
        {t("replay.pick")}
        <select value={entry?.id ?? ""} onChange={(e) => (location.hash = `#/replay/${e.target.value}`)}>
          {!entry && <option value="" disabled />}
          {index.records.map((r) => (
            <option key={r.id} value={r.id}>
              {r.title[lang]}: {r.decision}
            </option>
          ))}
        </select>
      </label>
      {entry ? (
        <Case key={entry.id} id={entry.id} chosen={id !== undefined} />
      ) : (
        <ErrorBox>
          {t("replay.missing")} <a href="#/replay">{t("replay.back")}</a>
        </ErrorBox>
      )}
    </div>
  );
}

function Case({ id, chosen }: { id: string; chosen: boolean }) {
  const { t, lang, int, num } = useI18n();
  const load = useJson(`data/${id}.json`, isRecord);
  const heading = useRef<HTMLHeadingElement>(null);
  const ready = load.data !== undefined;
  useEffect(() => {
    // after a click in the list, continue reading at the case; arrow keys in the <select> keep their focus
    if (ready && chosen && document.activeElement?.closest(".case-list")) heading.current?.focus();
  }, [ready, chosen]);
  return (
    <article className="case">
      <Loaded load={load}>
        {(r) => {
          const source = SOURCES[r.contract];
          const note = `note.${r.id}`;
          return (
            <>
              <div className="case-head">
                <div>
                  <h2 ref={heading} tabIndex={-1}>
                    {r.title[lang]}
                  </h2>
                  <VerdictBadge decision={r.verdict.decision} large />
                  <section>
                    <h3>{t("replay.change")}</h3>
                    <p>{r.change[lang]}</p>
                  </section>
                </div>
                <div className="case-record">
                  <p>{t("replay.recorded", { date: r.recorded_at, hardware: r.hardware, n: int(r.verdict.n) })}</p>
                  <p>
                    {t("replay.stable")} <code>{r.model.stable}</code>
                    <br />
                    {t("replay.candidate")} <code>{r.model.candidate}</code>
                  </p>
                </div>
              </div>
              <Evidence
                verdict={r.verdict}
                rules={rules(r.contract)}
                note={hasKey(note) && t(note, { f1: num(r.verdict.metrics[0]?.stable ?? 0, 2) })}
              />
              <Failures
                failures={r.failures}
                total={r.failures_total}
                decision={r.verdict.decision}
                withheld={source?.withheld}
                lang={source?.lang}
              />
              {source && (
                <section>
                  <h3>{t("replay.source")}</h3>
                  <p className="small">
                    <a href={source.url}>{source.name}</a>, <a href={source.licenceUrl}>{source.licence}</a>.{" "}
                    {t(source.withheld ? "replay.source.none" : "replay.source.text")}{" "}
                    <a href={ATTRIBUTION}>{t("footer.attribution")}</a>
                  </p>
                </section>
              )}
            </>
          );
        }}
      </Loaded>
    </article>
  );
}
