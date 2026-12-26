import { FailureCase, MainChart } from "./Evidence";
import { useI18n } from "./i18n";
import { rules } from "./contracts";
import { CaseLinks } from "./Replay";
import { REPO } from "./sources";
import { isIndex, isRecord, type ReplayRecord } from "./types";
import { Loaded } from "./ui";
import { useJson } from "./useJson";
import { VerdictBadge } from "./VerdictBadge";

const calendarOf = (r: ReplayRecord) => r.verdict.slices.find((s) => s.name === "calendar/intent");
const isHomeRecord = (v: unknown): v is ReplayRecord => isRecord(v) && !!calendarOf(v) && v.failures.length > 0;

// copied from "Try it in three commands" in README.md
const COMMANDS = `git clone https://github.com/ChrisLee1901/llm-release-guard
cd llm-release-guard
uv run lrg gate --contract examples/contract.toml --stable examples/stable.jsonl --candidate examples/bad.jsonl`;

export function Home() {
  const { t, int, percent } = useI18n();
  const load = useJson("data/massive-json-no-calendar.json", isHomeRecord);
  return (
    <Loaded load={load}>
      {(record) => {
        const { verdict, contract, failures } = record;
        const calendar = calendarOf(record)!;
        return (
          <>
            <div className="hero dye">
              <h1 tabIndex={-1}>{t("home.title", { n: int(verdict.n) })}</h1>
              <div className="hero-claim">
                <div>
                  <p className="lede">{t("home.what")}</p>
                  <p>{t("home.lede", { stable: percent(calendar.stable), candidate: percent(calendar.candidate) })}</p>
                  <div className="actions">
                    <a className="button button-main" href="#/replay">
                      {t("home.replay")}
                    </a>
                    <a className="button" href="#/try">
                      {t("home.try")}
                    </a>
                  </div>
                </div>
                <div>
                  <VerdictBadge decision={verdict.decision} large />
                  <p>{t("home.verdict", { n: int(verdict.n) })}</p>
                </div>
              </div>
              <section>
                <h2>{t("chart.title")}</h2>
                <MainChart metrics={verdict.metrics} rules={rules(contract)} />
                <p className="small">
                  {t("replay.recorded", { date: record.recorded_at, hardware: record.hardware, n: int(verdict.n) })}
                </p>
              </section>
            </div>
            <section>
              <h2>{t("home.example")}</h2>
              <FailureCase failure={failures[0]!} lang="vi" />
            </section>
            <Recorded />
            <section>
              <h2>{t("home.cli")}</h2>
              <pre tabIndex={0} role="group" aria-label={t("home.cli")}>
                {COMMANDS}
              </pre>
              <p>
                {t("home.cli.text")} <a href={REPO}>{t("footer.repo")}</a>
              </p>
              <p>
                <a href="#/results">{t("home.results")}</a>
              </p>
            </section>
          </>
        );
      }}
    </Loaded>
  );
}

/** Its own fetch, after the record: one failure, one "try again". */
function Recorded() {
  const { t } = useI18n();
  const load = useJson("data/index.json", isIndex);
  return (
    <section className="recorded">
      <h2>{t("home.cases")}</h2>
      <Loaded load={load}>{(index) => <CaseLinks records={index.records} />}</Loaded>
    </section>
  );
}
