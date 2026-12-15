// 吃苹果与摇头赛车使用左右方向键，眨眼接豆使用 E（或 J）。

import { neutralPose } from '../../studio/motion.js';

export function createKeyboard() {
  const down = new Set();
  const touch = new Set();

  const isTyping = (e) => {
    const t = e.target;
    if (!t) return false;
    const tag = t.tagName;
    return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'BUTTON' ||
      tag === 'A' || t.isContentEditable;
  };

  function onDown(e) {
    if (isTyping(e)) return;
    const k = e.key;
    if (k === 'ArrowLeft' || k === 'ArrowRight') e.preventDefault();
    down.add(k);
  }

  function onUp(e) {
    const k = e.key;
    down.delete(k);
  }

  function onBlur() { down.clear(); touch.clear(); }

  window.addEventListener('keydown', onDown);
  window.addEventListener('keyup', onUp);
  window.addEventListener('blur', onBlur);

  return {
    press(key) { touch.add(key); },
    release(key) { touch.delete(key); },
    channels() {
      const has = (k) => Number(down.has(k) || touch.has(k));
      const blink = has('e') || has('E') || has('j') || has('J') ? 1 : 0;
      return {
        ...neutralPose,
        yaw: has('ArrowRight') - has('ArrowLeft'),
        leftBlink: blink,
        rightBlink: blink,
      };
    },
    dispose() {
      window.removeEventListener('keydown', onDown);
      window.removeEventListener('keyup', onUp);
      window.removeEventListener('blur', onBlur);
    },
  };
}
