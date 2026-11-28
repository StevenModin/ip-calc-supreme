import { t } from './i18n.js';
// 所有地址都用 BigInt 闭区间表示，集合运算只移动区间端点，不枚举 IP。
// 稳定的内部字段和 CSV 协议；页面标题通过 t(field) 显示，不能翻译这些键。
const FIELDS = [
  '地址族',
  'CIDR',
  'IP地址段',
  '起始IP',
  '终止IP',
  '网络地址',
  '约定网关',
  '广播地址',
  '可用数',
  '总数',
  '掩码',
  '反掩码',
  '最小可覆盖它的CIDR网段',
  '包含的CIDR网段',
  '说明',
];
const bitLength = (n) => (n === 0n ? 0 : n.toString(2).length);
function ipv4(s) {
  const p = s.split('.');
  if (
    p.length !== 4 ||
    p.some((x) => !/^\d{1,3}$/.test(x) || (x.length > 1 && x[0] === '0') || +x > 255)
  )
    throw Error(t('IPv4 地址无效：') + s);
  return p.reduce((n, x) => (n << 8n) + BigInt(x), 0n);
}
function ipv6(s) {
  if (s.includes('%')) throw Error(t('不支持 IPv6 zone ID'));
  if (s.includes('.')) {
    const i = s.lastIndexOf(':');
    if (i < 0) throw Error(t('IPv6 地址无效'));
    const v = ipv4(s.slice(i + 1));
    s = s.slice(0, i + 1) + (v >> 16n).toString(16) + ':' + (v & 65535n).toString(16);
  }
  if ((s.match(/::/g) || []).length > 1) throw Error(t('IPv6 地址无效'));
  const compressed = s.includes('::');
  let parts;
  if (compressed) {
    const [a, b] = s.split('::');
    const left = a ? a.split(':') : [],
      right = b ? b.split(':') : [];
    if (left.length + right.length >= 8) throw Error(t('IPv6 地址无效'));
    parts = [...left, ...Array(8 - left.length - right.length).fill('0'), ...right];
  } else parts = s.split(':');
  if (parts.length !== 8 || parts.some((x) => !/^[0-9a-fA-F]{1,4}$/.test(x)))
    throw Error(t('IPv6 地址无效'));
  return parts.reduce((n, x) => (n << 16n) + BigInt('0x' + x), 0n);
}
function address(s) {
  if (s.includes(':')) return { v: 6, n: ipv6(s) };
  return { v: 4, n: ipv4(s) };
}
function fmt(n, v, mode) {
  if (v === 4) {
    const a = [24n, 16n, 8n, 0n].map((x) => Number((n >> x) & 255n));
    return a
      .map((x) =>
        mode === 'bin'
          ? x.toString(2).padStart(8, '0')
          : mode === 'hex'
            ? x.toString(16).toUpperCase().padStart(2, '0')
            : String(x),
      )
      .join('.');
  }
  const a = Array.from({ length: 8 }, (_, i) => Number((n >> BigInt((7 - i) * 16)) & 65535n));
  if (mode === 'bin') return a.map((x) => x.toString(2).padStart(16, '0')).join(':');
  if (mode === 'full') return a.map((x) => x.toString(16).padStart(4, '0')).join(':');
  if (n >> 32n === 0xffffn) return '::ffff:' + fmt(n & 0xffffffffn, 4);
  let best = -1,
    len = 1;
  for (let i = 0; i < 8;) {
    if (a[i] !== 0) {
      i++;
      continue;
    }
    let j = i;
    while (j < 8 && a[j] === 0) j++;
    if (j - i > len) {
      best = i;
      len = j - i;
    }
    i = j;
  }
  if (best < 0) return a.map((x) => x.toString(16)).join(':');
  return (
    a
      .slice(0, best)
      .map((x) => x.toString(16))
      .join(':') +
    '::' +
    a
      .slice(best + len)
      .map((x) => x.toString(16))
      .join(':')
  );
}
function network(n, v, p) {
  const bits = v === 4 ? 32 : 128;
  const host = BigInt(bits - p);
  const start = (n >> host) << host;
  return { v, start, end: start + ((1n << host) - 1n), prefix: p, host: n };
}
function parse(text) {
  text = text.trim();
  if (!text) throw Error(t('请输入地址'));
  if (text.includes('%')) throw Error(t('不支持 IPv6 zone ID'));
  if (text.includes('-')) {
    const p = text.split('-');
    if (p.length !== 2 || !p[0].trim() || !p[1].trim()) throw Error(t('地址范围须包含两个端点'));
    let left = p[0].trim(),
      right = p[1].trim();
    if (!left.includes(':') && /^\d+$/.test(right))
      right = left.slice(0, left.lastIndexOf('.') + 1) + right;
    const a = address(left),
      b = address(right);
    if (a.v !== b.v) throw Error(t('范围两端必须属于同一地址族'));
    if (a.n > b.n) throw Error(t('起始地址不能大于结束地址'));
    return { v: a.v, start: a.n, end: b.n, range: true };
  }
  const parts = text.split(/\s+/);
  if (parts.length > 3) throw Error(t('输入格式无效'));
  let a, prefix;
  if (parts.length > 1) {
    a = address(parts[0]);
    if (a.v !== 4) throw Error(t('掩码仅支持 IPv4'));
    if (parts.length === 3 && !/^(i|inv)$/i.test(parts[2]))
      throw Error(t('第三部分只支持 inv 或 i'));
    let mask = ipv4(parts[1]);
    if (parts.length === 3) mask ^= 0xffffffffn;
    const host = mask ^ 0xffffffffn;
    if ((host & (host + 1n)) !== 0n) throw Error(t('掩码不连续或方向写反'));
    prefix = 32 - bitLength(host);
  } else {
    const pair = parts[0].split('/');
    if (pair.length > 2) throw Error(t('CIDR 格式无效'));
    a = address(pair[0]);
    const bits = a.v === 4 ? 32 : 128;
    if (pair.length === 1) prefix = bits;
    else if (a.v === 4 && pair[1].includes('.')) {
      const host = ipv4(pair[1]) ^ 0xffffffffn;
      if ((host & (host + 1n)) !== 0n) throw Error(t('掩码不连续或方向写反'));
      prefix = 32 - bitLength(host);
    } else {
      if (!/^\d+$/.test(pair[1])) throw Error(t('前缀长度无效'));
      prefix = Number(pair[1]);
      if (prefix > bits) throw Error(t('前缀长度超出范围'));
    }
  }
  return network(a.n, a.v, prefix);
}
function cover(i) {
  const bits = i.v === 4 ? 32 : 128;
  return network(i.start, i.v, bits - bitLength(i.start ^ i.end));
}
function cidrs(i) {
  // 每次取当前起点对齐、且不越过终点的最大二次幂块，得到最少 CIDR 分解。
  const bits = i.v === 4 ? 32 : 128;
  let n = i.start,
    out = [];
  while (n <= i.end) {
    let align = n === 0n ? bits : 0;
    if (n !== 0n) {
      let x = n;
      while ((x & 1n) === 0n) {
        align++;
        x >>= 1n;
      }
    }
    const power = Math.min(align, bitLength(i.end - n + 1n) - 1);
    out.push(network(n, i.v, bits - power));
    n += 1n << BigInt(power);
  }
  return out;
}
function cmp(a, b) {
  return (
    a.v - b.v ||
    (a.start < b.start ? -1 : a.start > b.start ? 1 : a.end < b.end ? -1 : a.end > b.end ? 1 : 0)
  );
}
function merge(items) {
  const out = [];
  for (const x of [...items].sort(cmp)) {
    const p = out[out.length - 1];
    if (p && p.v === x.v && x.start <= p.end + 1n) {
      if (x.end > p.end) p.end = x.end;
    } else out.push({ v: x.v, start: x.start, end: x.end });
  }
  return out;
}
function subtract(a, b) {
  // 输入须先 merge；单调游标只扫描有交集的区间，复杂度不随地址数量增长。
  const out = [];
  let j = 0;
  for (const x of a) {
    let cursor = x.start;
    while (j < b.length && (b[j].v < x.v || (b[j].v === x.v && b[j].end < cursor))) j++;
    let k = j;
    while (k < b.length && b[k].v === x.v && b[k].start <= x.end) {
      const y = b[k];
      if (y.start > cursor) out.push({ v: x.v, start: cursor, end: y.start - 1n });
      if (y.end + 1n > cursor) cursor = y.end + 1n;
      if (cursor > x.end) break;
      k++;
    }
    j = k;
    if (cursor <= x.end) out.push({ v: x.v, start: cursor, end: x.end });
  }
  return out;
}
function intersect(a, b) {
  return subtract(a, subtract(a, b));
}
function quantity(n, v) {
  if (v === 6) {
    if (n > 0n && (n & (n - 1n)) === 0n) return '2^' + (bitLength(n) - 1);
    if (n > 1n && ((n + 1n) & n) === 0n) return '2^' + (bitLength(n + 1n) - 1) + ' - 1';
  }
  return n.toString();
}
function rowOf(i) {
  const c = cover(i),
    exact = c.start === i.start && c.end === i.end,
    count = i.end - i.start + 1n,
    f = (n) => fmt(n, i.v),
    row = Object.fromEntries(FIELDS.map((k) => [k, '']));
  Object.assign(row, {
    地址族: 'IPv' + i.v,
    CIDR: exact ? f(c.start) + '/' + c.prefix : '',
    IP地址段: i.start === i.end ? f(i.start) : f(i.start) + '-' + f(i.end),
    起始IP: f(i.start),
    终止IP: f(i.end),
    总数: quantity(count, i.v),
    最小可覆盖它的CIDR网段: exact ? '' : f(c.start) + '/' + c.prefix,
    包含的CIDR网段: exact
      ? ''
      : cidrs(i)
          .map((x) => f(x.start) + '/' + x.prefix)
          .join('\n'),
  });
  if (exact) {
    const usable = count < 3n ? count : count - (i.v === 4 ? 2n : 1n);
    Object.assign(row, {
      网络地址: f(i.start),
      约定网关: f(i.start + (count === 1n ? 0n : 1n)),
      可用数: quantity(usable, i.v),
    });
    if (i.v === 4) {
      row['广播地址'] = f(i.end);
      const host = (1n << BigInt(32 - c.prefix)) - 1n;
      row['掩码'] = f(0xffffffffn ^ host);
      row['反掩码'] = f(host);
    }
  }
  return row;
}

export { FIELDS, address, fmt, parse, cover, cidrs, merge, subtract, intersect, quantity, rowOf };
