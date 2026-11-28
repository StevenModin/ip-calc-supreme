import { t as tr } from './i18n.js';
import { parse, merge, subtract, intersect, rowOf } from './ip.js';

function documentEntries(text, op) {
  let group = op === 'intersect' || op === 'diff' ? '' : 'A',
    seen = new Set(),
    entries = [],
    warnings = [];
  text.split(/\r\n|\n|\r/).forEach((raw, idx) => {
    const s = raw.split('#')[0].trim(),
      line = idx + 1;
    if (!s) return;
    if (s.startsWith('[') && op !== 'query') {
      const valid =
        op === 'intersect' ? /^\[[A-Z]+\]$/.test(s) : op === 'diff' && /^\[[AB]\]$/.test(s);
      if (!valid || seen.has(s)) throw Error(tr`第 ${line} 行：未知或重复分区 ${s}`);
      seen.add(s);
      group = s.slice(1, -1);
      return;
    }
    if (!group) throw Error(tr`第 ${line} 行：地址位于分区之外`);
    try {
      entries.push({ group, line, raw, interval: parse(s) });
    } catch (e) {
      warnings.push({ group, line, raw, reason: e.message });
    }
  });
  if (op === 'diff' && (seen.size !== 2 || !seen.has('[A]') || !seen.has('[B]')))
    throw Error(tr('差集必须包含 [A] 和 [B] 分区'));
  if (
    op === 'intersect' &&
    (seen.size < 2 || [...seen].some((x) => !entries.some((e) => e.group === x.slice(1, -1))))
  )
    throw Error(tr('交集至少需要两个分区，且每个分区须有有效输入'));
  return { entries, warnings };
}
// 分别解析输入框，行号从各自的第一行开始，避免合成分区造成错误定位偏移。
function documentGroups(a, b) {
  const entries = [],
    warnings = [];
  for (const [group, text] of [
    ['A', a],
    ['B', b],
  ]) {
    let doc;
    try {
      doc = documentEntries(text, 'union');
    } catch (err) {
      throw Error(tr`${group} 集合：${err.message}`);
    }
    entries.push(...doc.entries.map((e) => ({ ...e, group })));
    warnings.push(...doc.warnings.map((w) => ({ ...w, group })));
  }
  return { entries, warnings };
}
function calculate(doc, op) {
  const { entries } = doc;
  if (op === 'query') return { items: entries.map((e) => e.interval), actual: tr('逐条查询') };
  if (op === 'intersect') {
    const groups = [...new Set(entries.map((e) => e.group))];
    let items = merge(entries.filter((e) => e.group === groups[0]).map((e) => e.interval));
    for (const g of groups.slice(1))
      items = intersect(items, merge(entries.filter((e) => e.group === g).map((e) => e.interval)));
    return { items, actual: groups.join(' ∩ ') };
  }
  const a = merge(entries.filter((e) => e.group === 'A').map((e) => e.interval));
  if (!a.length) throw Error(tr('没有有效地址，或集合 A 为空'));
  if (op === 'union') return { items: a, actual: tr('并集') };
  const b = merge(entries.filter((e) => e.group === 'B').map((e) => e.interval));
  if (!b.length) throw Error(tr('集合 B 没有有效地址'));
  const diff = subtract(a, b);
  if (!diff.length && subtract(b, a).length)
    return { items: subtract(b, a), actual: tr('B - A（A 是 B 的非空真子集，已自动反转）') };
  return { items: diff, actual: 'A - B' };
}
function warning(w, group = false) {
  return tr`WARNING：${group ? tr('集合 ') + w.group + ' ' : ''}第 ${w.line} 行：${w.reason}；原始输入：${w.raw}`;
}
function batchRows(doc, op, result) {
  let rows;
  if (op === 'query') {
    rows = [
      ...doc.entries.map((e) => ({
        line: e.line,
        row: { ...rowOf(e.interval), 说明: tr`第 ${e.line} 行；原始输入：${e.raw}` },
      })),
      ...doc.warnings.map((w) => ({ line: w.line, row: { 说明: warning(w) } })),
    ]
      .sort((a, b) => a.line - b.line)
      .map((x) => x.row);
  } else {
    rows = result.items.map(rowOf);
    rows.push(...doc.warnings.map((w) => ({ 说明: warning(w, op !== 'union') })));
  }
  return rows;
}
function batchSummary(doc, op, result) {
  const labels = {
    query: tr('逐条查询'),
    union: tr('并集'),
    intersect: tr('交集'),
    diff: tr('差集'),
  };
  return tr`操作：${labels[op]}\n实际运算：${result.actual}\n有效输入：${doc.entries.length}\n无效输入：${doc.warnings.length}\n结果条数：${result.items.length}${doc.warnings.length ? tr('\nWARNING：存在无效输入，结果可能不完整。') : ''}`;
}
function expressionTokens(s) {
  const tokens = [];
  for (const match of s.matchAll(/[A-Za-z_][A-Za-z0-9_]*|\s+|./g)) {
    const token = match[0],
      index = match.index;
    if (/^\s+$/.test(token)) continue;
    if (
      ['v', '^', '-'].includes(token) &&
      (!/\s/.test(s[index - 1] || '') || !/\s/.test(s[index + token.length] || ''))
    )
      throw Error(tr('运算符 v、^、- 两侧须有空格'));
    tokens.push(token);
  }
  return tokens;
}
function isSetName(name) {
  return /^[A-Za-z_][A-Za-z0-9_]*$/.test(name) && name !== 'v';
}
function evaluate(s, vars) {
  // 双栈按 ^、-、v 的优先级求值；表达式差集保持方向，不套用批量 diff 的自动反转。
  const values = [],
    ops = [],
    priority = { v: 1, '-': 2, '^': 3 };
  function apply() {
    const b = values.pop(),
      a = values.pop(),
      op = ops.pop();
    values.push(op === 'v' ? merge([...a, ...b]) : op === '-' ? subtract(a, b) : intersect(a, b));
  }
  let expect = true;
  for (const t of expressionTokens(s)) {
    if (expect) {
      if (t === '(') ops.push(t);
      else if (isSetName(t)) {
        if (!vars.has(t)) throw Error(tr('未定义集合：') + t);
        values.push(vars.get(t).map((x) => ({ ...x })));
        expect = false;
      } else throw Error(tr('需要集合名或左括号'));
    } else if (Object.hasOwn(priority, t)) {
      while (ops.length && ops.at(-1) !== '(' && priority[ops.at(-1)] >= priority[t]) apply();
      ops.push(t);
      expect = true;
    } else if (t === ')') {
      while (ops.length && ops.at(-1) !== '(') apply();
      if (!ops.length) throw Error(tr('右括号没有对应的左括号'));
      ops.pop();
    } else throw Error(tr('需要 v、^、- 或右括号'));
  }
  if (expect) throw Error(tr('表达式为空或缺少运算对象'));
  while (ops.length) {
    if (ops.at(-1) === '(') throw Error(tr('左括号没有对应的右括号'));
    apply();
  }
  return values[0];
}
// 只在表达式语法允许操作数的位置补全，避免把运算符或已有名称当成前缀。
function canCompleteAfter(text) {
  let expect = true,
    depth = 0;
  try {
    for (const token of expressionTokens(text)) {
      if (expect && token === '(') depth++;
      else if (expect && isSetName(token)) expect = false;
      else if (!expect && ['v', '^', '-'].includes(token)) expect = true;
      else if (!expect && token === ')' && depth) depth--;
      else return false;
    }
  } catch {
    return false;
  }
  return expect;
}
function completionMatch(text, cursor, names) {
  const prefix = text.slice(0, cursor).match(/[A-Za-z_][A-Za-z0-9_]*$/);
  if (!prefix) return null;
  const start = cursor - prefix[0].length;
  if ((start && /[A-Za-z0-9_]/.test(text[start - 1])) || !canCompleteAfter(text.slice(0, start)))
    return null;
  const suffix = text.slice(cursor).match(/^[A-Za-z0-9_]*/)[0];
  const candidates = Array.from(names)
    .filter((name) => name.startsWith(prefix[0]))
    .sort();
  if (!candidates.length) return null;
  return { start, end: cursor + suffix.length, candidates };
}

export {
  documentEntries,
  documentGroups,
  calculate,
  warning,
  batchRows,
  batchSummary,
  expressionTokens,
  isSetName,
  evaluate,
  completionMatch,
};
