import { svelte } from '@sveltejs/vite-plugin-svelte';
import { defineConfig } from 'vite';

export default defineConfig({
  plugins: [svelte()],
  build: {
    outDir: 'build',
    // the server doesn't allow data: addresses
    assetsInlineLimit: 0,
    modulePreload: { polyfill: false },
    // WebKitGTK of Ubuntu 22.04, WebView2 is always newer than that
    target: 'safari16.4',
  },
});
