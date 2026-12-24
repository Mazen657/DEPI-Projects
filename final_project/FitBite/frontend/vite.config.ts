import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In dev, /api calls are forwarded to the FastAPI server (no CORS setup needed)
export default defineConfig({
  plugins: [react()],
  server: { proxy: {
    "/api": "http://127.0.0.1:8000",
    "/ml": { target: "http://127.0.0.1:8001", ws: true, rewrite: (p) => p.replace(/^\/ml/, "") },
  } },
});
