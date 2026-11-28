/** Build both independent offline releases, clearing stale output on the first pass. */
import assert from 'node:assert/strict';
import { readdir } from 'node:fs/promises';
import { build } from 'vite-plus';
for (const mode of ['zh-CN', 'en']) await build({ mode, build: { emptyOutDir: mode === 'zh-CN' } });

assert.deepEqual((await readdir(new URL('../dist/', import.meta.url))).sort(), [
  'ip-calc.en.html',
  'ip-calc.zh-CN.html',
]);
