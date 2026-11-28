import assert from 'node:assert/strict';
import { readFile, readdir } from 'node:fs/promises';
import { test } from 'vite-plus/test';
import { JSDOM } from 'jsdom';
import english from '../src/locales/en.js';
import { FIELDS } from '../src/ip.js';

test('English catalog covers static HTML, display fields and translated JS messages', async () => {
  const keys = new Set(FIELDS);
  const dom = new JSDOM(await readFile(new URL('../index.html', import.meta.url), 'utf8'));
  const doc = dom.window.document;
  const walker = doc.createTreeWalker(doc, 4);
  while (walker.nextNode()) keys.add(walker.currentNode.textContent.trim().replace(/\s+/g, ' '));
  for (const el of doc.querySelectorAll('*'))
    for (const attr of ['title', 'aria-label', 'placeholder'])
      keys.add(el.getAttribute(attr) || '');
  dom.window.close();
  for (const file of await readdir(new URL('../src/', import.meta.url))) {
    if (!file.endsWith('.js')) continue;
    const source = await readFile(new URL(`../src/${file}`, import.meta.url), 'utf8');
    for (const m of source.matchAll(/\b(?:t|tr)\('((?:\\.|[^'\\])*)'\)/g))
      keys.add(m[1].replaceAll('\\n', '\n'));
    for (const m of source.matchAll(/\b(?:t|tr)`([^`]*)`/g)) {
      let index = 0;
      keys.add(m[1].replace(/\$\{[^}]*\}/g, () => `{${index++}}`).replaceAll('\\n', '\n'));
    }
  }
  for (const key of keys)
    if (/\p{Script=Han}/u.test(key)) assert.ok(english[key], `Missing translation: ${key}`);
  for (const [key, value] of Object.entries(english))
    assert.deepEqual(
      [...key.matchAll(/\{\d+\}/g)].map((m) => m[0]).sort(),
      [...value.matchAll(/\{\d+\}/g)].map((m) => m[0]).sort(),
      key,
    );
});
