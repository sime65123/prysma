import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// En développement, les appels /api sont relayés vers Django : le navigateur
// ne voit qu'une seule origine, donc les cookies de session fonctionnent sans
// configuration CORS particulière.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      // changeOrigin réécrit l'en-tête Host vers celui de Django : sans cela,
      // un appel depuis un téléphone (Host = adresse du PC) serait refusé (400).
      "/api": { target: process.env.VITE_API_PROXY ?? "http://localhost:8000", changeOrigin: true },
    },
  },
});
