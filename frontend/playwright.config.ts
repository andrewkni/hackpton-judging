import { randomUUID } from "node:crypto";
import { defineConfig, devices } from "@playwright/test";

const baseURL = "http://127.0.0.1:3100";
const api = "http://127.0.0.1:8100";
process.env.E2E_PASSWORD ??= randomUUID();

export default defineConfig({
  testDir: "./e2e",
  forbidOnly: !!process.env.CI,
  workers: 1,
  expect: { toHaveScreenshot: { pathTemplate: "{testDir}/screenshots/{projectName}/{testFilePath}/{arg}{ext}" } },
  timeout: 60_000,
  reporter: [["list"], ["html", { open: "never" }]],
  use: { baseURL, screenshot: "only-on-failure", trace: "retain-on-failure" },
  projects: [
    { name: "chromium", use: devices["Desktop Chrome"] },
    { name: "mobile-webkit", use: devices["iPhone 15"], testIgnore: "**/sync.spec.ts" },
  ],
  webServer: [
    {
      command: "python -m e2e_server",
      cwd: "../backend",
      url: api + "/health",
      env: { E2E_PASSWORD: process.env.E2E_PASSWORD },
      gracefulShutdown: { signal: "SIGINT", timeout: 15000 },
    },
    {
      command: process.env.CI ? "next start -H 127.0.0.1 -p 3100" : "next dev --webpack -H 127.0.0.1 -p 3100",
      url: baseURL,
      env: { API_ORIGIN: api },
      timeout: 120000,
    },
  ],
});
