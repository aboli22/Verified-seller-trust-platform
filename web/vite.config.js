import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// توسعه: همه درخواست‌های /api به بک‌اند محلی می‌رود (هم‌مبدأ؛ کوکی refresh و بررسی Origin بدون CORS کار می‌کند).
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: false } } },
  build: { sourcemap: false },
});
