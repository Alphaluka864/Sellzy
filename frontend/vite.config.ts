import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

// In dev the browser talks to Vite (5173); /api is forwarded to the FastAPI backend, so there is no CORS to configure.
export default defineConfig({
  plugins: [react()],
  resolve: { alias: { "@": "/src" } },
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
  build: { sourcemap: false, target: "es2020" },
  test: { environment: "jsdom", environmentOptions: { jsdom: { url: "http://localhost:5173" } }, include: ["src/__tests__/**/*.test.{ts,tsx}"] },
});
