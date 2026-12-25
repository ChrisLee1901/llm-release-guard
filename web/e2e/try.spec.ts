import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const root = join(process.cwd(), "..");
const SAMPLES = [
  ["stable", "good-reworded", "Viết lại prompt, 600 câu", "PROMOTE"],
  ["stable", "no-calendar", "Schema mất nhóm lịch, 600 câu", "ROLLBACK"],
  ["stable-100", "wrong-template-100", "Sai chat template, 100 câu", "HOLD"],
] as const;

async function open(page: Page) {
  await page.goto("#/try");
  await expect(page.getByText("Python đã sẵn sàng.")).toBeVisible({ timeout: 45_000 });
}
const file = (name: string, text: string) => ({ name, mimeType: "text/plain", buffer: Buffer.from(text) });
const upload = async (page: Page, stable: string, candidate: string) => {
  await page.locator("input[type=file]").nth(0).setInputFiles(file("a.jsonl", stable));
  await page.locator("input[type=file]").nth(1).setInputFiles(file("b.jsonl", candidate));
};
const gate = (page: Page) => page.getByRole("button", { name: "Kiểm định" });

async function download(page: Page, name: string) {
  const [got] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name }).click()]);
  return readFileSync(await got.path(), "utf-8");
}

/** The same two files through the command line. */
function lrg(stable: string, candidate: string, out: string) {
  const at = (name: string) => join(root, "web/public/samples", `${name}.jsonl`);
  const contract = join(root, "contracts/massive-json.toml");
  const args = ["--contract", contract, "--stable", at(stable), "--candidate", at(candidate), "--json", out];
  const run = spawnSync("uv", ["run", "lrg", "gate", ...args], { cwd: root, encoding: "utf-8" });
  return { markdown: run.stdout, verdict: JSON.parse(readFileSync(out, "utf-8")) as unknown };
}

test("samples give the verdict of lrg gate, offline, and both reports can be saved", async ({ page, context }, info) => {
  await open(page);
  for (const [stable, candidate, button, decision] of SAMPLES) {
    await page.getByRole("button", { name: button }).click();
    await expect(page.locator(".drop").nth(1)).toContainText(`${candidate}.jsonl`);
    await context.setOffline(true);
    const requests: string[] = [];
    const note = (r: { url(): string }) => requests.push(r.url());
    context.on("request", note);
    await gate(page).click();
    await expect(page.locator(".result .verdict-word")).toHaveText(decision);
    await expect(page.getByRole("heading", { name: "Kết quả", exact: true })).toBeFocused();
    const want = lrg(stable, candidate, info.outputPath(`${candidate}.json`));
    expect(JSON.parse(await download(page, "Tải JSON"))).toEqual(want.verdict);
    expect(await download(page, "Tải Markdown")).toBe(want.markdown.replaceAll("\r\n", "\n"));
    context.off("request", note);
    expect(requests.filter((url) => !url.startsWith("blob:"))).toEqual([]);
    await context.setOffline(false);
    expect((await new AxeBuilder({ page }).analyze()).violations.map((v) => v.id)).toEqual([]);
  }
});

test("a broken line is named by its number, then the fixed file works", async ({ page }) => {
  const row = '{"id": "a", "input": "x", "expected": "1", "output": "<img src=x onerror=alert(1)>"}\n';
  await open(page);
  await page.locator("select").selectOption("qa-short");
  await upload(page, row, `${row}{"id": \n`);
  await gate(page).click();
  await expect(page.getByRole("alert")).toContainText("File bản mới có dòng hỏng. Sửa dòng 2 rồi thử lại.");
  expect((await new AxeBuilder({ page }).analyze()).violations.map((v) => v.id)).toEqual([]);
  await upload(page, row.replace("<img src=x onerror=alert(1)>", "1"), row);
  await gate(page).click();
  await expect(page.locator(".result .verdict-word")).toHaveText("HOLD");
  await expect(page.locator(".result pre").last()).toHaveText("<img src=x onerror=alert(1)>");
  await expect(page.locator(".result img")).toHaveCount(0);
});

test("changing an input during a run drops the answer of the old inputs", async ({ page }) => {
  await open(page);
  await page.getByRole("button", { name: SAMPLES[0][2] }).click();
  await expect(page.locator(".drop").nth(1)).toContainText("good-reworded.jsonl");
  // both events in one task, so the answer cannot arrive in between
  await page.evaluate(() => {
    document.querySelector("form")!.requestSubmit();
    const select = document.querySelector("select")!;
    select.value = "qa-short";
    select.dispatchEvent(new Event("change", { bubbles: true }));
  });
  await expect(gate(page)).toBeEnabled();
  await expect(page.getByText("Kết luận sẽ hiện ở đây.")).toBeVisible();
});

test("a custom scorer and an oversized file are refused", async ({ page }) => {
  await open(page);
  await page.getByText("Xem và sửa contract").click();
  await page
    .getByLabel("Nội dung contract (TOML)")
    .fill('name = "c"\nfamily = "custom"\nprimary = ["x"]\n[options]\nfunction = "a.py:f"\n');
  await upload(page, "{}\n", "{}\n");
  await gate(page).click();
  await expect(page.getByRole("alert")).toContainText('family = "custom" chỉ chạy qua CLI');
  await upload(page, "{}\n", "{}\n".repeat(20_001));
  await expect(page.getByRole("alert").first()).toContainText("b.jsonl có 20.001 dòng");
  await expect(gate(page)).toBeDisabled();
});

test("Python that cannot be loaded gives a message and a way to try again", async ({ page }) => {
  await page.route("**/py/lrg.whl", (r) => r.abort());
  await page.goto("#/try");
  await expect(page.getByRole("alert")).toContainText("Không tải được Python", { timeout: 45_000 });
  await page.unroute("**/py/lrg.whl");
  await page.getByRole("button", { name: "Thử lại" }).click();
  await expect(page.getByText("Python đã sẵn sàng.")).toBeVisible({ timeout: 45_000 });
});
