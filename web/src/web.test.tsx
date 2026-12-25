import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { afterEach, beforeEach, describe, expect, it, vi as mock } from "vitest";
import { App } from "./App";
import { clock, WeightChart } from "./Canary";
import { CONTRACTS, rules } from "./contracts";
import { FailureCase, Failures, Reasons } from "./Evidence";
import { formatNumber, hasKey, I18nProvider, translate } from "./i18n";
import en from "./i18n/en.json";
import vi from "./i18n/vi.json";
import { domain, IntervalChart, ticks } from "./IntervalChart";
import { RateChart, Results } from "./Results";
import { MAX_BYTES, readFile } from "./try/readFile";
import { isCanary, isIndex, isRecord, isReport, type CanaryRecord, type ReplayRecord, type Report } from "./types";
import { VerdictBadge } from "./VerdictBadge";

const root = join(process.cwd(), "..");
const text = (path: string) => readFileSync(join(root, path), "utf-8");
const json = (name: string) => JSON.parse(text(`web/public/data/${name}.json`)) as unknown;
const index = json("index");
if (!isIndex(index)) throw new Error("bad index.json");
const records = index.records.map((r) => json(r.id) as ReplayRecord);
const show = (node: React.ReactNode, lang: "vi" | "en" = "vi") =>
  render(<I18nProvider initial={lang}>{node}</I18nProvider>);

beforeEach(() => {
  location.hash = "";
  mock.stubGlobal("scrollTo", () => {});
  mock.stubGlobal("fetch", async (url: string) => {
    const path = join(root, "web/public", url.replace("/llm-release-guard/", ""));
    return existsSync(path) ? new Response(readFileSync(path)) : new Response("", { status: 404 });
  });
});
afterEach(() => {
  cleanup();
  mock.unstubAllGlobals();
});

