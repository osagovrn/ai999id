import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// © 2026 AI-ИД. Все права защищены.
// Копирование кода, дизайна и материалов без письменного разрешения правообладателя запрещено.
const COPYRIGHT = '© 2026 AI-ИД. Все права защищены. Копирование кода, дизайна и материалов без письменного разрешения правообладателя запрещено.';

export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    proxy: { '/api': 'http://127.0.0.1:8787' },
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    sourcemap: false, // карты исходников не публикуются
    reportCompressedSize: false,
  },
});

// Баннер об авторских правах в JS/CSS добавляет postbuild-скрипт
// scripts/harden-build.mjs (Vite 8/Rolldown не применяет rollupOptions.output.banner).
void COPYRIGHT;
