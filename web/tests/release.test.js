import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { JSDOM, requestInterceptor, VirtualConsole } from 'jsdom';
import { build } from 'vite-plus';
import { test } from 'vite-plus/test';

for (const locale of ['zh-CN', 'en'])
  test(`${locale} production build is one offline HTML and runs all three workspaces`, async () => {
    const root = fileURLToPath(new URL('../', import.meta.url));
    const output = await build({ root, mode: locale, logLevel: 'silent', build: { write: false } });
    assert.deepEqual(
      output.output.map((file) => file.fileName),
      [`ip-calc.${locale}.html`],
    );
    const html = String(output.output[0].source);
    const license = await readFile(new URL('../../LICENSE', import.meta.url), 'utf8');
    const notice = await readFile(new URL('../../NOTICE', import.meta.url), 'utf8');
    assert.ok(html.includes(license.trim()), 'Standalone HTML must include the full license');
    assert.ok(html.includes(notice.trim()), 'Standalone HTML must include the copyright notice');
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
      assert.equal(window.document.documentElement.lang, locale);
      assert.equal(
        window.document.title,
        locale === 'en' ? 'IP Calculator Supreme' : '超级IP地址计算器',
      );
      const $ = (id) => window.document.getElementById(id);
      if (locale === 'en') assert.ok(!/\p{Script=Han}/u.test(window.document.body.textContent));
      let exported;
      window.Blob = Blob;
      window.URL.createObjectURL = (blob) => {
        exported = blob;
        return 'blob:offline';
      };
      window.URL.revokeObjectURL = () => {};

      assert.equal(window.document.querySelectorAll('script').length, 1);
      assert.equal(window.document.querySelector('script').getAttribute('src'), null);
      assert.equal(window.document.querySelectorAll('link').length, 0);
      assert.ok(!html.includes('sourceMappingURL'));
      // Every source control must survive HTML minification with its stable ID.
      const source = new JSDOM(template);
      const expectedIds = [...source.window.document.querySelectorAll('[id]')].map(
        (node) => node.id,
      );
      // HTML defaults are observable by attribute selectors even when input.type is unchanged.
      const stylesheet = source.window.document.createElement('style');
      stylesheet.textContent = await readFile(
        new URL('../src/styles.css', import.meta.url),
        'utf8',
      );
      source.window.document.head.append(stylesheet);
      for (const input of source.window.document.querySelectorAll('input[type="text"]')) {
        const released = $(input.id);
        assert.equal(released.getAttribute('type'), 'text', `${input.id}: preserve CSS selector`);
        const expectedStyle = source.window.getComputedStyle(input);
        const actualStyle = window.getComputedStyle(released);
        for (const property of ['display', 'width', 'padding', 'border-radius', 'border-width'])
          assert.equal(
            actualStyle.getPropertyValue(property),
            expectedStyle.getPropertyValue(property),
            `${input.id}: ${property}`,
          );
      }
      source.window.close();
      assert.deepEqual(
        [...window.document.querySelectorAll('[id]')].map((node) => node.id),
        expectedIds,
      );

      $('single-input').value = '999.1.1.1';
      $('single-form').requestSubmit();
      assert.ok(
        $('single-message').textContent.includes(
          locale === 'en' ? 'Invalid IPv4 address' : 'IPv4 地址无效',
        ),
      );
      $('expression').value = 'missing';
      $('set-calc').click();
      assert.ok(
        $('sets-message').textContent.includes(locale === 'en' ? 'Undefined set' : '未定义集合'),
      );
      let confirmation = '';
      window.confirm = (text) => {
        confirmation = text;
        return false;
      };
      $('operation').value = 'diff';
      $('operation').dispatchEvent(new window.Event('change'));
      $('batch-input').value = '10.0.0.0/24\ninvalid';
      $('batch-b-input').value = '10.0.0.0/25';
      $('batch-run').click();
      assert.ok(confirmation.includes(locale === 'en' ? 'Continue?' : '是否继续'));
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
      assert.equal(
        $('batch-result').querySelector('.column-select').textContent,
        locale === 'en' ? 'Address family' : '地址族',
      );
      assert.ok(
        !$('batch-result')
          .querySelector('.column-resizer')
          .getAttribute('aria-label')
          .includes(locale === 'en' ? '地址族' : 'Address family'),
      );
      // Suppress only download navigation; query links above use normal click behavior.
      window.HTMLAnchorElement.prototype.click = () => {};
      $('batch').querySelector('[data-export]').click();
      const csv = await exported.text();
      assert.ok(csv.startsWith('地址族,CIDR,IP地址段,起始IP,终止IP,'));
      Object.defineProperty($('set-file'), 'files', {
        value: [{ name: 'result.csv', text: async () => csv }],
      });
      $('set-file').dispatchEvent(new window.Event('change'));
      await new Promise((resolve) => setTimeout(resolve, 0));
      assert.equal($('set-input').value, '10.0.0.128-10.0.0.255');

      $('set-name').value = 'office';
      $('set-input').value = '10.0.0.0/24';
      $('set-input').dispatchEvent(new window.Event('input'));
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
