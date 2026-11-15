import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const target = env.VITE_API_TARGET || "http://localhost:8000";
  return {
    plugins: [react()],
    server: {
      port: 5173,
      // Only these tunnel domains may reach the dev server besides localhost (DNS-rebinding protection stays on).
      allowedHosts: [".trycloudflare.com", ".ngrok-free.app", ".ngrok.app"],
      proxy: { "/api": target, "/health": target },
    },
  };
});
