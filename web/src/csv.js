import { t } from './i18n.js';
import { FIELDS, address, merge } from './ip.js';

// 汇总仅在导出时加入记录；页面表格与两种复制格式均使用原始结果行。
function exportRows(rows, summaryText) {
  return [...rows, { 说明: t('汇总：\n') + summaryText }];
}
function safeCell(value) {
  // CSV/TSV 没有单元格类型，前置单引号阻止表格软件将用户内容当作公式执行。
  const s = String(value ?? '');
  return /^[\s]*[=+\-@]/.test(s) ? "'" + s : s;
}
function serialize(rows, sep, fields = FIELDS) {
  return [fields, ...rows.map((r) => fields.map((k) => safeCell(r[k])))]
    .map((row) =>
      row
        .map((x) => {
          x = String(x ?? '');
          return /["\r\n\t,]/.test(x) ? '"' + x.replaceAll('"', '""') + '"' : x;
        })
        .join(sep),
    )
    .join('\r\n');
}
function serializeColumn(rows, name) {
  return [name, ...rows.map((row) => safeCell(row[name]))]
    .map((value) => (/["\r\n\t]/.test(value) ? '"' + value.replaceAll('"', '""') + '"' : value))
    .join('\r\n');
}
// CSV 导入必须遵循引号与单元格内换行，不能直接按行或逗号切分。
function csvParse(text) {
  const rows = [];
  let row = [],
    field = '',
    quoted = false,
    closed = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"') {
        if (text[i + 1] === '"') {
          field += '"';
          i++;
        } else {
          quoted = false;
          closed = true;
        }
      } else field += c;
    } else if (c === '"') {
      if (field || closed) throw Error(t('CSV 引号格式无效'));
      quoted = true;
    } else if (c === ',' || c === '\n' || c === '\r') {
      row.push(field);
      field = '';
      closed = false;
      if (c !== ',') {
        if (c === '\r' && text[i + 1] === '\n') i++;
        rows.push(row);
        row = [];
      }
    } else {
      if (closed) throw Error(t('CSV 引号后存在多余字符'));
      field += c;
    }
  }
  if (quoted) throw Error(t('CSV 引号未闭合'));
  if (field || row.length || closed) {
    row.push(field);
    rows.push(row);
  }
  return rows;
}
function importCsv(text) {
  const data = csvParse(text.replace(/^\uFEFF/, ''));
  if (!data.length) throw Error(t('CSV 为空'));
  const headers = data.shift(),
    a = headers.indexOf('起始IP'),
    b = headers.indexOf('终止IP');
  if (a < 0 || b < 0) throw Error(t('CSV 缺少起始IP、终止IP列'));
  const out = [];
  for (const [index, r] of data.entries()) {
    if (r.length !== headers.length) throw Error(t`CSV 第 ${index + 2} 条记录列数不一致`);
    if (
      !r[a].trim() &&
      !r[b].trim() &&
      r.every((x, i) => i === headers.indexOf('说明') || !x.trim())
    )
      continue;
    const start = address(r[a].trim()),
      end = address(r[b].trim());
    if (start.v !== end.v || start.n > end.n)
      throw Error(t`CSV 第 ${index + 2} 条记录的地址范围无效`);
    out.push({ v: start.v, start: start.n, end: end.n });
  }
  return merge(out);
}

export { exportRows, safeCell, serialize, serializeColumn, csvParse, importCsv };
