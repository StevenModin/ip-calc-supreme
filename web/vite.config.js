import { defineConfig } from 'vite-plus';
import { viteSingleFile } from 'vite-plugin-singlefile';
import { compressSingleFile } from './scripts/single-file.mjs';

export default defineConfig({
  plugins: [viteSingleFile({ removeViteModuleLoader: true }), compressSingleFile()],
  build: {
    target: 'es2022',
    modulePreload: false,
    sourcemap: false,
  },
  server: { host: '127.0.0.1' },
  test: { include: ['tests/**/*.test.js'] },
  fmt: { singleQuote: true, printWidth: 100 },
  lint: { env: { browser: true, node: true }, ignorePatterns: ['dist/**'] },
});
