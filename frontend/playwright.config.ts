import { defineConfig, devices } from "@playwright/test";

const apiUrl = process.env.VITE_API_URL || "http://127.0.0.1:8000/api";
const apiOrigin = apiUrl.replace(/\/api\/?$/, "");
const python = process.env.ROSTER_PYTHON || "python";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  workers: process.env.CI ? 1 : undefined,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? "github" : "list",
  use: {
    baseURL: "http://127.0.0.1:5173",
    trace: "retain-on-failure",
    ...devices["Desktop Chrome"],
  },
  webServer: [
    {
      command: `"${python}" -m uvicorn app.main:app --host 127.0.0.1 --port 8000`,
      cwd: "../backend",
      url: `${apiOrigin}/health`,
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
      env: {
        DATABASE_URL: process.env.DATABASE_URL || "postgresql+psycopg://roster:roster@localhost:5432/smart_roster",
        AUTH_MODE: process.env.AUTH_MODE || "local",
        LOCAL_AUTH_SECRET: process.env.LOCAL_AUTH_SECRET || "local-playwright-secret-change-this-value",
        FRONTEND_ORIGINS: process.env.FRONTEND_ORIGINS || "http://127.0.0.1:5173",
      },
    },
    {
      command: "npm run dev -- --host 127.0.0.1",
      url: "http://127.0.0.1:5173",
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
      env: { VITE_API_URL: apiUrl },
    },
  ],
});
