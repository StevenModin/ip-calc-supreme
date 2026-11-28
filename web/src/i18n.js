import messages from './locales/zh-CN.js';
// Interpolate after lookup: user values never become translation keys.
export function t(key, ...values) {
  if (!Array.isArray(key)) return messages[key] ?? key;
  key = key.map((s, i) => s + (i < values.length ? `{${i}}` : '')).join('');
  return (messages[key] ?? key).replace(/\{(\d+)\}/g, (_, i) => String(values[i]));
}
export function localizeDocument(root = document, dictionary = messages) {
  const walker = root.createTreeWalker(root, 4);
  while (walker.nextNode()) {
    const node = walker.currentNode;
    if (node.parentElement?.closest('script, style')) continue;
    const key = node.textContent.trim().replace(/\s+/g, ' ');
    if (dictionary[key])
      node.textContent = node.textContent.replace(/\S[\s\S]*\S|\S/, dictionary[key]);
  }
  for (const el of root.querySelectorAll('*'))
    for (const attr of ['title', 'aria-label', 'placeholder'])
      if (el.hasAttribute(attr))
        el.setAttribute(attr, dictionary[el.getAttribute(attr)] ?? el.getAttribute(attr));
  root.documentElement.lang = dictionary['超级IP地址计算器'] ? 'en' : 'zh-CN';
}