describe("untrusted text", () => {
  const evil = "<img src=x onerror=alert(1)>";
  it("shows markup in a model output as characters", () => {
    const { container } = show(<FailureCase failure={{ input: evil, expected: { a: [evil] }, stable: evil, candidate: evil }} />);
    expect(container.querySelector("img")).toBeNull();
    const blocks = [...container.querySelectorAll("pre")].map((p) => p.textContent);
    expect(blocks.filter((b) => b === evil)).toHaveLength(3);
    expect(blocks[1]).toBe(`{"a": ["${evil}"]}`);
  });
  it("makes bidirectional overrides and escapes visible", () => {
    const { container } = show(<FailureCase failure={{ input: "a\u202eb\x1b", expected: null, stable: "", candidate: "" }} />);
    expect(container.querySelector("pre")!.textContent).toBe("a\ufffdb\ufffd");
  });
  it("is never put in as HTML", () => {
    const files = readdirSync("src", { recursive: true, encoding: "utf-8" }).filter((f) => /\.tsx?$/.test(f));
    expect(files.length).toBeGreaterThan(10);
    for (const f of files.filter((f) => !f.includes(".test.")))
      expect(readFileSync(join("src", f), "utf-8"), f).not.toMatch(/dangerouslySetInnerHTML|innerHTML|insertAdjacentHTML|eval\(/);
  });
});

describe("languages", () => {
  it("have the same keys and placeholders", () => {
    expect(Object.keys(en).sort()).toEqual(Object.keys(vi).sort());
    const holes = (s: string) => [...new Set(s.match(/\{\w+\}/g))].sort();
    for (const key of Object.keys(vi)) if (hasKey(key)) expect(holes(en[key]), key).toEqual(holes(vi[key]));
  });
  it("explain every reason code of the records and of 00-shared.md", () => {
    const line = /^Mã lý do: (.+)$/m.exec(text("docs/superpowers/plans/phases/00-shared.md"))![1]!;
    const codes = [...line.matchAll(/`([^`]+)`/g)].map((m) => m[1]!);
    expect(codes).toHaveLength(15);
    for (const code of [...codes, ...records.flatMap((r) => r.verdict.reasons)])
      expect(hasKey(`reason.${code.split(":")[0]}`), code).toBe(true);
  });
  it("use the sentences of lrg.core.report", () => {
    const report = text("src/lrg/core/report.py");
    for (const d of ["PROMOTE", "HOLD", "ROLLBACK", "PAUSE"] as const)
      for (const lang of ["vi", "en"] as const) expect(report).toContain(`"${d}": "${translate(lang, `verdict.${d}`)}"`);
  });
  it("format numbers like lrg gate", () => {
    expect(formatNumber("vi", -0.11666, { sign: true })).toBe("−0,117");
    expect(formatNumber("en", 0.019, { sign: true })).toBe("+0.019");
    expect(formatNumber("en", -0.0001, { sign: true })).toBe("0.000");
  });
  it("show an unknown code as it is", () => {
    show(<Reasons codes={["brand_new:x"]} />);
    expect(screen.getByText("brand_new:x")).toBeTruthy();
  });
});

describe("data", () => {
  it("all eight records are readable and broken ones are refused", () => {
    expect(records).toHaveLength(8);
    for (const r of records) expect(isRecord(r), r.id).toBe(true);
    const r = records[0]!;
    for (const bad of [null, {}, [], { ...r, contract: "constructor" }, { ...r, verdict: { ...r.verdict, metrics: [{}] } }])
      expect(isRecord(bad)).toBe(false);
  });
  it("reads margin, alpha, min_samples and primary from the contract files", () => {
    expect(rules("massive-json")).toEqual({ margin: 0.05, alpha: 0.05, min_samples: 300, primary: ["intent", "slots_f1"] });
    expect(rules("qa-short")).toEqual({ margin: 0.1, alpha: 0.05, min_samples: 100, primary: ["f1"] });
    for (const name of Object.keys(CONTRACTS)) expect(rules(name).primary.length, name).toBeGreaterThan(0);
  });
});

describe("verdict", () => {
  it("never draws PROMOTE for a decision it does not know", () => {
    const { container } = show(<VerdictBadge decision="SHIP" large />);
    expect(container.querySelector("[data-decision=HOLD] rect")).toBeTruthy();
    expect(container.textContent).toContain("SHIP");
  });
});

describe("home", () => {
  it("claims no errors only because the record says so", () => {
    const { metrics } = records.find((r) => r.id === "massive-json-no-calendar")!.verdict;
    expect(metrics.find((m) => m.name === "no_error")).toMatchObject({ stable: 1, candidate: 1 });
  });
});

describe("chart", () => {
  it("makes control characters in a metric name visible", () => {
    const { container } = show(<IntervalChart metrics={[{ name: "a\u202eb", n: 1, stable: 1, candidate: 1, delta: 0, low: 0, high: 0 }]} />);
    expect(container.innerHTML).not.toContain("\u202e");
  });
  const metrics = records.find((r) => r.id === "massive-json-no-calendar")!.verdict.metrics;
  it("draws the margin across the main metrics only", () => {
    const { container } = show(<IntervalChart metrics={metrics} primary={["intent", "slots_f1"]} margin={0.05} />);
    const line = container.querySelector(".margin")!;
    const zero = container.querySelector(".zero")!;
    expect(container.querySelectorAll(".row")).toHaveLength(3);
    expect(Number(zero.getAttribute("y2")) - Number(line.getAttribute("y2"))).toBe(64); // the no_error row
    expect(container.textContent).toContain("mức cho phép −0,05");
  });
  it("shades the tolerance beside the main metrics only, and only with a margin", () => {
    const { container } = show(<IntervalChart metrics={metrics} primary={["intent", "slots_f1"]} margin={0.05} />);
    expect(container.querySelector(".tolerance")!.getAttribute("height")).toBe("128"); // two rows of 64 (640 px is narrow)
    cleanup();
    expect(show(<IntervalChart metrics={metrics} primary={["intent"]} />).container.querySelector(".tolerance")).toBeNull();
  });
  it("draws no margin without a contract margin", () => {
    const { container } = show(<IntervalChart metrics={metrics} />);
    expect(container.querySelector(".margin")).toBeNull();
  });
  it("has a finite scale with few round ticks", () => {
    const flat = { name: "a", n: 1, stable: 1, candidate: 1, delta: 0, low: 0, high: 0 };
    for (const [ms, margin] of [[[flat], null], [metrics, 0.05], [[{ ...flat, low: -1, delta: -1 }], 0.1]] as const) {
      const [low, high] = domain([...ms], margin);
      const { values } = ticks(low, high);
      expect(high).toBeGreaterThan(low);
      expect(values.length).toBeGreaterThanOrEqual(2);
      expect(values.length).toBeLessThanOrEqual(5);
    }
    expect(ticks(-0.16, 0.01)).toEqual({ values: [-0.15, -0.1, -0.05, 0].map((v) => expect.closeTo(v)), digits: 2 });
  });
});

describe("canary", () => {
  const record = json("canary") as CanaryRecord;
  const open = async () => {
    location.hash = "#/canary";
    const view = show(<App />);
    await screen.findByText("Bản giống hệt");
    return view.container.textContent!;
  };
  it("accepts the committed record only when it says the traffic is simulated", () => {
    expect(isCanary(record)).toBe(true);
    const step = { at_s: 1, kind: "constructor" };
    for (const bad of [null, { ...record, traffic: "real" }, { ...record, rollouts: [{ ...record.rollouts[0], steps: [step] }] }])
      expect(isCanary(bad)).toBe(false);
  });
  it("shows weights, scores, decisions and the conditions of the run", async () => {
    const page = await open();
    for (const part of [
      "Bản ghi ngày 2026-12-25, không chạy trực tiếp. Kaggle, 2x Tesla T4",
      "Traffic là mô phỏng",
      "Qwen3.5-0.8B-Q8_0.gguf",
      "1.515 request mô phỏng, 0 lỗi",
      "Bản mới nhận 50% traffic",
      "Mốc 3: đủ 900 cặp câu0,769 → 0,768",
      "Mốc 1: đủ 300 cặp câu0,777 → 0,1330,586 → 0,177ROLLBACK",
      "đều bằng bản cũ, trong 1,74 giây",
    ])
      expect(page).toContain(part);
  });
  it("draws the way back to 0% after a rollback, and has every look as text", () => {
    const end = 600;
    const bad = record.rollouts.find((r) => r.decision === "ROLLBACK")!;
    const { container } = show(<WeightChart steps={bad.steps} end={end} />);
    expect(container.querySelector("path")!.getAttribute("d")).toMatch(/V168$/); // the 0% line
    const [look, ...others] = screen.getAllByRole("img");
    expect(others).toEqual([]);
    expect(look!.getAttribute("tabindex")).toBe("0");
    expect(look!.getAttribute("aria-label")).toBe(
      "2:46, mốc 1, 300 cặp câu, bản mới nhận 10% traffic. intent: bản cũ 0,777, bản mới 0,133; slots_f1: bản cũ 0,586, bản mới 0,177. ROLLBACK",
    );
    fireEvent.focus(look!);
    expect(container.querySelector(".tooltip")!.textContent).toBe(look!.getAttribute("aria-label"));
    cleanup();
    const good = show(<WeightChart steps={record.rollouts[0]!.steps} end={end} />);
    expect(good.container.querySelector("path")!.getAttribute("d")).toMatch(/V28$/); // stays at 100%
  });
  it("writes times as minutes and seconds", () => {
    expect([0, 59.9, 60, 506.2].map(clock)).toEqual(["0:00", "0:59", "1:00", "8:26"]);
  });
});

describe("results", () => {
  // made-up numbers of tests/test_analyze.py; nothing under web/ or docs/ may hold them
  const fake = JSON.parse(text("tests/fakes/fake-results.json")) as Report;
  const publish = async (report: unknown, lang: "vi" | "en" = "vi") => {
    mock.stubGlobal("fetch", async () => new Response(JSON.stringify(report)));
    const { container } = show(<Results path="fake.json" />, lang);
    await waitFor(() => expect(container.querySelector("[aria-live]")).toBeNull());
    return container;
  };
  it("says that nothing is published, without any number, when there is no file", () => {
    const { container } = show(<Results path={null} />);
    expect(container.textContent).toContain("Chưa có kết quả nào được công bố.");
    expect(container.textContent).not.toMatch(/\d/);
    expect(container.querySelector("table")).toBeNull();
  });
  it("has a tab", async () => {
    location.hash = "#/results";
    show(<App />);
    expect((await screen.findByRole("heading", { level: 1 })).textContent).toBe("Kết quả thí nghiệm cổng kiểm định");
    expect(document.querySelector(".tabs [aria-current]")!.textContent).toBe("Kết quả");
  });
  it("never ships a fake file", () => {
    if (!existsSync(join(root, "docs/results.json"))) return;
    expect(text("docs/results.json")).not.toContain("FAKE");
    expect(isReport(JSON.parse(text("docs/results.json")))).toBe(true);
  });
  it("shows conditions, counts with intervals, and that the data is incomplete", async () => {
    expect(isReport(fake)).toBe(true);
    const page = (await publish(fake)).textContent!;
    for (const part of [
      "Chạy ngày 2000-01-01 trên Kaggle, 1x FAKE GPU, llama.cpp FAKE. Model của bản cũ: FAKE.gguf.",
      "mỗi bản 600 câu cho cổng và 1.000 câu cho nhãn",
      "Chưa đủ dữ liệu: ",
      "Cổng 3: điểm trung bình ngang cổng của repo. Bắt đúng 1/1 so với 1/1",
      "chỉ có 1 bản xấu, quá ít",
      "1/1 = 100% [21%; 100%]",
      "trung vị 0,20 giây",
      "không có traffic mô phỏng",
    ])
      expect(page).toContain(part);
    const row = screen.getAllByText("intent-hot")[0]!.closest("tr")!;
    expect(row.textContent).toContain("không chạy được");
  });
  it("charts each gate's k/n, and survives a rate with nothing to count", () => {
    const held = fake.counts["held-out"];
    const { container } = show(<RateChart counts={{ ...held, alive: { ...held.alive, bad: 0, caught: 0, caught_95: null } }} />);
    const [caught, blocked] = container.querySelectorAll(".rate-panel");
    const tally = (panel: Element) => [...panel.querySelectorAll(".rate")].map((r) => r.querySelector(".data")?.textContent);
    expect(tally(caught!)).toEqual([undefined, ...(["ops", "mean", "repo"] as const).map((g) => `${held[g].caught}/${held[g].bad}`)]);
    expect(caught!.textContent).toContain("không có bản nào");
    expect(tally(blocked!)).toEqual(
      (["alive", "ops", "mean", "repo"] as const).map((g) => `${held[g].false_block}/${held[g].false_block_n}`),
    );
  });
  it("puts a gate that beats ours first, and says when it is a pilot", async () => {
    const page = await publish({ ...fake, complete: true, run: { ...fake.run, pilot: true }, versus: { ...fake.versus, ops: "other" } }, "en");
    expect(page.querySelector(".reasons li")!.textContent).toContain("Gate 2: operations beats this repository's gate.");
    expect(page.textContent).toContain("This is a pilot run");
    expect(page.textContent).not.toContain("incomplete");
  });
  it("uses the count without identical releases when there are too many", async () => {
    const page = await publish({ ...fake, too_many_identical: true });
    expect(page.querySelector("table")!.textContent).toContain("không có bản nào"); // no good release is left
    expect(page.textContent).toContain("vượt mức đã đăng ký");
  });
  it("compares nothing without a labelled held-out release", async () => {
    const none = Object.fromEntries(
      Object.entries(fake.counts["held-out"]).map(([g, c]) => [g, { ...c, bad: 0, good: 0 }]),
    );
    const page = await publish({ ...fake, counts: { ...fake.counts, "held-out": none } });
    expect(page.textContent).toContain("chưa so được các cổng");
    expect(page.textContent).not.toContain("ngang cổng của repo");
  });
  it("shows names from the file as characters", async () => {
    const evil = "<img src=x onerror=alert(1)>\u202e";
    const page = await publish({ ...fake, releases: [{ ...fake.releases[0], name: evil, side: evil, drops: { [evil]: { drop: 1, low: 0, high: 2 } } }] });
    expect(page.querySelector("img")).toBeNull();
    expect(page.innerHTML).not.toContain("\u202e");
    expect(page.textContent).toContain("<img src=x");
  });
  it("refuses another shape and offers to try again", async () => {
    await publish({ ...fake, counts: {} });
    expect(screen.getByRole("alert")).toBeTruthy();
  });
});

describe("failures", () => {
  const props = (id: string) => {
    const r = records.find((x) => x.id === id)!;
    return { failures: r.failures, total: r.failures_total, decision: r.verdict.decision };
  };
  it("says how many of all rows are shown, and that a good release has some too", () => {
    const { container } = show(<Failures {...props("massive-json-good-reworded")} />);
    expect(container.textContent).toContain("Hiện 3 trên 38 câu");
    expect(container.textContent).toContain("Bản được phát hành vẫn kém hơn ở vài câu");
    expect(container.querySelectorAll(".failure")).toHaveLength(3);
    fireEvent.click(screen.getByRole("button"));
    expect(container.querySelectorAll(".failure")).toHaveLength(20);
    expect(container.textContent).toContain("Hiện 20 trên 38 câu");
  });
  it("names the licence when rows are withheld", () => {
    const { container } = show(<Failures {...props("summary-free-16-tokens")} withheld />);
    expect(container.textContent).toContain("88 câu, không hiện vì giấy phép");
    expect(container.textContent).not.toContain("Không có câu nào");
  });
});

describe("pages", () => {
  it("replay shows when, where, which models and how many rows", async () => {
    location.hash = "#/replay/massive-json-q2";
    const { container } = show(<App />);
    await waitFor(() => expect(container.textContent).toContain("Bản ghi ngày 2026-12-24, không chạy trực tiếp"));
    for (const part of ["2x Tesla T4", "600 câu", "Qwen3.5-0.8B-Q8_0.gguf", "Qwen3.5-0.8B-UD-Q2_K_XL.gguf", "CC BY 4.0"])
      expect(container.textContent).toContain(part);
  });
  it.each([
    ["massive-json-wrong-template-100", "trên 600 câu là ROLLBACK"],
    ["massive-json-good-reworded", "Lát qa/intent nằm hẳn dưới 0"],
    ["qa-short-no-context", "F1 của bản cũ chỉ 0,37"],
  ])("replay explains %s", async (id, sentence) => {
    location.hash = `#/replay/${id}`;
    const { container } = show(<App />);
    await waitFor(() => expect(container.textContent).toContain(sentence));
  });
  it("offers a way back from an unknown case", async () => {
    location.hash = "#/replay/../../secret";
    show(<App />);
    expect((await screen.findByText("Về danh sách tám ca")).getAttribute("href")).toBe("#/replay");
  });
  it.each(["broken JSON", '{"id": 1}'])("offers to try again when the data is %s", async (body) => {
    const good = fetch;
    mock.stubGlobal("fetch", async () => new Response(body));
    show(<App />);
    const retry = await screen.findByRole("button", { name: "Thử lại" });
    mock.stubGlobal("fetch", good);
    fireEvent.click(retry);
    expect((await screen.findByRole("heading", { level: 1 })).textContent).toBe("600 câu không lỗi. Vẫn bị chặn.");
  });
});

describe("uploaded files", () => {
  it("are checked against the limits first", async () => {
    const lines = (n: number) => new File(["{}\n".repeat(n)], "a.jsonl");
    expect(await readFile(lines(20_000))).toMatchObject({ lines: 20_000 });
    expect(await readFile(new File(["{}\r".repeat(20_001)], "a.jsonl"))).toMatchObject({ problem: "lines" });
    expect(await readFile(lines(20_001))).toMatchObject({ problem: "lines", lines: 20_001 });
    expect(await readFile(new File([new Uint8Array(MAX_BYTES + 1)], "b"))).toMatchObject({ problem: "big" });
    expect(await readFile(new File([new Uint8Array([0xff, 0xfe, 0x7b])], "c"))).toMatchObject({ problem: "read" });
  });
});
