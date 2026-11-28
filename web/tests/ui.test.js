import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { JSDOM } from 'jsdom';
import { afterEach, beforeEach, test, vi } from 'vite-plus/test';
import { parse } from '../src/ip.js';
import { $, createResults, initShell } from '../src/ui.js';
import { initSingle, singleDetails, createSingleHistory } from '../src/single.js';
import { initBatch } from '../src/batch.js';
import { initSets } from '../src/sets.js';

const template = await readFile(new URL('../index.html', import.meta.url), 'utf8');
let dom, copied, errors;

beforeEach(() => {
  dom = new JSDOM(template, { url: 'https://calculator.test/' });
  const { window } = dom;
  errors = [];
  window.addEventListener('error', (event) => errors.push(event.error));
  window.HTMLCanvasElement.prototype.getContext = () => ({
    measureText: (text) => ({ width: text === '地址族' ? 42 : text.length * 8 }),
  });
  window.HTMLElement.prototype.setPointerCapture = () => {};
  window.HTMLAnchorElement.prototype.click = () => {};
  copied = '';
  Object.defineProperty(window, 'isSecureContext', { value: true });
  Object.defineProperty(window.navigator, 'clipboard', {
    value: {
      writeText: async (text) => {
        copied = text;
      },
    },
  });
  vi.stubGlobal('window', window);
  vi.stubGlobal('document', window.document);
  vi.stubGlobal('navigator', window.navigator);
});

afterEach(() => {
  dom.window.close();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  assert.deepEqual(errors, []);
});

function event(node, type, properties = {}) {
  const value = new window.Event(type, { bubbles: true, cancelable: true });
  Object.assign(value, properties);
  node.dispatchEvent(value);
  return value;
}

function query(text) {
  $('single-input').value = text;
  $('single-form').requestSubmit();
}

test('single query links keep canonical addresses while display modes change', () => {
  initSingle();
  $('mode4').value = 'hex';
  query('10.1.1.1-10.1.2.255');
  assert.equal($('single-family').textContent, 'IPv4');
  let link = $('single-result').querySelector('a');
  assert.equal(link.textContent, '0A.01.00.00/22');
  assert.equal(link.getAttribute('aria-label'), '查询 10.1.0.0/22');
  link.click();
  // Dispatch explicitly because anchor navigation is disabled in this test environment.
  event(link, 'click');
  assert.equal($('single-input').value, '10.1.0.0/22');
  assert.ok($('single-result').textContent.includes('网络地址'));
  $('mode6').value = 'full';
  query('2001:db8::1-2001:db8::ff');
  link = $('single-result').querySelectorAll('a')[1];
  assert.equal(link.textContent, '2001:0db8:0000:0000:0000:0000:0000:0001/128');
  event(link, 'click');
  assert.equal($('single-input').value, '2001:db8::1/128');
});

test('single network fields retain order and endpoint copy values', async () => {
  initSingle();
  for (const [input, labels] of [
    [
      '10.1.1.1/24',
      [
        'CIDR',
        '范围',
        '起始IP',
        '终止IP',
        '可用数/总数',
        '网络地址',
        '约定网关',
        '广播地址',
        '掩码',
        '反掩码',
      ],
    ],
    [
      '2001:db8::1/126',
      ['CIDR', '范围', '起始IP', '终止IP', '可用数/总数', '网络地址', '约定网关'],
    ],
  ]) {
    query(input);
    const rows = [...$('single-result').querySelectorAll('tr')];
    assert.deepEqual(
      rows.map((row) => row.cells[0].textContent),
      labels,
    );
    assert.ok(rows.every((row) => row.cells.length === 3));
  }
  query('10.1.1.1/24');
  let rows = $('single-result').querySelectorAll('tr');
  rows[2].querySelector('button').click();
  await Promise.resolve();
  assert.equal(copied, '10.1.1.0');
  rows[3].querySelector('button').click();
  await Promise.resolve();
  assert.equal(copied, '10.1.1.255');
  query('10.1.1.2-10.1.1.5');
  rows = $('single-result').querySelectorAll('tr');
  rows[1].querySelector('button').click();
  await Promise.resolve();
  assert.equal(copied, '10.1.1.2');
  assert.equal(singleDetails(parse('::/0'), 'full')[4][1], '2^128 - 1 / 2^128');
});

