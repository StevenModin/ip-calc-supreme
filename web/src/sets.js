import { t } from './i18n.js';
import { quantity, rowOf, fmt, merge } from './ip.js';
import { documentEntries, warning, isSetName, evaluate, completionMatch } from './operations.js';
import { importCsv } from './csv.js';
import { $, element, message, readFile, createResults } from './ui.js';

export function setCounts(items) {
  const count = (v) =>
    items.filter((x) => x.v === v).reduce((n, x) => n + x.end - x.start + 1n, 0n);
  return [quantity(count(4), 4), quantity(count(6), 6)];
}
export function summary(name, items) {
  const [ipv4, ipv6] = setCounts(items);
  return t`集合：${name}\n地址区间：${items.length} 个\nIPv4数量：${ipv4}\nIPv6数量：${ipv6}`;
}

export function initSets() {
  const state = { variables: new Map(), imported: null };
  const results = createResults('sets');
  function showSet(items, label) {
    results.render(items.map(rowOf), t`${items.length} 个区间`, summary(label, items));
  }
  function drawSets() {
    const list = $('sets-list');
    list.replaceChildren();
    if (!state.variables.size) {
      list.append(element('p', t('还没有保存集合。'), 'hint'));
      return;
    }
    for (const [name, items] of state.variables) {
      const item = element('div', undefined, 'set-item'),
        head = element('div', undefined, 'set-item-head'),
        actions = element('div', undefined, 'row');
      const show = element('button', t('查看'), 'btn'),
        del = element('button', t('删除'), 'btn danger');
      show.type = del.type = 'button';
      show.setAttribute('aria-label', t`查看集合 ${name}`);
      del.setAttribute('aria-label', t`删除集合 ${name}`);
      show.addEventListener('click', () => {
        showSet(items, name);
        message('sets-message', '');
      });
      del.addEventListener('click', () => {
        state.variables.delete(name);
        drawSets();
        message('sets-message', t`已删除集合 ${name}。`, true);
      });
      const title = element('div', undefined, 'set-item-title');
      title.append(
        element('span', name, 'set-name'),
        element('span', t`${items.length} 个地址区间`, 'set-intervals'),
      );
      actions.append(show, del);
      head.append(title, actions);
      const stats = element('div', undefined, 'set-stats');
      setCounts(items).forEach((value, index) => {
        const stat = element('div', undefined, 'set-stat');
        stat.append(
          element('span', index ? t('IPv6 数量') : t('IPv4 数量'), 'set-stat-label'),
          element('span', value, 'set-stat-value'),
        );
        stats.append(stat);
      });
      item.append(head, stats);
      list.append(item);
    }
  }
  function setName(inputId) {
    const name = $(inputId).value.trim();
    if (!isSetName(name))
      throw Error(
        t('集合名称须以英文字母或下划线开头，后续只能包含英文字母、数字或下划线，且不能为 v'),
      );
    if (state.variables.has(name)) throw Error(t`集合 ${name} 已存在，不能覆盖；请使用其他名称`);
    return name;
  }
  const expressionInput = $('expression'),
    completionHint = $('expression-completion');
  let completion = null;
  function clearCompletion() {
    completion = null;
    completionHint.hidden = true;
    completionHint.textContent = '';
  }
  expressionInput.addEventListener('input', clearCompletion);
  for (const id of ['expression', 'expression-set-name'])
    $(id).addEventListener('input', () => message('expression-save-message', ''));
  expressionInput.addEventListener('click', clearCompletion);
  expressionInput.addEventListener('blur', clearCompletion);
  expressionInput.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && completion) {
      e.preventDefault();
      clearCompletion();
      return;
    }
    if (
      e.key !== 'Tab' ||
      e.shiftKey ||
      e.ctrlKey ||
      e.altKey ||
      e.metaKey ||
      e.isComposing ||
      expressionInput.selectionStart !== expressionInput.selectionEnd
    )
      return;
    if (
      completion &&
      (completion.value !== expressionInput.value ||
        completion.cursor !== expressionInput.selectionStart)
    )
      clearCompletion();
    if (!completion) {
      const match = completionMatch(
        expressionInput.value,
        expressionInput.selectionStart,
        state.variables.keys(),
      );
      if (
        !match ||
        (match.candidates.length === 1 &&
          expressionInput.value.slice(match.start, match.end) === match.candidates[0])
      )
        return;
      completion = { ...match, index: -1 };
      if (match.candidates.length === 1) {
        e.preventDefault();
        expressionInput.setRangeText(match.candidates[0], match.start, match.end, 'end');
        clearCompletion();
        return;
      }
      let common = match.candidates[0];
      for (const candidate of match.candidates.slice(1))
        while (!candidate.startsWith(common)) common = common.slice(0, -1);
      e.preventDefault();
      expressionInput.setRangeText(common, match.start, match.end, 'end');
      completion.end = match.start + common.length;
      completion.value = expressionInput.value;
      completion.cursor = expressionInput.selectionStart;
      completionHint.textContent = t`候选：${match.candidates.join('、')}。继续按 Tab 依次选择，按 Esc 取消。`;
      completionHint.hidden = false;
      return;
    }
    // 候选项遍历完后让 Tab 正常移出输入框，避免键盘焦点被困住。
    if (completion.index + 1 >= completion.candidates.length) {
      clearCompletion();
      return;
    }
    e.preventDefault();
    completion.index++;
    const candidate = completion.candidates[completion.index];
    expressionInput.setRangeText(candidate, completion.start, completion.end, 'end');
    completion.end = completion.start + candidate.length;
    completion.value = expressionInput.value;
    completion.cursor = expressionInput.selectionStart;
    completionHint.textContent = t`候选 ${completion.index + 1}/${completion.candidates.length}：${candidate}。继续按 Tab 选择，按 Esc 取消。`;
  });
  $('set-input').addEventListener('input', () => (state.imported = null));
  $('set-file').addEventListener('change', (e) =>
    readFile(
      e.target,
      (text, name) => {
        if (/\.csv$/i.test(name)) {
          const items = importCsv(text);
          state.imported = items;
          $('set-input').value = items
            .map((x) =>
              x.start === x.end ? fmt(x.start, x.v) : fmt(x.start, x.v) + '-' + fmt(x.end, x.v),
            )
            .join('\n');
          message('sets-message', t`已从 CSV 导入 ${items.length} 个精确区间，请保存集合。`, true);
        } else {
          state.imported = null;
          $('set-input').value = text;
          message('sets-message', t('已导入 TXT，可编辑后保存。'), true);
        }
      },
      'sets-message',
    ),
  );
  $('set-save').addEventListener('click', () => {
    try {
      const name = setName('set-name'),
        doc = documentEntries($('set-input').value, 'union');
      if (doc.warnings.length) throw Error(doc.warnings.map((w) => warning(w)).join('\n'));
      const items = state.imported || merge(doc.entries.map((e) => e.interval));
      state.variables.set(
        name,
        items.map((x) => ({ ...x })),
      );
      drawSets();
      message('sets-message', '');
    } catch (err) {
      message('sets-message', err.message);
    }
  });
  $('set-calc').addEventListener('click', () => {
    try {
      const items = evaluate($('expression').value, state.variables);
      showSet(items, $('expression').value);
      message('sets-message', t('计算完成。'), true);
    } catch (err) {
      message('sets-message', err.message);
    }
  });
  $('set-save-expression').addEventListener('click', () => {
    try {
      const name = setName('expression-set-name'),
        items = evaluate($('expression').value, state.variables);
      state.variables.set(
        name,
        items.map((x) => ({ ...x })),
      );
      drawSets();
      showSet(items, name);
      message('sets-message', '');
      message('expression-save-message', t('已保存表达式结果：') + name, true);
    } catch (err) {
      message('expression-save-message', err.message);
    }
  });
  drawSets();
}
