import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // Saat `npm run dev`, /api diteruskan ke aplikasi yang jalan di Docker Compose.
  server: { proxy: { "/api": "http://localhost:8080" } },
});
