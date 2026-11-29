import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { defineConfig, devices } from "@playwright/test";

// End-to-end tests run the real FastAPI backend against a throwaway workspace.
const workspace = mkdtempSync(join(tmpdir(), "archie-e2e-"));
const backendPort = 8765;
const frontendPort = 5174;

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  reporter: "list",
  use: {
    baseURL: `http://127.0.0.1:${frontendPort}`,
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: `uv run --quiet uvicorn archie.api.app:create_app --factory --port ${backendPort}`,
      cwd: "../backend",
      url: `http://127.0.0.1:${backendPort}/projects`,
      // Never make paid LLM calls from automated tests, even if .env has a key.
      // Ignore the developer's .env entirely: no credentials, demo provider,
      // throwaway storage.
      env: {
        ARCHIE_LOAD_DOTENV: "0",
        ARCHIE_WORKSPACE: workspace,
        ARCHIE_BUILDS: join(workspace, ".builds"),
        ARCHIE_PROVIDER: "demo",
      },
      reuseExistingServer: false,
    },
    {
      command: `npx vite --host 127.0.0.1 --port ${frontendPort} --strictPort --bypass-lock`,
      url: `http://127.0.0.1:${frontendPort}`,
      env: { ARCHIE_BACKEND_URL: `http://127.0.0.1:${backendPort}` },
      reuseExistingServer: false,
    },
  ],
});
