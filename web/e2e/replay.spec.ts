import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const ROUTES = ["#/", "#/replay", "#/replay/massive-json-wrong-template-100", "#/replay/summary-free-16-tokens", "#/canary", "#/results", "#/try"];

async function open(page: Page, route: string) {
  await page.goto(route);
  await expect(page.locator("h1")).toBeVisible();
  if (route.startsWith("#/replay")) await expect(page.locator(".case .chart").first()).toBeVisible();
  if (route === "#/canary") await expect(page.locator(".rollout")).toHaveCount(2);
  await page.evaluate(() => document.fonts.ready);
}

const overflow = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

for (const route of ROUTES) {
  test(`${route}: no sideways scroll, no serious axe finding in either theme`, async ({ page }) => {
    for (const colorScheme of ["light", "dark"] as const) {
      await page.emulateMedia({ colorScheme });
      await open(page, route);
      // open every <details>, so that hidden parts are checked too
      await page.locator("details").evaluateAll((all) => all.forEach((d) => ((d as HTMLDetailsElement).open = true)));
      expect(await overflow(page)).toBe(0);
      const { violations } = await new AxeBuilder({ page }).analyze();
      expect(violations.map((v) => `${v.impact} ${v.id}: ${v.nodes[0]?.html}`)).toEqual([]);
    }
  });
}

test("fits 320 px in both languages", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 });
  for (const route of ROUTES) {
    await open(page, route);
    expect(await overflow(page), route).toBe(0);
    await page.locator(".toggles button").first().click();
    expect(await overflow(page), route).toBe(0);
  }
});

test("home shows the real case; a reload keeps the page; nothing comes from another host", async ({ page, baseURL }) => {
  const hosts = new Set<string>();
  page.on("request", (r) => hosts.add(new URL(r.url()).origin));
  const problems: string[] = [];
  page.on("console", (m) => m.type() === "error" && problems.push(m.text()));
  page.on("pageerror", (e) => problems.push(String(e)));
  await open(page, "#/");
  await expect(page.locator("h1")).toHaveText("600 câu không lỗi. Vẫn bị chặn.");
  await expect(page.locator("main")).toContainText("82%");
  await expect(page.locator(".hero .verdict-word")).toHaveText("ROLLBACK");
  await open(page, "#/replay/massive-json-q2");
  await page.reload();
  await expect(page.locator(".case h2")).toHaveText("Nén còn 2 bit");
  expect([...hosts]).toEqual([new URL(baseURL!).origin]);
  expect(problems).toEqual([]);
});

test("keyboard: skip link, tabs, case, chart row with details, theme and language", async ({ page, viewport }) => {
  await open(page, "#/");
  const tabTo = async (selector: string) => {
    for (let i = 0; i < 40; i++) {
      await page.keyboard.press("Tab");
      if (await page.evaluate((s) => document.activeElement?.matches(s), selector)) return;
    }
    throw new Error(`Tab never reached ${selector}`);
  };
  await tabTo(".skip");
  await expect(page.locator(".skip")).toBeInViewport();
  await page.keyboard.press("Enter");
  await expect(page.locator("main")).toBeFocused();
  await page.reload();
  await tabTo('.tabs a[href="#/replay"]');
  await page.keyboard.press("Enter");
  await expect(page.locator("h1")).toBeFocused();
  await expect(page.locator(".case h2")).toBeVisible();
  if (viewport!.width >= 1024) {
    await tabTo('.case-list a[href="#/replay/massive-json-q2"]');
    await page.keyboard.press("Enter");
    await expect(page.locator(".case h2")).toBeFocused();
  } else {
    await tabTo("select");
    await page.keyboard.type("N");
    await expect(page.locator("select")).toBeFocused();
  }
  await expect(page.locator(".case h2")).toHaveText("Nén còn 2 bit");
  await tabTo(".row");
  await expect(page.locator(".tooltip")).toContainText("n = 600");
  await page.keyboard.press("Escape");
  await expect(page.locator(".tooltip")).toHaveCount(0);

  await page.reload();
  await tabTo(".toggles button");
  await page.keyboard.press("Enter");
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(page.locator("h1")).toHaveText("Eight recorded releases");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
});

test("reduced motion switches every transition off", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await open(page, "#/replay");
  const moving = await page.evaluate(
    () => [...document.querySelectorAll("*")].filter((e) => getComputedStyle(e).transitionDuration !== "0s").length,
  );
  expect(moving).toBe(0);
  expect(await page.evaluate(() => document.getAnimations().length)).toBe(0);
});
