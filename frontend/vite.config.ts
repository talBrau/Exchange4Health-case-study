/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// API_PROXY: another backend, e.g. http://localhost:8100 (default 8000).
declare const process: { env: Record<string, string | undefined> };

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { "/api": process.env.API_PROXY ?? "http://localhost:8000" },
    // The sample data reads the payer documents straight from ../data.
    fs: { allow: [".."] },
  },
  test: { environment: "jsdom", setupFiles: ["src/test-setup.ts"] },
});
