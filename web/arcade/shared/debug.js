// 调试辅助：?debug=1 脚本喂通道；?tune=1 实时读数面板
//
// 用法（每款游戏页）：
//   import { debugEnabled, createDebugFeed, createTunePanel } from '../shared/debug.js';
//   if (debugEnabled()) { 用 createDebugFeed(游戏自己的 schedule) 替代摄像头输入 }

export function debugEnabled() {
  return new URLSearchParams(location.search).has('debug');
}

export function tuneEnabled() {
  return new URLSearchParams(location.search).has('tune');
}

/**
 * 脚本喂通道：schedule(tMs) -> 部分通道对象（缺的补 0）
 * 返回 { update(dtMs), channels(), time }
 */
export function createDebugFeed(schedule) {
  let t = 0;
  return {
    update(dtMs) { t += dtMs; },
    channels() {
      const part = schedule(t) || {};
      return {
        yaw: 0, pitch: 0, roll: 0,
        leftBlink: 0, rightBlink: 0, blink: 0,
        leftBrow: 0, rightBrow: 0, brow: 0,
        jaw: 0, gazeX: 0, gazeY: 0, smile: 0,
        nose: 0, puff: 0, pucker: 0, eyeWide: 0,
        ...part,
      };
    },
    get time() { return t; },
  };
}

/** 实时读数面板（?tune=1） */
export function createTunePanel() {
  if (!tuneEnabled()) return null;

  const el = document.createElement('pre');
  el.id = 'tune-panel';
  el.style.cssText = 'position:fixed;right:12px;bottom:12px;z-index:9999;'
    + 'background:#193e4be6;color:#e9f3ef;font:12px/1.5 ui-monospace,Consolas,monospace;'
    + 'padding:10px 12px;border-radius:10px;margin:0;max-width:260px;white-space:pre-wrap;';
  document.body.appendChild(el);

  const keys = ['yaw', 'pitch', 'roll', 'jaw', 'smile',
    'leftBlink', 'rightBlink', 'blink', 'leftBrow', 'rightBrow', 'brow',
    'nose', 'puff', 'pucker', 'eyeWide', 'gazeX', 'gazeY'];

  return {
    update(pose) {
      const lines = ['?tune=1 实时读数'];
      for (const k of keys) lines.push(k.padEnd(11) + (pose[k] ?? 0).toFixed(3));
      el.textContent = lines.join('\n');
    },
  };
}

/** 调试用通道名（数值为 0..1 时用于面板显示） */
export const DEBUG_HINT = '脚本喂通道（?debug=1）';
