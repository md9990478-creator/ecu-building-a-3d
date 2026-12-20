import { defineConfig } from 'vite';

// base './' so the build works from any sub-path (e.g. GitHub Pages)
export default defineConfig({
  base: './',
  server: { host: '127.0.0.1', port: 5199, strictPort: true },
  preview: { host: '127.0.0.1', port: 5198, strictPort: true },
});
