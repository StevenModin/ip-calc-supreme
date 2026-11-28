import { t } from './i18n.js';
import { FIELDS } from './ip.js';
import { serialize, exportRows } from './csv.js';

export const $ = (id) => document.getElementById(id);

function message(id, text, info = false) {
  const el = $(id);
  el.textContent = text;
  el.classList.toggle('info', info);
}
function element(tag, text, cls) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (cls) el.className = cls;
  return el;
}
async function copyText(text) {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // 浏览器拒绝剪贴板访问时，保留原文供用户手动复制。
  }
  const box = $('fallback');
  box.hidden = false;
  $('fallback-text').value = text;
  $('fallback-text').focus();
  $('fallback-text').select();
  return false;
}
async function readFile(input, callback, errorId) {
  const file = input.files[0];
  if (!file) return;
  try {
    callback(await file.text(), file.name);
  } catch (err) {
    message(errorId, err.message);
  } finally {
    input.value = '';
  }
}

export { message, element, copyText, readFile };

export function initShell() {
  $('fallback-close').addEventListener('click', () => ($('fallback').hidden = true));
  document.querySelectorAll('[data-tab]').forEach((button) =>
    button.addEventListener('click', () => {
      document
        .querySelectorAll('[data-tab]')
        .forEach((b) => b.setAttribute('aria-selected', String(b === button)));
      document.querySelectorAll('.tab').forEach((s) => (s.hidden = s.id !== button.dataset.tab));
    }),
  );
}

