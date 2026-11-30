import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Recommendica Desktop's page: the Write editor without the website around it.
// Built separately (npm run build:desktop) into dist-desktop/, which the Python
// shell serves on 127.0.0.1, so the website's dist/ and index.html are untouched.
export default defineConfig({
  plugins: [react()],
  publicDir: 'desktop-public',
  build: {
    outDir: 'dist-desktop',
    emptyOutDir: true,
    rollupOptions: {
      // Relative to the project root, where this config lives.
      input: { desktop: 'desktop.html' },
    },
  },
})
