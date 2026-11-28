import { JSDOM } from 'jsdom';
import english from './src/locales/en.js';
import { localizeDocument } from './src/i18n.js';
import { defineConfig } from 'vite-plus';
import { viteSingleFile } from 'vite-plugin-singlefile';
import { compressSingleFile } from './scripts/single-file.mjs';

export default defineConfig(({ mode }) => ({
  plugins: [
    {
      name: 'release-language',
      enforce: 'pre',
      resolveId(source, importer) {
        if (mode === 'en' && source === './locales/zh-CN.js' && importer?.endsWith('/src/i18n.js'))
          return new URL('./src/locales/en.js', import.meta.url).pathname.replace(
            /^\/(?:([A-Za-z]:))/,
            '$1',
          );
      },
      transformIndexHtml(html) {
        if (mode !== 'en') return html;
        const dom = new JSDOM(html);
        localizeDocument(dom.window.document, english);
        const translated = dom.serialize();
        dom.window.close();
        return translated;
      },
    },
    viteSingleFile({ removeViteModuleLoader: true }),
    compressSingleFile(mode === 'en' ? 'en' : 'zh-CN'),
  ],
  build: {
    target: 'es2022',
    modulePreload: false,
    sourcemap: false,
  },
  server: { host: '127.0.0.1' },
  test: { include: ['tests/**/*.test.js'] },
  fmt: { singleQuote: true, printWidth: 100 },
  lint: { env: { browser: true, node: true }, ignorePatterns: ['dist/**'] },
}));
