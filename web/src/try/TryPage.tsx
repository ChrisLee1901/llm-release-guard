import { useCallback, useEffect, useRef, useState } from "react";
import { CONTRACTS, type ContractName } from "../contracts";
import { Evidence, Failures } from "../Evidence";
import { useI18n, type Key } from "../i18n";
import { ErrorBox, printable } from "../ui";
import { asset } from "../useJson";
import { VerdictBadge } from "../VerdictBadge";
import type { Answer, Job, Message } from "./protocol";
import { readFile, type Loaded } from "./readFile";

const SAMPLES = {
  "good-reworded": "stable",
  "no-calendar": "stable",
  "wrong-template-100": "stable-100",
};
type Sample = keyof typeof SAMPLES;
type Side = "stable" | "candidate";
type Status = "loading" | "ready" | "running" | "done" | "load" | "crash";

const EXAMPLE = '{"id": "1", "input": "2 + 3 = ?", "expected": "5", "output": "5"}';

/** One worker at a time. `restart` replaces it after a failure; leaving the page ends it, even in mid-job. */
function useGate() {
  const [answer, setAnswer] = useState<Answer | null>(null);
  const wanted = useRef(false); // false once an input changed: the answer would belong to the old inputs
  const [status, setStatus] = useState<Status>("loading");
  const [life, setLife] = useState(0);
  const worker = useRef<Worker | null>(null);
  useEffect(() => {
    setStatus("loading");
    const w = new Worker(new URL("./gate.worker.ts", import.meta.url), { type: "module" });
    worker.current = w;
    w.onerror = () => setStatus("load");
    w.onmessage = ({ data }: MessageEvent<Message>) => {
      if (data.type === "ready") setStatus((s) => (s === "loading" ? "ready" : s));
      else if (data.type === "load-failed") setStatus("load");
      else if (data.type === "crash") setStatus("crash");
      else {
        setStatus(wanted.current ? "done" : "ready");
        if (wanted.current) setAnswer(JSON.parse(data.json) as Answer);
      }
    };
    return () => w.terminate();
  }, [life]);
  const clear = useCallback(() => {
    wanted.current = false;
    setAnswer(null);
    setStatus((s) => (s === "done" ? "ready" : s));
  }, []);
  const run = (job: Job) => {
    clear();
    wanted.current = true;
    setStatus("running");
    worker.current?.postMessage(job);
  };
  return { status, answer, clear, run, restart: () => setLife((n) => n + 1) };
}

