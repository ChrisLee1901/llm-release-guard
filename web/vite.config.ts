import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// The page loads from and connects to this site only. A <meta> policy does not reach the gate worker, which loads
// only our own files and runs no user code (family "custom" is refused).
const CSP = [
  "default-src 'none'",
  "script-src 'self'",
  "worker-src 'self'",
  "connect-src 'self'",
  "style-src 'self'",
  "font-src 'self'",
  "img-src 'self'",
  "base-uri 'none'",
  "form-action 'none'",
].join("; ");

export default defineConfig({
  base: "/llm-release-guard/",
  plugins: [
    react(),
    {
      name: "csp",
      apply: "build",
      transformIndexHtml: () => [
        { tag: "meta", attrs: { "http-equiv": "Content-Security-Policy", content: CSP }, injectTo: "head-prepend" },
      ],
    },
  ],
  build: { assetsInlineLimit: 0 },
  worker: { format: "es" },
  server: { fs: { allow: [".."] } }, // contracts/*.toml are read from the repo root
  test: { environment: "jsdom", include: ["src/**/*.test.{ts,tsx}"] },
});
