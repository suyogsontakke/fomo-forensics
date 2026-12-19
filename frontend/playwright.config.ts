import { defineConfig } from "@playwright/test";
export default defineConfig({
  testMatch: "**/*.spec.ts",
  workers: 1,
  use: {
    baseURL: "http://127.0.0.1:8799",
    launchOptions: process.env.BROWSER_PATH
      ? { executablePath: process.env.BROWSER_PATH }
      : { channel: "msedge" },
  },
  webServer: {
    command: "node serve.mjs",
    url: "http://127.0.0.1:8799/health",
    reuseExistingServer: false,
  },
});
