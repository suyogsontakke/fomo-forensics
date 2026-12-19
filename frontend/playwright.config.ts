import { defineConfig } from "@playwright/test";

// Uses the locally installed Microsoft Edge (no browser download). Serves the production build from an isolated
// FOMO instance (temporary database and keys) on 127.0.0.1:8799. Run `npm run build` first.
const python = process.platform === "win32" ? "..\\.venv\\Scripts\\python.exe" : "../.venv/bin/python";

export default defineConfig({
  testDir: "./e2e",
  timeout: 90_000,
  fullyParallel: false,
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL: "http://127.0.0.1:8799",
    channel: process.env.PW_CHANNEL ?? "msedge",
    viewport: { width: 1366, height: 768 },
    trace: "off",
  },
  webServer: {
    command: `${python} e2e/serve.py`,
    url: "http://127.0.0.1:8799/health",
    reuseExistingServer: false,
    timeout: 60_000,
  },
});
