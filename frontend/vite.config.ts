import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    // In development the React app runs on Vite's port (5173) and the FastAPI backend on 8000.
    // Forwarding /api keeps every request same-origin from the browser's point of view, so the
    // caseworker session cookie works exactly as it does in production.
    proxy: {
      '/api': 'http://localhost:8000',
    },
  },
  build: {
    // FastAPI serves this folder (see src/lintel/app/main.py). Bundled files go to dist/assets/,
    // which is the path main.py mounts.
    outDir: 'dist',
    assetsDir: 'assets',
  },
})