test('history supports browser back/forward and falls back if pushState is blocked', () => {
  function browser(blockPush = false) {
    let states = [null],
      index = 0,
      listener;
    return {
      addEventListener(type, fn) {
        if (type === 'popstate') listener = fn;
      },
      history: {
        get state() {
          return states[index];
        },
        replaceState(state) {
          states[index] = state;
        },
        pushState(state) {
          if (blockPush) throw Error('not permitted');
          states = states.slice(0, index + 1);
          states.push(state);
          index++;
        },
        back() {
          if (index > 0) listener({ state: states[--index] });
        },
        forward() {
          if (index < states.length - 1) listener({ state: states[++index] });
        },
      },
    };
  }
  const env = browser(),
    seen = [];
  const history = createSingleHistory((...args) => seen.push(args), env);
  history.push('range');
  history.push('cidr');
  assert.deepEqual(seen.at(-1), ['cidr', true]);
  history.back();
  assert.deepEqual(seen.at(-1), ['range', false]);
  env.history.forward();
  assert.deepEqual(seen.at(-1), ['cidr', true]);
  env.history.back();
  history.push('other');
  env.history.forward();
  assert.deepEqual(seen.at(-1), ['other', true]);
  env.history.back();
  env.history.back();
  assert.deepEqual(seen.at(-1), [null, false]);
  env.history.forward();
  assert.deepEqual(seen.at(-1), ['range', false]);
  const fallback = createSingleHistory((...args) => seen.push(args), browser(true));
  fallback.push('range');
  fallback.push('cidr');
  fallback.back();
  assert.deepEqual(seen.at(-1), ['range', false]);
});

test('selected columns copy all results even though only 200 are rendered', () => {
  const results = createResults('batch');
  const rows = Array.from({ length: 230 }, (_, i) => ({ 起始IP: 'address-' + i }));
  results.render(rows, '230 条结果', '有效输入：230');
  const buttons = $('batch-result').querySelectorAll('.column-select');
  buttons[3].click();
  buttons[1].click();
  assert.equal(buttons[3].getAttribute('aria-pressed'), 'true');
  assert.equal($('batch-result').querySelectorAll('tbody tr').length, 200);
  const copiedEvent = event(buttons[1], 'copy', {
    clipboardData: {
      setData(_type, text) {
        copied = text;
      },
    },
  });
  assert.ok(copiedEvent.defaultPrevented);
  assert.ok(copied.startsWith('CIDR\t起始IP\r\n\taddress-0'));
  assert.ok(copied.endsWith('\taddress-229'));
  assert.ok(!copied.includes('有效输入'));
  buttons[3].click();
  buttons[1].click();
  assert.ok($('batch').querySelector('[data-copy-column]').disabled);
  results.invalidate();
  assert.equal(results.hasResults, false);
  assert.ok($('batch').querySelector('[data-export]').disabled);
});

test('column widths persist on recalculation and remain independent between panels', () => {
  const results = createResults('batch');
  const render = () => results.render([], '0 条', '有效输入：0');
  render();
  const grips = $('batch-result').querySelectorAll('.column-resizer');
  const initial = 16 * 8 + 25;
  assert.equal(Number(grips[1].getAttribute('aria-valuenow')), initial);
  assert.ok(Number(grips[0].getAttribute('aria-valuenow')) >= 42 + 29);
  assert.equal(Number(grips[14].getAttribute('aria-valuenow')), 260);
  event(grips[1], 'keydown', { key: 'ArrowRight' });
  event(grips[1], 'pointerdown', { button: 0, pointerId: 1, clientX: 10 });
  event(grips[1], 'pointermove', { pointerId: 1, clientX: 30 });
  event(grips[1], 'pointerup', { pointerId: 1 });
  render();
  assert.equal($('batch-result').querySelectorAll('col')[1].style.width, initial + 28 + 'px');
  const sets = createResults('sets');
  sets.render([], '0 条', '有效输入：0');
  assert.equal($('sets-result').querySelectorAll('col')[1].style.width, initial + 'px');
  event($('batch-result').querySelectorAll('.column-resizer')[1], 'dblclick');
  assert.equal($('batch-result').querySelectorAll('col')[1].style.width, initial + 'px');
});

test('batch controls and invalid-input confirmation follow the selected operation', () => {
  initBatch();
  for (const [op, dual, label] of [
    ['query', false, '开始查询'],
    ['union', false, '计算并集'],
    ['intersect', true, '计算交集'],
    ['diff', true, '计算差集'],
  ]) {
    $('operation').value = op;
    event($('operation'), 'change');
    assert.equal($('batch-b-field').hidden, !dual);
    assert.equal($('batch-run').textContent, label);
    assert.equal($('batch-clear').textContent, dual ? '清空 A、B' : '清空输入');
  }
  $('batch-input').value = '10.0.0.0/25\nwrong';
  $('batch-b-input').value = '10.0.0.0/24';
  const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false);
  $('batch-run').click();
  assert.equal(confirm.mock.calls.length, 1);
  assert.ok(!$('batch-result').querySelector('table'));
  confirm.mockReturnValue(true);
  $('batch-run').click();
  assert.ok($('batch-result').textContent.includes('10.0.0.128/25'));
  assert.ok($('batch-message').textContent.includes('B - A'));
  event($('batch-input'), 'input');
  assert.ok($('batch').querySelector('[data-export]').disabled);
});

