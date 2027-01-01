import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  use: {
    baseURL: "http://127.0.0.1:8137",
    channel: process.env.CI ? "chromium" : "chrome",
    viewport: { width: 1280, height: 850 },
  },
  webServer: {
    command:
      "cd .. && export DATA_DIR=data/browser LIVE=0 MAC_SPEECH=0 && .venv/bin/python -m backend.news --refresh && .venv/bin/python -m uvicorn backend.app:app --port 8137 --no-access-log",
    url: "http://127.0.0.1:8137/api/v1/health",
  },
});
