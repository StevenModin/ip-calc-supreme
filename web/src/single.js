import { t } from './i18n.js';
import { fmt, cover, cidrs, quantity, parse } from './ip.js';
import { $, element, message, copyText } from './ui.js';

export function singleDetails(i, mode = i.v === 4 ? $('mode4').value : $('mode6').value) {
  const f = (n) => fmt(n, i.v, mode),
    c = cover(i),
    exact = c.start === i.start && c.end === i.end;
  if (!exact) {
    // 链接始终使用标准地址查询，显示文本则继续遵循用户选择的格式。
    const linkFor = (n) => ({
      text: f(n.start) + '/' + n.prefix,
      query: fmt(n.start, i.v) + '/' + n.prefix,
    });
    const covering = linkFor(c),
      contained = cidrs(i).map(linkFor);
    return [
      [t('输入范围'), f(i.start) + '-' + f(i.end)],
      [t('起始IP'), f(i.start)],
      [t('终止IP'), f(i.end)],
      [t('总数'), quantity(i.end - i.start + 1n, i.v)],
      [t('最小可覆盖它的CIDR网段'), covering.text, [covering]],
      [t('包含的CIDR网段'), contained.map((link) => link.text).join('\n'), contained],
    ];
  }
  const count = i.end - i.start + 1n,
    usable = count < 3n ? count : count - (i.v === 4 ? 2n : 1n),
    host = i.range ? i.start : i.host;
  const rows = [
    ['CIDR', f(host) + '/' + c.prefix],
    [t('范围'), f(i.start) + '-' + f(i.end)],
    [t('起始IP'), f(i.start)],
    [t('终止IP'), f(i.end)],
    [t('可用数/总数'), quantity(usable, i.v) + ' / ' + quantity(count, i.v)],
    [t('网络地址'), f(i.start)],
    [t('约定网关'), f(i.start + (count === 1n ? 0n : 1n))],
  ];
  if (i.v === 4) rows.push([t('广播地址'), f(i.end)]);
  if (i.v === 4) {
    const mask = (1n << BigInt(32 - c.prefix)) - 1n;
    rows.push(
      [t('掩码'), f(host) + ' ' + f(0xffffffffn ^ mask)],
      [t('反掩码'), f(host) + ' ' + f(mask)],
    );
  }
  return rows;
}
export function renderSingle(interval) {
  if (!interval) return;
  const details = singleDetails(interval),
    target = $('single-result');
  $('single-family').textContent = 'IPv' + interval.v;
  target.className = '';
  target.replaceChildren();
  const table = element('table', undefined, 'detail'),
    body = element('tbody');
  for (const [label, value, links] of details) {
    const tr = element('tr'),
      name = element('td', label),
      cell = element('td'),
      action = element('td');
    if (links) {
      links.forEach((link, index) => {
        if (index) cell.append(document.createElement('br'));
        const anchor = element('a', link.text);
        anchor.href = '#';
        anchor.setAttribute('aria-label', t('查询 ') + link.query);
        anchor.addEventListener('click', (e) => {
          e.preventDefault();
          $('single-input').value = link.query;
          $('single-form').requestSubmit();
        });
        cell.append(anchor);
      });
    } else cell.textContent = value;
    const button = element('button', t('复制'), 'btn');
    button.type = 'button';
    button.setAttribute('aria-label', t('复制') + label);
    button.addEventListener('click', async () => {
      if (await copyText(value)) message('single-message', t('已复制') + label, true);
    });
    action.append(button);
    tr.append(name, cell, action);
    body.append(tr);
  }
  table.append(body);
  target.append(table);
  $('copy-single').disabled = false;
}
// 同页浏览器历史同时支持页面按钮、浏览器返回/前进以及鼠标侧键；不允许时回退到页面内历史。
export function createSingleHistory(onNavigate, browser = window) {
  const session = Date.now().toString(36) + Math.random().toString(36).slice(2);
  let entries = [],
    position = -1,
    browserHistoryEnabled = true;
  function entry(index, query) {
    const current = browser.history.state;
    return {
      ...(current && typeof current === 'object' ? current : {}),
      __netCalcSingleHistory: { session, index, query },
    };
  }
  function navigate(index) {
    position = index;
    onNavigate(index < 0 ? null : entries[index], index > 0);
  }
  try {
    browser.history.replaceState(entry(-1, null), '');
  } catch {
    browserHistoryEnabled = false;
  }
  browser.addEventListener('popstate', (e) => {
    const item = e.state?.__netCalcSingleHistory;
    if (
      item?.session === session &&
      item.index >= -1 &&
      item.index < entries.length &&
      (item.index < 0 || entries[item.index] === item.query)
    )
      navigate(item.index);
  });
  return {
    push(query) {
      if (position >= 0 && entries[position] === query) {
        navigate(position);
        return;
      }
      entries = entries.slice(0, position + 1);
      entries.push(query);
      if (browserHistoryEnabled) {
        try {
          browser.history.pushState(entry(entries.length - 1, query), '');
        } catch {
          browserHistoryEnabled = false;
        }
      }
      navigate(entries.length - 1);
    },
    back() {
      if (position <= 0) return;
      if (browserHistoryEnabled) browser.history.back();
      else navigate(position - 1);
    },
  };
}

export function initSingle() {
  let current = null;
  $('single-form').addEventListener('submit', (e) => {
    e.preventDefault();
    try {
      const query = $('single-input').value.trim();
      parse(query);
      singleHistory.push(query);
    } catch (err) {
      message('single-message', err.message);
    }
  });
  const singleHistory = createSingleHistory((query, hasPrevious) => {
    $('single-input').value = query || '';
    $('single-back').disabled = !hasPrevious;
    if (query === null) {
      current = null;
      $('single-family').textContent = '';
      $('single-result').className = 'empty';
      $('single-result').textContent = t('输入地址后，结果会显示在这里。');
      $('copy-single').disabled = true;
    } else {
      current = parse(query);
      renderSingle(current);
    }
    message('single-message', '');
  });
  $('single-back').addEventListener('click', () => singleHistory.back());
  for (const id of ['mode4', 'mode6'])
    $(id).addEventListener('change', () => renderSingle(current));
  $('single-clear').addEventListener('click', () => {
    $('single-input').value = '';
    current = null;
    $('single-family').textContent = '';
    $('single-result').className = 'empty';
    $('single-result').textContent = t('输入地址后，结果会显示在这里。');
    $('copy-single').disabled = true;
    $('single-back').disabled = true;
    message('single-message', '');
    $('single-input').focus();
  });
  $('copy-single').addEventListener('click', async () => {
    if (
      current &&
      (await copyText(
        singleDetails(current)
          .map(([label, value]) => [label, value].join('\t'))
          .join('\r\n'),
      ))
    )
      message('single-message', t('已复制全部结果'), true);
  });
}
