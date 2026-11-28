import assert from 'node:assert/strict';
import { test } from 'vite-plus/test';
import { parse, merge, rowOf } from '../src/ip.js';
import {
  documentEntries,
  documentGroups,
  calculate,
  batchRows,
  batchSummary,
  evaluate,
  isSetName,
  completionMatch,
} from '../src/operations.js';
import { serialize, serializeColumn, exportRows, importCsv } from '../src/csv.js';
import { summary } from '../src/sets.js';

test('batch diff reverses a proper subset and preserves warning group and line', () => {
  const doc = documentGroups('10.0.0.0/25\nwrong', '10.0.0.0/24\nwrong');
  const result = calculate(doc, 'diff');
  assert.match(result.actual, /^B - A/);
  assert.equal(rowOf(result.items[0]).CIDR, '10.0.0.128/25');
  assert.deepEqual(
    doc.warnings.map((w) => [w.group, w.line]),
    [
      ['A', 2],
      ['B', 2],
    ],
  );
  const rows = batchRows(doc, 'diff', result);
  const text = batchSummary(doc, 'diff', result);
  assert.equal(rows.length, 3);
  assert.ok(rows.some((row) => row['说明'].includes('集合 B 第 2 行')));
  assert.ok(!serialize(rows, ',').includes('汇总：'));
  assert.ok(!serialize(rows, '\t').includes('汇总：'));
  assert.ok(serialize(exportRows(rows, text), ',').includes('汇总：'));
  assert.ok(serialize(exportRows([], text), ',').includes('汇总：'));
  const sectioned = documentEntries('[A]\n10.0.0.0/25\n[B]\n10.0.0.0/24', 'diff');
  assert.deepEqual(calculate(sectioned, 'diff').items, result.items);
});

test('query keeps invalid and duplicate rows in their input order', () => {
  const doc = documentEntries('10.0.0.1\nwrong\n10.0.0.1', 'query');
  const rows = batchRows(doc, 'query', calculate(doc, 'query'));
  assert.equal(rows.length, 3);
  assert.match(rows[1]['说明'], /第 2 行/);
  assert.equal(rows[0]['起始IP'], rows[2]['起始IP']);
});

test('CSV round-trips exact IPv4/IPv6 ranges and rejects malformed input', () => {
  const original = merge([parse('10.0.0.2-10.0.0.5'), parse('2001:db8::/64')]);
  assert.deepEqual(importCsv(serialize(original.map(rowOf), ',')), original);
  assert.deepEqual(importCsv('\ufeff' + serialize(original.map(rowOf), ',')), original);
  assert.ok(serialize([{ 说明: '=2+3' }], ',').includes("'=2+3"));
  for (const csv of [
    '',
    '起始IP,终止IP\n"abc',
    '起始IP,终止IP\n1.1.1.1',
    '起始IP,终止IP\n::1,1.1.1.1',
  ]) {
    assert.throws(() => importCsv(csv));
  }
  const rows = Array.from({ length: 250 }, (_, i) => ({
    说明: i === 3 ? '=2+3' : i === 4 ? 'first\nsecond' : String(i),
  }));
  const column = serializeColumn(rows, '说明');
  assert.ok(column.startsWith('说明\r\n0\r\n1'));
  assert.ok(column.includes("'=2+3"));
  assert.ok(column.includes('"first\nsecond"'));
  assert.ok(column.endsWith('249'));
});

test('expression differences stay directional and snapshots remain independent', () => {
  const vars = new Map([
    ['A', merge([parse('10.0.0.0/24')])],
    ['B', merge([parse('10.0.0.0/25')])],
  ]);
  assert.equal(rowOf(evaluate('A - B', vars)[0]).CIDR, '10.0.0.128/25');
  assert.deepEqual(evaluate('B - A', vars), []);
  assert.throws(() => evaluate('A v missing', vars));
  evaluate('A', vars)[0].start = 0n;
  assert.notEqual(vars.get('A')[0].start, 0n);
});

test('expression operators require whitespace and completion respects operand position', () => {
  assert.ok(isSetName('office_1'));
  assert.ok(isSetName('_x2'));
  for (const name of ['v', '^', '-', '1abc', '中文', 'a-b']) assert.ok(!isSetName(name));
  const vars = new Map([
    ['A', []],
    ['B', []],
    ['value', []],
  ]);
  for (const expression of ['A - B', 'A v B', '(A ^ B) v value']) {
    assert.deepEqual(evaluate(expression, vars), []);
  }
  for (const expression of ['A-B', 'A -B', 'A- B', 'A ^B', 'A v(B)']) {
    assert.throws(() => evaluate(expression, vars), /空格/);
  }
  assert.throws(() => evaluate('A v 中文', vars));
  assert.deepEqual(completionMatch('A v office - B', 7, ['office', 'offsite']), {
    start: 4,
    end: 10,
    candidates: ['office', 'offsite'],
  });
  assert.equal(completionMatch('A off', 5, ['office']), null);
  assert.equal(completionMatch('A- off', 6, ['office']), null);
});

test('set summary labels IPv4 and IPv6 counts, including empty sets', () => {
  const items = merge([parse('10.0.0.0/24'), parse('2001:db8::/126')]);
  assert.equal(
    summary('办公网', items),
    '集合：办公网\n地址区间：2 个\nIPv4数量：256\nIPv6数量：2^2',
  );
  assert.equal(summary('空集', []), '集合：空集\n地址区间：0 个\nIPv4数量：0\nIPv6数量：0');
});
