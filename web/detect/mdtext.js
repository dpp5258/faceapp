/* 极简 Markdown 渲染 — web/detect/mdtext.js
 *
 * 为什么需要：模型返回的建议是 Markdown（`- 要点`、`**加粗**`、`### 小标题`），
 * 而后端是**原样落库**的（`suggestion` 字段里就是这些记号）。以前前端只
 * `replace(/^#{1,6}[ \t]+/gm,'')` 去掉 `#`，于是 `**` 和 `- ` 直接显示成符号 ——
 * 用户看到的就是「**优先重拍**：…」。
 *
 * 这里只做三件事，其余的记号保持原样：
 *   1. `- ` / `* ` / `• ` 开头的行 → `<ul><li>`
 *   2. `#`~`######` 开头的行   → 粗体小标题
 *   3. 行内 `**文字**`          → `<strong>`
 *
 * ⚠️ **绝不用 innerHTML**：模型文本是不可信输入，一律走 createElement +
 * textContent 逐段构造，所以即使模型吐出 `<script>` 也只会当普通文字显示。
 */
(function () {
  'use strict';

  function appendInline(parent, text) {
    var parts = String(text || '').split(/(\*\*[^*]+\*\*)/g);
    for (var i = 0; i < parts.length; i++) {
      var part = parts[i];
      if (!part) continue;
      var bold = /^\*\*([^*]+)\*\*$/.exec(part);
      if (bold) {
        var strong = document.createElement('strong');
        strong.textContent = bold[1];
        parent.appendChild(strong);
      } else {
        parent.appendChild(document.createTextNode(part));
      }
    }
  }

  /**
   * 把一段 Markdown 文本渲染进 el（会清空 el 原有内容）。
   * @param {Element} el 目标容器（建议是 div / li）
   * @param {string} text 原始文本（可以含 `## suggestion` 之类的标题残留）
   */
  function render(el, text) {
    if (!el) return el;
    el.replaceChildren();
    var lines = String(text == null ? '' : text).split(/\r?\n/);
    var list = null;
    for (var i = 0; i < lines.length; i++) {
      var line = lines[i].replace(/\s+$/, '');
      if (!line.trim()) { list = null; continue; }

      var bullet = /^\s*[-*•]\s+(.*)$/.exec(line);
      if (bullet) {
        if (!list) {
          list = document.createElement('ul');
          list.className = 'md-list';
          el.appendChild(list);
        }
        var li = document.createElement('li');
        appendInline(li, bullet[1]);
        list.appendChild(li);
        continue;
      }
      list = null;

      var heading = /^\s*#{1,6}\s+(.*)$/.exec(line);
      var block = document.createElement('p');
      block.className = heading ? 'md-heading' : 'md-line';
      appendInline(block, heading ? heading[1] : line.trim());
      el.appendChild(block);
    }
    return el;
  }

  /** 渲染成纯文本（流式预览用：** 还没配对时不要闪出星号）。 */
  function toPlain(text) {
    return String(text == null ? '' : text)
      .replace(/^[ \t]*#{1,6}[ \t]+/gm, '')
      .replace(/^[ \t]*[-*•][ \t]+/gm, '· ')
      .replace(/\*\*/g, '');
  }

  window.SkinIsland = window.SkinIsland || {};
  window.SkinIsland.mdtext = { render: render, toPlain: toPlain };
})();
