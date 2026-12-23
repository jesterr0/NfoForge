import { svelte } from '@sveltejs/vite-plugin-svelte'
import tailwindcss from '@tailwindcss/vite'
import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vite'

// `npm run dev` serves the UI with hot reload and forwards the API to
// `nfoforge serve` on 8766, or on NFOFORGE_PORT when set. `npm run build`
// writes dist/, which `nfoforge serve` serves itself.
export default defineConfig({
  resolve: { alias: { $lib: fileURLToPath(new URL('./src/lib', import.meta.url)) } },
  plugins: [tailwindcss(), svelte()],
  server: {
    port: 5174,
    proxy: {
      '/api': { target: `http://127.0.0.1:${process.env.NFOFORGE_PORT || 8766}`, ws: true },
    },
  },
  build: { outDir: 'dist', emptyOutDir: true },
})
