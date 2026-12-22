import { defineConfig } from 'vite';
export default defineConfig({
  base: './', cacheDir: process.env.VITE_CACHE || 'node_modules/.vite',
  build: { target: 'es2022', cssMinify: false, // the minifier folds translate into transform and breaks centring
    chunkSizeWarningLimit: 1500 },
  server: { watch: { ignored: ['**/blender/**', '**/docs/**'] } },
});
