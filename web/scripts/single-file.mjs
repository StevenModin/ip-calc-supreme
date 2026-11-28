/** Compress and validate the inlined release after vite-plugin-singlefile; used by Vite+ builds. */
import { minify } from 'html-minifier-terser';
import { Script } from 'node:vm';
import { readFile } from 'node:fs/promises';

export function compressSingleFile(locale = 'zh-CN') {
  return {
    name: 'compress-offline-html',
    apply: 'build',
    enforce: 'post',
    generateBundle: {
      order: 'post',
      async handler(_options, bundle) {
        const files = Object.keys(bundle);
        if (files.length !== 1 || !files[0].endsWith('.html')) {
          throw Error(`Expected one inlined HTML, received: ${files.join(', ')}`);
        }
        const page = bundle[files[0]];
        let html = String(page.source);
        const scripts = [...html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script\s*>/gi)];
        if (scripts.length !== 1 || /\bsrc\s*=/i.test(scripts[0][1]) || /<link\b/i.test(html)) {
          throw Error('Offline release must have one inline script and no linked resources');
        }
        // No runtime module loading is needed. A classic inline script also works directly under file://.
        new Script(scripts[0][2]);
        html = html.replace(/<script\b[^>]*>/i, '<script>');
        html = await minify(html, {
          collapseWhitespace: true,
          conservativeCollapse: true,
          removeComments: true,
          // Default attributes can still be required by CSS, e.g. input[type="text"].
          removeRedundantAttributes: false,
          minifyCSS: { level: 2 },
          minifyJS: {
            ecma: 2022,
            compress: { passes: 3 },
            mangle: true,
            format: { comments: false, ascii_only: false, inline_script: true },
          },
        });
        const script = html.match(/<script\b[^>]*>([\s\S]*?)<\/script\s*>/i);
        new Script(script[1]);
        // Keep the full license in each standalone release, after comment stripping.
        const license = await readFile(new URL('../../LICENSE', import.meta.url), 'utf8');
        const notice = await readFile(new URL('../../NOTICE', import.meta.url), 'utf8');
        html = html.replace(
          /<!doctype html>/i,
          (doctype) => `${doctype}\n<!--\n${notice.trim()}\n\n${license.trim()}\n-->`,
        );
        page.source = html;
        const filename = `ip-calc.${locale}.html`;
        page.fileName = filename;
        delete bundle[files[0]];
        this.emitFile({ type: 'asset', fileName: filename, source: html });
      },
    },
  };
}
