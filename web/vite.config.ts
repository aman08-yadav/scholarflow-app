import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    // A quick Cloudflare tunnel reaches this server under a random
    // *.trycloudflare.com host, which Vite would otherwise reject.
    allowedHosts: [".trycloudflare.com"],
    // The OCR service runs separately; proxying keeps development same-origin,
    // so browser CORS rules never mask a real API failure.
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
});