function saveSet(name, value) {
  $('set-name').value = name;
  $('set-input').value = value;
  event($('set-input'), 'input');
  $('set-save').click();
}

test('saved sets cannot be overwritten and expression snapshots can be viewed', () => {
  initSets();
  saveSet('A', '10.0.0.0/24');
  saveSet('A', '192.0.2.0/24');
  assert.match($('sets-message').textContent, /已存在.*不能覆盖/);
  $('expression').value = 'A';
  $('expression-set-name').value = 'A';
  $('set-save-expression').click();
  assert.match($('expression-save-message').textContent, /已存在.*不能覆盖/);
  $('expression-set-name').value = 'B';
  $('set-save-expression').click();
  assert.equal($('sets-list').children.length, 2);
  assert.ok($('sets-result').textContent.includes('10.0.0.0/24'));
  assert.ok(!$('sets-result').textContent.includes('192.0.2.0/24'));
  $('expression-set-name').value = '';
  $('set-save-expression').click();
  assert.match($('expression-save-message').textContent, /集合名称/);
  $('sets-list').querySelector('[aria-label="删除集合 A"]').click();
  saveSet('A', '192.0.2.0/24');
  assert.equal($('sets-list').children.length, 2);
});

test('Tab completion cycles candidates and eventually releases keyboard focus', () => {
  initSets();
  saveSet('office', '10.0.0.0/24');
  saveSet('offsite', '10.0.1.0/24');
  const input = $('expression');
  input.value = 'off';
  input.setSelectionRange(3, 3);
  const tab = (extra) => event(input, 'keydown', { key: 'Tab', ...extra });
  assert.ok(!tab({ isComposing: true }).defaultPrevented);
  assert.ok(!tab({ shiftKey: true }).defaultPrevented);
  assert.ok(tab().defaultPrevented);
  assert.equal(input.value, 'off');
  assert.ok(tab().defaultPrevented);
  assert.equal(input.value, 'office');
  assert.ok(tab().defaultPrevented);
  assert.equal(input.value, 'offsite');
  assert.ok(!tab().defaultPrevented);
  assert.ok($('expression-completion').hidden);
  input.value = 'off';
  input.setSelectionRange(3, 3);
  tab();
  assert.ok(event(input, 'keydown', { key: 'Escape' }).defaultPrevented);
  assert.ok($('expression-completion').hidden);
});

test('CSV import preserves exact ranges and export includes a BOM and summary', async () => {
  initSets();
  Object.defineProperty($('set-file'), 'files', {
    value: [
      {
        name: 'ranges.csv',
        text: async () => '起始IP,终止IP\r\n10.0.0.2,10.0.0.5',
      },
    ],
  });
  event($('set-file'), 'change');
  await new Promise((resolve) => setTimeout(resolve, 0));
  $('set-name').value = 'imported';
  $('set-save').click();
  $('expression').value = 'imported';
  $('set-calc').click();
  assert.ok($('sets-result').textContent.includes('10.0.0.2-10.0.0.5'));
  let blob;
  vi.spyOn(URL, 'createObjectURL').mockImplementation((value) => {
    blob = value;
    return 'blob:test';
  });
  vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {});
  $('sets').querySelector('[data-export]').click();
  const bytes = new Uint8Array(await blob.arrayBuffer());
  assert.deepEqual(Array.from(bytes.subarray(0, 3)), [0xef, 0xbb, 0xbf]);
  assert.match(await blob.text(), /汇总：/);
});

test('clipboard rejection exposes fallback text and tabs retain selection semantics', async () => {
  initShell();
  initSingle();
  navigator.clipboard.writeText = async () => {
    throw Error('denied');
  };
  query('10.0.0.1');
  $('copy-single').click();
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.equal($('fallback').hidden, false);
  assert.ok($('fallback-text').value.includes('10.0.0.1'));
  $('fallback-close').click();
  assert.ok($('fallback').hidden);
  const tab = document.querySelector('[data-tab="sets"]');
  tab.click();
  assert.equal(tab.getAttribute('aria-selected'), 'true');
  assert.equal($('sets').hidden, false);
  assert.equal($('single').hidden, true);
});
