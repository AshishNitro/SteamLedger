import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";
import { mockApi } from "./mock/plugin.ts";

export default defineConfig(({ mode }) => ({
  plugins: [react(), mode === "mock" && mockApi()],
  // The content policy in nginx.conf blocks data: URLs for fonts.
  // ECharts loads only on screens with charts and is larger than the default warning limit.
  build: { assetsInlineLimit: 0, chunkSizeWarningLimit: 650 },
  test: {
    // Each worker starts the whole app. With one worker per core, a busy computer makes the first tests time out.
    maxWorkers: 4,
    projects: [
      { extends: true, test: { name: "logic", include: ["src/**/*.test.ts"] } },
      {
        extends: true,
        test: { name: "screens", include: ["tests/**/*.test.tsx"], environment: "jsdom", setupFiles: ["tests/setup.ts"] },
      },
    ],
  },
  server: {
    // The API accepts writes only from the origins in ALLOWED_ORIGINS. Its default is this port.
    port: 8090,
    strictPort: true,
    proxy: mode === "mock" ? undefined : { "/api": process.env.API_URL ?? "http://localhost:8000" },
  },
}));
