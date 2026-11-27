import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import fs from 'node:fs';

// In Docker container, proxy to 'backend:8000'. On host, proxy to '127.0.0.1:8000'.
const isDocker = fs.existsSync('/.dockerenv');
const backendTarget = isDocker ? 'http://backend:8000' : 'http://127.0.0.1:8000';

export default defineConfig({
  plugins: [react()],
  server: {
    host: '0.0.0.0',
    port: 3000,
    allowedHosts: true,
    proxy: {
      '/api': {
        target: backendTarget,
        changeOrigin: false,
        timeout: 300000,
        proxyTimeout: 300000,
        ws: true,
      },
      '/ws': {
        target: backendTarget,
        ws: true,
      },
    },
  },
});
