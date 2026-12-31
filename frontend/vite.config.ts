import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// base './' => built assets use relative paths, so frontend/dist can be
// served from any mount point (e.g. FastAPI StaticFiles at /app/, a plain
// static file server, or file hosting) without rebuilding. See README.md.
export default defineConfig({
  plugins: [react()],
  base: './',
  server: {
    port: 5173,
    proxy: {
      '/api': 'http://127.0.0.1:8000',
      '/health': 'http://127.0.0.1:8000',
    },
  },
  preview: {
    port: 4173,
    proxy: {
      '/api': 'http://127.0.0.1:8000',
      '/health': 'http://127.0.0.1:8000',
    },
  },
});
