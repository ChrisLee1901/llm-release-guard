import { defineConfig } from "@playwright/test";

const url = "http://127.0.0.1:4173/llm-release-guard/";
export default defineConfig({
  testDir: "e2e",
  workers: 1,
  timeout: 60_000,
  forbidOnly: !!process.env.CI,
  use: { baseURL: url, locale: "vi-VN", browserName: "chromium", trace: "retain-on-failure" },
  projects: [
    { name: "390px", use: { viewport: { width: 390, height: 844 }, hasTouch: true } },
    { name: "1440px", use: { viewport: { width: 1440, height: 900 } } },
  ],
  webServer: { command: "pnpm exec vite preview --host 127.0.0.1 --port 4173 --strictPort", url },
});
