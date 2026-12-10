import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const apiTarget = process.env.FORSAT_API_PROXY || "http://127.0.0.1:58000";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": { target: apiTarget, changeOrigin: true },
      "/media": { target: apiTarget, changeOrigin: true },
    },
  },
});
