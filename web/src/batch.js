import { t } from './i18n.js';
import {
  documentGroups,
  documentEntries,
  calculate,
  batchRows,
  batchSummary,
} from './operations.js';
import { $, message, readFile, createResults } from './ui.js';

export function initBatch() {
  const results = createResults('batch');
  function updateBatchHint() {
    const op = $('operation').value,
      dual = op === 'intersect' || op === 'diff';
    const descriptions = {
      query: t('按输入顺序查询，保留重复项；无效行在原位置显示原因。'),
      union: t('合并重复、重叠及相邻地址；无效行跳过并在结果中报告。'),
      intersect: t('找出 A、B 共有的地址；每组至少需要一条有效地址，无效行跳过并报告。'),
      diff: t(
        '默认从 A 中扣除 B；若 A 完全包含于 B 且两者不相等，自动改算 B 减 A。两组均须有有效地址；跳过无效行前会请你确认。',
      ),
    };
    const actions = {
      query: t('开始查询'),
      union: t('计算并集'),
      intersect: t('计算交集'),
      diff: t('计算差集'),
    };
    $('batch-b-field').hidden = !dual;
    $('batch-a-label').textContent = dual ? t('A 集合') : t('地址列表');
    $('batch-file-label').textContent = dual ? t('导入 A 集合 TXT') : t('导入 TXT');
    $('batch-operation-hint').textContent = descriptions[op];
    $('batch-run').textContent = actions[op];
    $('batch-clear').textContent = dual ? t('清空 A、B') : t('清空输入');
    $('batch-input').placeholder = dual
      ? t('每行粘贴一条 A 集合地址或网段')
      : t('每行粘贴一条地址或网段');
  }
  $('operation').addEventListener('change', () => {
    updateBatchHint();
    results.invalidate();
    message('batch-message', '');
  });
  for (const id of ['batch-input', 'batch-b-input'])
    $(id).addEventListener('input', () => {
      if (results.hasResults) results.invalidate();
    });
  $('batch-clear').addEventListener('click', () => {
    $('batch-input').value = '';
    if (!$('batch-b-field').hidden) $('batch-b-input').value = '';
    results.invalidate();
    message('batch-message', '');
    $('batch-input').focus();
  });
  $('batch-run').addEventListener('click', () => {
    try {
      const op = $('operation').value,
        dual = op === 'intersect' || op === 'diff',
        doc = dual
          ? documentGroups($('batch-input').value, $('batch-b-input').value)
          : documentEntries($('batch-input').value, op);
      if (dual) {
        for (const group of ['A', 'B'])
          if (!doc.entries.some((e) => e.group === group))
            throw Error(t`${group} 集合没有有效地址`);
      }
      if (
        op === 'diff' &&
        doc.warnings.length &&
        !window.confirm(
          t`有 ${doc.warnings.length} 条无效输入。跳过后计算差集可能改变结果，是否继续？`,
        )
      )
        return;
      const result = calculate(doc, op),
        rows = batchRows(doc, op, result);
      results.render(rows, t`${result.items.length} 条结果`, batchSummary(doc, op, result));
      message(
        'batch-message',
        (doc.warnings.length
          ? t`有 ${doc.warnings.length} 条无效输入，详情见表格。`
          : t('计算完成。')) + (op === 'diff' ? t(' 实际运算：') + result.actual : ''),
        true,
      );
    } catch (err) {
      message('batch-message', err.message);
    }
  });
  $('batch-file').addEventListener('change', (e) =>
    readFile(
      e.target,
      (text) => {
        $('batch-input').value = text;
        if (results.hasResults) results.invalidate();
        message('batch-message', t('已导入文件，可编辑后计算。'), true);
      },
      'batch-message',
    ),
  );
  $('batch-b-file').addEventListener('change', (e) =>
    readFile(
      e.target,
      (text) => {
        $('batch-b-input').value = text;
        if (results.hasResults) results.invalidate();
        message('batch-message', t('已导入 B 集合，可编辑后计算。'), true);
      },
      'batch-message',
    ),
  );

  updateBatchHint();
}