function save(name: string, type: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export default function TryPage() {
  const { t, int, lang } = useI18n();
  const [preset, setPreset] = useState<ContractName>("massive-json");
  const [contract, setContract] = useState(CONTRACTS["massive-json"]);
  const [files, setFiles] = useState<Partial<Record<Side, Loaded>>>({});
  const [problem, setProblem] = useState<string | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const { status, answer, clear, run, restart } = useGate();

  useEffect(() => {
    // fetch the output font now (Latin and Vietnamese), so that showing a result needs no request
    void document.fonts?.load('1em "JetBrains Mono Variable"', "aăạ");
  }, []);
  useEffect(() => {
    if (answer) heading.current?.focus();
  }, [answer]);

  const choose = (name: ContractName) => {
    setPreset(name);
    setContract(CONTRACTS[name]);
    clear();
  };

  const take = useCallback(
    async (side: Side, file: File | undefined) => {
      if (!file) return;
      clear();
      const got = await readFile(file);
      const refused = "problem" in got;
      setProblem(refused ? t(`try.error.${got.problem}`, { name: printable(got.name), n: int(got.lines ?? 0) }) : null);
      setFiles((now) => ({ ...now, [side]: refused ? undefined : got }));
    },
    [t, int, clear],
  );

  const sample = async (name: Sample) => {
    choose("massive-json");
    try {
      const [stable, candidate] = await Promise.all(
        [SAMPLES[name], name].map(async (part) => {
          const r = await fetch(asset(`samples/${part}.jsonl`));
          if (!r.ok) throw new Error(`${part}: ${r.status}`);
          const got = await readFile(new File([await r.blob()], `${part}.jsonl`));
          if ("problem" in got) throw new Error(got.problem);
          return got;
        }),
      );
      setFiles({ stable, candidate });
      setProblem(null);
    } catch {
      setProblem(t("try.error.sample"));
    }
  };

  const { stable, candidate } = files;
  const busy = status === "running";
  const broken = status === "load" || status === "crash";
  return (
    <>
      <h1 tabIndex={-1}>{t("try.title")}</h1>
      <p>{t("try.lede")}</p>
      <div className="try">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (stable && candidate) run({ contract, stable: stable.text, candidate: candidate.text });
          }}
        >
          <label className="field">
            {t("try.contract")}
            <select value={preset} onChange={(e) => choose(e.target.value as ContractName)}>
              {(Object.keys(CONTRACTS) as ContractName[]).map((name) => (
                <option key={name} value={name}>
                  {t(`try.contract.${name}`)}
                </option>
              ))}
            </select>
          </label>
          <details>
            <summary>{t("try.contract.edit")}</summary>
            <label className="field">
              {t("try.contract.text")}
              <textarea
                rows={16}
                spellCheck={false}
                aria-describedby="contract-help"
                value={contract}
                onChange={(e) => {
                  setContract(e.target.value);
                  clear();
                }}
              />
            </label>
            <p className="small" id="contract-help">
              {t("try.contract.edit.help")}
            </p>
          </details>
          <fieldset>
            <legend>{t("try.samples")}</legend>
            <div className="actions">
              {(Object.keys(SAMPLES) as Sample[]).map((name) => (
                <button key={name} type="button" className="button" disabled={busy} onClick={() => sample(name)}>
                  {t(`try.sample.${name}`)}
                </button>
              ))}
            </div>
            <p className="small">{t("try.samples.text")}</p>
          </fieldset>
          <p>{t("try.private")}</p>
          <div className="drops">
            <Drop title={t("try.stable")} file={stable} onFile={(f) => take("stable", f)} />
            <Drop title={t("try.candidate")} file={candidate} onFile={(f) => take("candidate", f)} />
          </div>
          <details>
            <summary>{t("try.format")}</summary>
            <p className="small">{t("try.format.text")}</p>
            <pre tabIndex={0} role="group" aria-label={t("try.format")}>
              {EXAMPLE}
            </pre>
          </details>
          {problem && <ErrorBox>{problem}</ErrorBox>}
          <button
            type="submit"
            className="button button-main"
            aria-describedby="gate-status"
            disabled={!stable || !candidate || busy || broken}
          >
            {t("try.run")}
          </button>
          <p id="gate-status" className="small" aria-live="polite">
            {!broken && t(`try.status.${status}` as Key)} {(!stable || !candidate) && t("try.need")}
          </p>
          {broken && <ErrorBox retry={restart}>{t(`try.error.${status}`)}</ErrorBox>}
        </form>
        <section className="result" data-empty={!answer} data-busy={busy || status === "loading"}>
          <h2 ref={heading} tabIndex={-1}>
            {t("try.result")}
          </h2>
          {!answer && <p>{t("try.result.empty")}</p>}
          {answer?.ok === false && (
            <ErrorBox>
              {t(`try.where.${answer.where ?? "both"}`)}{" "}
              {answer.line !== null && t("try.where.line", { line: int(answer.line) })}
              <br />
              <span className="data" lang="vi">
                {printable(answer.error)}
              </span>
            </ErrorBox>
          )}
          {answer?.ok && (
            <>
              <VerdictBadge decision={answer.verdict.decision} large />
              <p>{t("try.result.for", { n: int(answer.verdict.n), contract: printable(answer.verdict.contract) })}</p>
              <div className="actions">
                <button
                  type="button"
                  className="button"
                  onClick={() =>
                    save("verdict.json", "application/json", `${JSON.stringify(answer.verdict, null, 2)}\n`)
                  }
                >
                  {t("try.download.json")}
                </button>
                <button
                  type="button"
                  className="button"
                  onClick={() => save("verdict.md", "text/markdown", answer.markdown[lang])}
                >
                  {t("try.download.md")}
                </button>
              </div>
              <Evidence verdict={answer.verdict} rules={answer.contract} />
              <Failures
                failures={answer.failures}
                total={answer.failures_total}
                decision={answer.verdict.decision}
              />
            </>
          )}
        </section>
      </div>
    </>
  );
}

function Drop({ title, file, onFile }: { title: string; file?: Loaded; onFile: (file: File | undefined) => void }) {
  const { t, int } = useI18n();
  const [over, setOver] = useState(false);
  return (
    <label
      className="drop"
      data-over={over}
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setOver(false);
        onFile(e.dataTransfer.files[0]);
      }}
    >
      <strong>{title}</strong>
      <span className={file ? "data" : "small"}>
        {file ? `${printable(file.name)}, ${t("try.lines", { n: int(file.lines) })}` : t("try.drop")}
      </span>
      <input
        type="file"
        accept=".jsonl,.json,.ndjson,.txt"
        onChange={(e) => {
          onFile(e.target.files?.[0]);
          e.target.value = ""; // the same file can be chosen again after a fix
        }}
      />
    </label>
  );
}