// 每个面板独立保存结果、选中列和会话列宽，重新计算时保留列宽。
export function createResults(section) {
  let result = null,
    columnWidths = null,
    defaultWidths = null;
  // 地址列按指定示例的实际字体宽度计算；调整后的列宽在当前页面会话中保留。
  function columnDefaults() {
    const ctx = document.createElement('canvas').getContext('2d');
    ctx.font = '13px Consolas, "Microsoft YaHei", monospace';
    const ipWidth = Math.ceil(ctx.measureText('255.255.255.255-').width) + 25,
      familyValueWidth = Math.ceil(ctx.measureText('IPv4').width) + 25;
    ctx.font = '600 12px "Microsoft YaHei UI", sans-serif';
    const ipFields = new Set([
      'CIDR',
      'IP地址段',
      '起始IP',
      '终止IP',
      '网络地址',
      '约定网关',
      '广播地址',
      '掩码',
      '反掩码',
      '最小可覆盖它的CIDR网段',
      '包含的CIDR网段',
    ]);
    return FIELDS.map((name) => {
      const headerWidth = Math.ceil(ctx.measureText(t(name)).width) + 29;
      return name === '说明'
        ? 260
        : ipFields.has(name)
          ? ipWidth
          : name === '地址族'
            ? Math.max(headerWidth, familyValueWidth)
            : headerWidth;
    });
  }
  function setupColumns(table, headrow, onSelect = () => {}) {
    if (!columnWidths) {
      defaultWidths = columnDefaults();
      columnWidths = [...defaultWidths];
    }
    const widths = columnWidths,
      colgroup = element('colgroup'),
      cols = FIELDS.map(() => element('col'));
    colgroup.append(...cols);
    table.append(colgroup);
    function update() {
      cols.forEach((col, i) => (col.style.width = widths[i] + 'px'));
      table.style.width = widths.reduce((a, b) => a + b, 0) + 'px';
    }
    function setWidth(i, value, handle) {
      widths[i] = Math.max(40, Math.min(10000, Math.round(value)));
      handle.setAttribute('aria-valuenow', String(widths[i]));
      update();
    }
    FIELDS.forEach((name, i) => {
      const th = element('th'),
        button = element('button', t(name), 'column-select'),
        handle = element('span', undefined, 'column-resizer');
      button.type = 'button';
      button.setAttribute('aria-pressed', 'false');
      button.title = t('点击选择或取消选择此列');
      button.addEventListener('click', () => onSelect(i));
      handle.tabIndex = 0;
      handle.setAttribute('role', 'separator');
      handle.setAttribute('aria-orientation', 'vertical');
      handle.setAttribute('aria-label', t`调整${t(name)}列宽，使用左右方向键`);
      handle.setAttribute('aria-valuemin', '40');
      handle.setAttribute('aria-valuemax', '10000');
      handle.setAttribute('aria-valuenow', String(widths[i]));
      handle.title = t('拖动调整列宽；双击恢复默认宽度');
      let drag = null;
      handle.addEventListener('pointerdown', (e) => {
        if (e.button !== 0) return;
        e.preventDefault();
        drag = { id: e.pointerId, x: e.clientX, width: widths[i] };
        handle.setPointerCapture(e.pointerId);
      });
      handle.addEventListener('pointermove', (e) => {
        if (drag && drag.id === e.pointerId) setWidth(i, drag.width + e.clientX - drag.x, handle);
      });
      for (const type of ['pointerup', 'pointercancel', 'lostpointercapture'])
        handle.addEventListener(type, (e) => {
          if (drag && drag.id === e.pointerId) drag = null;
        });
      handle.addEventListener('keydown', (e) => {
        if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
          e.preventDefault();
          setWidth(i, widths[i] + (e.key === 'ArrowLeft' ? -1 : 1) * (e.shiftKey ? 24 : 8), handle);
        }
      });
      handle.addEventListener('dblclick', () => setWidth(i, defaultWidths[i], handle));
      th.append(button, handle);
      headrow.append(th);
    });
    update();
  }
  function summaryItem(part) {
    const item = element(
      'span',
      undefined,
      part.startsWith('WARNING') ? 'summary-item summary-warning' : 'summary-item',
    );
    const separator = part.search(/[：:]/);
    if (separator < 0) item.textContent = part;
    else
      item.append(
        element('strong', part.slice(0, separator + 1)),
        document.createTextNode(part.slice(separator + 1)),
      );
    return item;
  }
  function renderRows(rows, description, summaryText) {
    result = { rows, summaryText, selectedColumns: new Set() };
    const root = $(section + '-result'),
      panel = $(section);
    root.replaceChildren();
    root.className = '';
    const summaryBox = element('div', undefined, 'result-summary');
    summaryBox.append(element('h4', t('运行汇总')));
    for (const part of summaryText.split(/\n|；/).filter(Boolean))
      summaryBox.append(summaryItem(part));
    root.append(summaryBox);
    const wrap = element('div', undefined, 'table-wrap'),
      table = element('table', undefined, 'result-table'),
      head = element('thead'),
      headrow = element('tr'),
      body = element('tbody');
    function selectColumn(index) {
      const selected = result.selectedColumns;
      if (selected.has(index)) selected.delete(index);
      else selected.add(index);
      for (const [i, th] of Array.from(headrow.children).entries()) {
        th.classList.toggle('column-selected', selected.has(i));
        th.querySelector('.column-select').setAttribute('aria-pressed', String(selected.has(i)));
      }
      for (const row of body.children)
        for (const [i, cell] of Array.from(row.children).entries())
          cell.classList.toggle('column-selected', selected.has(i));
      panel.querySelector('[data-copy-column]').disabled = !selected.size;
      message(
        section + '-message',
        selected.size
          ? t`已选中 ${selected.size} 列，可按 Ctrl+C 或点击复制选中列。`
          : t('已取消所有列的选择。'),
        true,
      );
    }
    setupColumns(table, headrow, selectColumn);
    head.append(headrow);
    table.append(head);
    for (const row of rows.slice(0, 200)) {
      const tr = element('tr');
      for (const name of FIELDS) tr.append(element('td', row[name] || ''));
      body.append(tr);
    }
    table.append(body);
    wrap.append(table);
    root.append(wrap);
    // 仅在表头保持焦点时接管复制，单元格中的普通文本选择仍使用浏览器默认行为。
    table.addEventListener('copy', (e) => {
      const selected = result?.selectedColumns;
      if (
        !e.target.classList.contains('column-select') ||
        !selected?.size ||
        !e.clipboardData ||
        window.getSelection()?.isCollapsed === false
      )
        return;
      const fields = FIELDS.filter((_, i) => selected.has(i));
      e.clipboardData.setData('text/plain', serialize(result.rows, '\t', fields));
      e.preventDefault();
      message(section + '-message', t`已复制 ${fields.length} 列。`, true);
    });
    if (!rows.length) root.append(element('p', t('没有结果记录。'), 'empty'));
    $(section + '-count').textContent = description;
    $(section + '-status').textContent =
      (rows.length > 200
        ? t`预览前 200 条，共 ${rows.length} 条；复制和导出包含全部`
        : t`共 ${rows.length} 条记录`) + t('；点击表头选择或取消选择列，拖动边界调整列宽');
    panel.querySelectorAll('[data-copy],[data-export]').forEach((b) => (b.disabled = false));
    panel.querySelector('[data-copy-column]').disabled = true;
  }
  function invalidateRows() {
    result = null;
    $(section + '-result').className = 'empty';
    $(section + '-result').textContent = t('输入已更改，请重新计算。');
    $(section + '-count').textContent = '';
    $(section + '-status').textContent = '';
    $(section)
      .querySelectorAll('[data-copy],[data-export],[data-copy-column]')
      .forEach((b) => (b.disabled = true));
  }

  const root = $(section);
  root.querySelector('[data-copy-column]').addEventListener('click', async () => {
    const { rows, selectedColumns } = result,
      fields = FIELDS.filter((_, i) => selectedColumns.has(i));
    if (fields.length && (await copyText(serialize(rows, '\t', fields))))
      message(section + '-message', t`已复制 ${fields.length} 列。`, true);
  });
  root.querySelectorAll('[data-copy]').forEach((button) =>
    button.addEventListener('click', async () => {
      const sep = button.dataset.copy === 'csv' ? ',' : '\t';
      if (await copyText(serialize(result.rows, sep)))
        message(
          section + '-message',
          button.dataset.copy === 'csv' ? t('已复制 CSV') : t('已复制表格，可粘贴到表格软件'),
          true,
        );
    }),
  );
  root.querySelector('[data-export]').addEventListener('click', () => {
    const { rows, summaryText } = result,
      blob = new Blob(['\ufeff', serialize(exportRows(rows, summaryText), ',')], {
        type: 'text/csv;charset=utf-8',
      }),
      url = URL.createObjectURL(blob),
      a = element('a');
    const date = new Date(),
      stamp =
        [
          date.getFullYear(),
          String(date.getMonth() + 1).padStart(2, '0'),
          String(date.getDate()).padStart(2, '0'),
        ].join('') +
        '_' +
        [date.getHours(), date.getMinutes(), date.getSeconds()]
          .map((x) => String(x).padStart(2, '0'))
          .join('');
    a.href = url;
    a.download =
      (section === 'batch' ? $('operation').value : t('集合结果')) + '_' + stamp + '.csv';
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });

  return {
    render: renderRows,
    invalidate: invalidateRows,
    get hasResults() {
      return result !== null;
    },
  };
}
