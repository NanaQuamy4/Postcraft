import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Built files go to web/dist, which the Python server serves.
// `npm run dev` proxies API calls to a running Postcraft (python main.py).
export default defineConfig({
  plugins: [react()],
  build: {
    outDir: "../web/dist",
    emptyOutDir: true,
  },
  server: {
    port: 5173,
    proxy: {
      "/api": "http://127.0.0.1:8765",
    },
  },
});
