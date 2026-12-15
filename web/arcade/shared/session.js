// 共享"一局"运行环境
//
//   startGame({
//     game: 'apple',            // games.js 里的 id
//     durationMs: 60000,
//     keyboardHint: '空格 = 张嘴',
//     debugSchedule: (t) => ({}),   // ?debug=1 时脚本喂通道
//     create() -> state,
//     tick(state, channels, dt, now) -> { done? },   // 只有 live 时才调用
//     draw(state, channels, now),
//     hud(state, t, durationMs),
//     finish(state) -> { score, raw, detail },
//   })
//
// 负责：输入源选择（摄像头 → 键盘兜底 → 调试）、8 状态文案、计时、结算、记分。

import { openCamera, CAMERA_STATES, SECURE_HINT } from './camera.js';
import { createKeyboard } from './keyboard.js';
import { debugEnabled, createDebugFeed, createTunePanel } from './debug.js';
import { recordPlay } from './store.js';
import { SCORING_VERSION } from '../games.js';

const $ = (id) => document.getElementById(id);

function fmt(ms) {
  const s = Math.max(0, Math.ceil(ms / 1000));
  const m = Math.floor(s / 60);
  return `${String(m).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
}

export function startGame(def) {
  const camEl = $('camera');
  const tagEl = $('camera-state');
  const timerEl = $('hud-timer');
  const hintEl = $('hud-hint');
  const inputEl = $('input-mode');
  const resultEl = $('result');
  const titleEl = $('result-title');
  const detailEl = $('result-detail');
  const bestEl = $('result-best');
  const btnAgain = $('btn-again');

  const tune = createTunePanel();

  let input = null;
  let cameraState = 'off';
  let cameraMessage = '';
  let switchBtn = null;
  let state = null;
  let running = false;
  let over = true;
  let raf = 0;
  let lastNow = 0;
  let t = 0;

  /** 8 状态文案（与工作室一致） */
  function setTag(key, message) {
    const [label, tone, msg] = CAMERA_STATES[key] || ['', 'idle', ''];
    tagEl.textContent = label;
    tagEl.dataset.tone = tone;
    if (message) tagEl.title = message;
    if (message && message !== msg) {
      // 状态消息（如错误原因）只在 hint 里显示，不抢游戏提示
      if (hintEl && !running) hintEl.textContent = message;
    }
  }

  function showResult(res) {
    resultEl.hidden = false;
    titleEl.textContent = `本局 ${res.score} 分`;
    detailEl.textContent = res.detail || '';
    bestEl.textContent = res.isNewBest
      ? `新纪录！最高 ${res.best} 分 · 岛民积分 ${res.arcadePoints}`
      : `最高 ${res.best} 分 · 岛民积分 ${res.arcadePoints}`;
  }

  function endRound() {
    if (!running) return;
    running = false;
    over = true;
    const out = def.finish(state) || {};
    const res = recordPlay({
      game: def.game,
      score: out.score ?? 0,
      raw: out.raw ?? null,
      durationMs: Math.round(t),
      input: input.mode === 'keyboard' ? 'keyboard' : 'camera',
      scoring: SCORING_VERSION,
      at: new Date().toISOString(),
    });
    showResult({
      score: Math.max(0, Math.min(100, Math.round(out.score ?? 0))),
      detail: out.detail || '',
      isNewBest: Boolean(res.ok && res.isNewBest),
      best: res.best ?? 0,
      arcadePoints: res.arcadePoints ?? 0,
    });
  }

  function startRound() {
    if (!input) return;
    state = def.create();
    t = 0;
    over = false;
    resultEl.hidden = true;
    running = true;
    lastNow = performance.now();
    cancelAnimationFrame(raf);
    raf = requestAnimationFrame(loop);
  }

  function loop(now) {
    raf = requestAnimationFrame(loop);
    if (!input) return;

    const dt = Math.min(90, now - lastNow);
    lastNow = now;

    if (input.tick) input.tick(dt);

    const ch = input.channels();
    if (tune) tune.update(ch);

    const paused = input.mode === 'camera' && cameraState !== 'live';

    if (running && !paused) {
      if (t < def.durationMs) t += dt;
      const r = def.tick(state, ch, dt, now, input);
      if (r && r.done) { endRound(); }
      else if (t >= def.durationMs) { endRound(); }
    }

    if (def.draw) def.draw(state, ch, now, dt);
    if (def.hud) def.hud(state, Math.max(0, def.durationMs - t), def.durationMs);

    if (timerEl) {
      timerEl.textContent = def.timerText
        ? def.timerText(state, t, def.durationMs)
        : fmt(def.durationMs - t);
    }
    if (hintEl && def.hint) hintEl.innerHTML = def.hint(state);
  }

  function setSwitchLabel() {
    if (!switchBtn || !input) return;
    switchBtn.textContent = (input.mode === 'camera') ? '改成键盘玩' : '用摄像头玩';
  }

  function useKeyboard() {
    const kb = createKeyboard();
    input = { mode: 'keyboard', channels: () => kb.channels(), ready: true, dispose: () => kb.dispose() };
    inputEl.textContent = '输入模式：键盘 · ' + (def.keyboardHint || '')
      + (cameraMessage ? `　（摄像头不可用：${cameraMessage}）` : '');
    tagEl.textContent = '键盘模式';
    tagEl.dataset.tone = 'idle';
    setSwitchLabel();
    startRound();
  }

  async function startCameraInput() {
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
      cameraMessage = SECURE_HINT;
      setTag('error', cameraMessage);
      useKeyboard();
      return;
    }

    cameraMessage = '';
    setTag('off');
    input = { mode: 'camera', channels: () => ({}), dispose: () => {} };
    setSwitchLabel();

    try {
      const cam = await openCamera({
        video: camEl,
        onState: (s, msg) => {
          cameraState = s;
          if (msg) cameraMessage = msg;
          setTag(s, msg);
          if (s === 'error') {
            inputEl.textContent = `输入模式：摄像头不可用（${cameraMessage || '未知原因'}）· 点下面按钮可切键盘`;
          }
          if (s === 'live' && !running && over) startRound();
        },
      });
      input = {
        mode: 'camera',
        channels: () => cam.channels(),
        mouth: () => cam.mouth(),
        dispose: () => cam.close(),
      };
      inputEl.textContent = '输入模式：摄像头 · 校准后自动开始';
    } catch (err) {
      if (!cameraMessage) {
        cameraMessage = err && err.message === 'insecure-context'
          ? SECURE_HINT
          : '摄像头或动作捕捉暂时无法使用。';
      }
      setTag('error', cameraMessage);
      input = null;
      useKeyboard();
    }
  }

  function stopInput() {
    cancelAnimationFrame(raf);
    running = false;
    over = true;
    input?.dispose?.();
    input = null;
  }

  function switchInput() {
    if (!input) return;
    const wasKeyboard = input.mode === 'keyboard';
    stopInput();
    if (wasKeyboard) startCameraInput();
    else useKeyboard();
  }

  function setupInput() {
    if (debugEnabled()) {
      const feed = createDebugFeed(def.debugSchedule);
      input = { mode: 'debug', channels: () => feed.channels(), tick: (dt) => feed.update(dt), ready: true };
      inputEl.textContent = '输入模式：调试（?debug=1 脚本喂通道）';
      tagEl.textContent = '调试模式';
      tagEl.dataset.tone = 'idle';
      startRound();
      return;
    }

    // URL 强制选择：?input=keyboard / ?input=camera
    const forced = new URLSearchParams(location.search).get('input');
    if (forced === 'keyboard') {
      useKeyboard();
      return;
    }

    startCameraInput();
  }

  if (!debugEnabled()) {
    switchBtn = document.createElement('button');
    switchBtn.type = 'button';
    switchBtn.className = 'btn';
    switchBtn.id = 'btn-switch';
    switchBtn.addEventListener('click', switchInput);
    inputEl.insertAdjacentElement('afterend', switchBtn);
  }

  btnAgain?.addEventListener('click', () => startRound());

  window.addEventListener('pagehide', () => {
    cancelAnimationFrame(raf);
    input?.dispose?.();
  });

  setupInput();
}
