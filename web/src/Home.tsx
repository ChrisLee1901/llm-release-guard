import { FailureCase, MainChart } from "./Evidence";
import { useI18n } from "./i18n";
import { rules } from "./contracts";
import { isRecord, type ReplayRecord } from "./types";
import { Loaded } from "./ui";
import { useJson } from "./useJson";
import { VerdictBadge } from "./VerdictBadge";

const calendarOf = (r: ReplayRecord) => r.verdict.slices.find((s) => s.name === "calendar/intent");
const isHomeRecord = (v: unknown): v is ReplayRecord => isRecord(v) && !!calendarOf(v) && v.failures.length > 0;

export function Home() {
  const { t, int, percent } = useI18n();
  const load = useJson("data/massive-json-no-calendar.json", isHomeRecord);
  return (
    <Loaded load={load}>
      {(record) => {
        const { verdict, contract, failures } = record;
        const calendar = calendarOf(record)!;
        return (
          <div className="home">
            <div className="home-claim">
              <h1 tabIndex={-1}>{t("home.title", { n: int(verdict.n) })}</h1>
              <p>{t("home.what")}</p>
              <p>{t("home.lede", { stable: percent(calendar.stable), candidate: percent(calendar.candidate) })}</p>
              <VerdictBadge decision={verdict.decision} large />
              <p>{t("home.verdict", { n: int(verdict.n) })}</p>
              <div className="actions">
                <a className="button button-main" href="#/replay">
                  {t("home.replay")}
                </a>
                <a className="button" href="#/try">
                  {t("home.try")}
                </a>
              </div>
            </div>
            <div className="home-proof">
              <section>
                <h2>{t("home.example")}</h2>
                <FailureCase failure={failures[0]!} lang="vi" />
              </section>
              <section>
                <h2>{t("chart.title")}</h2>
                <MainChart metrics={verdict.metrics} rules={rules(contract)} />
                <p className="small">
                  {t("replay.recorded", { date: record.recorded_at, hardware: record.hardware, n: int(verdict.n) })}
                </p>
              </section>
            </div>
          </div>
        );
      }}
    </Loaded>
  );
}
