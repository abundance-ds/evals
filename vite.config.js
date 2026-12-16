import { defineConfig } from 'vite';
import vue from '@vitejs/plugin-vue';
export default defineConfig({
  root: 'web',
  plugins: [vue()],
  build: { outDir: '../harbor_dash/static', emptyOutDir: true, license: { fileName: 'third-party.txt' } },
});
