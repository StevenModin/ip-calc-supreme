import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { JSDOM, requestInterceptor, VirtualConsole } from 'jsdom';
import { build } from 'vite-plus';
import { test } from 'vite-plus/test';

test('production build is one offline HTML and runs all three workspaces', async () => {
  const root = fileURLToPath(new URL('../', import.meta.url));
  const output = await build({ root, logLevel: 'silent', build: { write: false } });
  assert.deepEqual(
    output.output.map((file) => file.fileName),
    ['index.html'],
  );
  const html = String(output.output[0].source);
  const template = await readFile(new URL('../index.html', import.meta.url), 'utf8');
  const requests = [],
    errors = [];
  const virtualConsole = new VirtualConsole();
  virtualConsole.on('jsdomError', (error) => errors.push(error));
  const dom = new JSDOM(html, {
    url: 'file:///offline/ip-calc.html',
    runScripts: 'dangerously',
    resources: {
      interceptors: [
        requestInterceptor((request) => {
          requests.push(request.url);
          return new Response('', { status: 503 });
        }),
      ],
    },
    virtualConsole,
    beforeParse(window) {
      window.HTMLCanvasElement.prototype.getContext = () => ({
        measureText: (text) => ({ width: text.length * 8 }),
      });
    },
  });
  try {
    const { window } = dom;
    await new Promise((resolve) => window.addEventListener('load', resolve, { once: true }));
    assert.deepEqual(errors, []);
    const $ = (id) => window.document.getElementById(id);
    assert.equal(window.document.querySelectorAll('script').length, 1);
    assert.equal(window.document.querySelector('script').getAttribute('src'), null);
    assert.equal(window.document.querySelectorAll('link').length, 0);
    assert.ok(!html.includes('sourceMappingURL'));
    // Every source control must survive HTML minification with its stable ID.
    const source = new JSDOM(template);
    const expectedIds = [...source.window.document.querySelectorAll('[id]')].map((node) => node.id);
    source.window.close();
    assert.deepEqual(
      [...window.document.querySelectorAll('[id]')].map((node) => node.id),
      expectedIds,
    );

    $('single-input').value = '10.1.1.1/24';
    $('single-form').requestSubmit();
    assert.ok($('single-result').textContent.includes('10.1.1.255'));
    $('single-input').value = '2001:db8::/64';
    $('single-form').requestSubmit();
    assert.ok($('single-result').textContent.includes('2^64'));
    $('single-input').value = '10.1.1.1-10.1.2.255';
    $('single-form').requestSubmit();
    $('single-result').querySelector('a').click();
    assert.equal($('single-input').value, '10.1.0.0/22');

    $('operation').value = 'diff';
    $('operation').dispatchEvent(new window.Event('change'));
    $('batch-input').value = '10.0.0.0/25';
    $('batch-b-input').value = '10.0.0.0/24';
    $('batch-run').click();
    assert.ok($('batch-result').textContent.includes('10.0.0.128/25'));

    $('set-name').value = 'office';
    $('set-input').value = '10.0.0.0/24';
    $('set-save').click();
    $('expression').value = 'office';
    $('set-calc').click();
    assert.ok($('sets-result').textContent.includes('10.0.0.0/24'));
    assert.deepEqual(requests, []);
    assert.deepEqual(errors, []);
  } finally {
    dom.window.close();
  }
});
