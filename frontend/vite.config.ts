/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { "/api": "http://localhost:8000" },
    // The sample data reads the payer documents straight from ../data.
    fs: { allow: [".."] },
  },
  test: { environment: "jsdom" },
});
