import { defineConfig } from "@playwright/test";

const frontendUrl = "http://127.0.0.1:4173";
const backendUrl = "http://127.0.0.1:8001";

export default defineConfig({
  testDir: "e2e",
  forbidOnly: Boolean(process.env.CI),
  use: {
    baseURL: frontendUrl,
    browserName: "chromium",
  },
  webServer: [
    {
      command:
        "uv run --locked uvicorn kowr_api.main:app --host 127.0.0.1 --port 8001",
      cwd: "../backend",
      url: `${backendUrl}/api/health`,
    },
    {
      command: "pnpm dev --port 4173 --strictPort",
      env: { KOWR_API_URL: backendUrl },
      url: frontendUrl,
    },
  ],
});
