// 键盘兜底（不是可选项，是必须 —— 局域网 http 下摄像头打不开）
//
// 通道 → 按键（arcade-design.md §8.4）：
//   jaw 张嘴     空格
//   yaw 转头     ←  →
//   leftBlink 眨眼  E（或 J）—— 右眼同按（眨眼是两个通道）
//   smile 微笑   S
//   pitch 抬头低头 ↑  ↓
//   roll 歪头    Q  W

import { neutralPose } from '../../studio/motion.js';

const CODE_LABELS = {
  key: '键盘',
};

export function createKeyboard() {
  const down = new Set();

  const isTyping = (e) => {
    const t = e.target;
    if (!t) return false;
    const tag = t.tagName;
    return tag === 'INPUT' || tag === 'TEXTAREA' || t.isContentEditable;
  };

  function onDown(e) {
    if (isTyping(e)) return;
    const k = e.key;
    if (k === ' ' || k.startsWith('Arrow')) e.preventDefault();
    down.add(k);
    // 眨眼是"按一下"——防止长按不停触发由 judge 的 cooldown 处理
    if (k === 'e' || k === 'E' || k === 'j' || k === 'J') down.add('Blink');
  }

  function onUp(e) {
    const k = e.key;
    down.delete(k);
    if (k === 'e' || k === 'E' || k === 'j' || k === 'J') down.delete('Blink');
  }

  function onBlur() { down.clear(); }

  window.addEventListener('keydown', onDown);
  window.addEventListener('keyup', onUp);
  window.addEventListener('blur', onBlur);

  return {
    label: CODE_LABELS.key,
    channels() {
      const has = (k) => (down.has(k) ? 1 : 0);
      const blink = has('e') || has('E') || has('j') || has('J') ? 1 : 0;
      return {
        ...neutralPose,
        jaw: has(' ') ? 1 : 0,
        yaw: has('ArrowRight') - has('ArrowLeft'),
        pitch: has('ArrowUp') - has('ArrowDown'),
        roll: (has('w') || has('W') ? 1 : 0) - (has('q') || has('Q') ? 1 : 0),
        smile: has('s') || has('S') ? 1 : 0,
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
