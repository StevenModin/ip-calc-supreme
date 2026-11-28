import { localizeDocument } from './i18n.js';
import { initShell } from './ui.js';
import { initSingle } from './single.js';
import { initBatch } from './batch.js';
import { initSets } from './sets.js';

export function initApp() {
  localizeDocument();
  initShell();
  initSingle();
  initBatch();
  initSets();
}

// 构建工具会将入口移到 head；内联普通脚本须等页面节点就绪再绑定事件。
if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', initApp, { once: true });
} else {
  initApp();
}
