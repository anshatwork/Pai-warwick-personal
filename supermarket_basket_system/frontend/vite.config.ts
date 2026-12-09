import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The FastAPI backend runs on :8000; proxy /api so the browser sees one origin.
// 127.0.0.1, not localhost: Node resolves localhost to ::1 but uvicorn listens on IPv4.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
});
