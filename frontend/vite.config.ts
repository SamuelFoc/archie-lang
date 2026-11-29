/// <reference types="vitest/config" />
import { fileURLToPath } from "node:url";

import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

// Settings live in the repository-root .env shared with the backend. Only
// ARCHIE_* variables are read here; shell variables take precedence.
const repoRoot = fileURLToPath(new URL("..", import.meta.url));

export default defineConfig(({ mode }) => {
  const env = { ...loadEnv(mode, repoRoot, "ARCHIE_"), ...process.env };
  const backend = env.ARCHIE_BACKEND_URL || "http://127.0.0.1:8000";
  return {
    plugins: [react()],
    // Nothing from .env is exposed to browser code.
    envDir: repoRoot,
    envPrefix: "ARCHIE_PUBLIC_",
    server: {
      // The browser talks to /api; Vite forwards it to FastAPI (no CORS needed).
      proxy: {
        "/api": {
          target: backend,
          rewrite: (path) => path.replace(/^\/api/, ""),
        },
      },
    },
    test: {
      environment: "jsdom",
      setupFiles: ["./src/test-setup.ts"],
      include: ["src/**/*.test.{ts,tsx}"],
    },
  };
});
