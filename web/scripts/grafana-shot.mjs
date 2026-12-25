// CI only: a picture of the Grafana dashboard, labelled as data from a stand-in model.
// GRAFANA_PASSWORD=... node web/scripts/grafana-shot.mjs out.png
import { chromium } from "@playwright/test";

const url = "http://127.0.0.1:3000";
const auth = Buffer.from(`admin:${process.env.GRAFANA_PASSWORD}`).toString("base64");

for (let attempt = 0; ; attempt++) {
  const ok = await fetch(`${url}/api/health`).then((r) => r.ok, () => false);
  if (ok) break;
  if (attempt === 60) throw new Error("Grafana did not come up");
  await new Promise((resolve) => setTimeout(resolve, 2000));
}

const browser = await chromium.launch();
const page = await browser.newPage({
  viewport: { width: 1600, height: 1000 },
  extraHTTPHeaders: { Authorization: `Basic ${auth}` },
});
await page.goto(`${url}/d/lrg?kiosk&from=now-5m&to=now`, { waitUntil: "networkidle" });
await page.getByText("Canary weight").waitFor({ timeout: 60_000 });
await page.waitForTimeout(5000);
if (page.url().includes("/login")) throw new Error("Grafana asked for a login");
console.log(`panels without data: ${await page.getByText("No data", { exact: true }).count()}`);
await page.evaluate(() => {
  const label = document.createElement("div");
  label.textContent = "Dữ liệu từ model giả, traffic mô phỏng (data from a fake model, simulated traffic)";
  label.style.cssText =
    "position:fixed;bottom:0;left:0;right:0;z-index:100000;padding:12px;text-align:center;" +
    "font:bold 20px sans-serif;background:#ffd400;color:#000";
  document.body.appendChild(label);
});
await page.screenshot({ path: process.argv[2], fullPage: true });
await browser.close();
