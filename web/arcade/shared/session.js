import { openCamera, CAMERA_STATES } from './camera.js';
import { createKeyboard } from './keyboard.js';
import { debugEnabled, createDebugFeed, createTunePanel } from './debug.js';
import { recordPlay, completeVisit } from './store.js';
import { offerDiary } from './diary.js';
import { findGame, SCORING_VERSION } from '../games.js';

const $ = id => document.getElementById(id);

function formatTime(ms) {
  const seconds = Math.ceil(ms / 1000);
  return [Math.floor(seconds / 60), seconds % 60]
    .map(value => String(value).padStart(2, '0')).join(':');
}

function addTouchControls(box, controls, keyboard) {
  box.replaceChildren();
  for (const [key, label] of controls) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'btn';
    button.textContent = label;
    button.addEventListener('pointerdown', event => {
      event.preventDefault();
      button.setPointerCapture(event.pointerId);
      keyboard.press(key);
    });
    for (const type of ['pointerup', 'pointercancel', 'lostpointercapture']) {
      button.addEventListener(type, () => keyboard.release(key));
    }
    button.addEventListener('click', event => {
      if (event.detail !== 0) return;
      keyboard.press(key);
      setTimeout(() => keyboard.release(key), 180);
    });
    box.append(button);
  }
}

// The game owns its rules and drawing. This module owns controls, timing and results.
export function startGame(def) {
  const video = $('camera');
  const tag = $('camera-state');
  const timer = $('hud-timer');
  const hint = $('hud-hint');
  const status = $('input-mode');
  const setup = $('game-setup');
  const panel = $('game-panel');
  const controls = $('game-controls');
  const result = $('result');
  const stop = $('stop-round');
  const cameraButton = $('use-camera');
  const levels = [...document.querySelectorAll('[data-level]')];
  const difficultyNote = $('difficulty-description');
  const difficultyLabel = $('active-difficulty');
  const tune = createTunePanel();
  const game = findGame(def.game);
  const cameraFallback = game.controls ? ' 也可以用键盘或屏幕按键玩。' : '';

  let controller;
  let input;
  let state;
  let mode;
  let cameraState;
  let difficulty = 'standard';
  let elapsed = 0;
  let previous = 0;
  let frame = 0;

  function describeDifficulty(selected) {
    difficulty = selected;
    for (const button of levels) button.setAttribute('aria-pressed', String(button.dataset.level === selected));
    const scoring = selected === 'standard' ? '计入岛民积分。' : '本局分数仅在结算页显示。';
    difficultyNote.textContent = def.difficulties[selected].description + scoring;
  }

  function cleanup() {
    cancelAnimationFrame(frame);
    frame = 0;
    controller?.abort();
    controller = null;
    input?.dispose?.();
    input = null;
    state = null;
    const stage = $('stage');
    stage.getContext('2d').clearRect(0, 0, stage.width, stage.height);
  }

  function showSetup(message = '', focus = false) {
    cleanup();
    setup.hidden = false;
    result.hidden = true;
    panel.hidden = true;
    stop.hidden = true;
    status.textContent = message;
    $('hud-score').textContent = '0';
    if (focus) cameraButton.focus();
  }

  function finish() {
    const out = def.finish(state);
    const score = Math.max(0, Math.min(100, Math.round(out.score ?? 0)));
    const countsForPoints = difficulty === 'standard' && mode !== 'debug';
    const stats = countsForPoints ? recordPlay({
      game: def.game, score, raw: out.raw, durationMs: Math.round(elapsed),
      input: mode, scoring: SCORING_VERSION,
    }) : null;
    const bonus = mode === 'debug' ? 0 : completeVisit(def.game);
    if (mode !== 'debug') window.SkinIsland?.detectApi?.officeEvent?.('play_' + def.game);
    $('visit-bonus').hidden = !bonus;
    $('visit-bonus').textContent = bonus ? '今日游园任务完成，获得 ' + bonus + ' 颗游园星' : '';
    if (stats) $('personal-best').textContent = '最高 ' + stats.best + ' 分';
    if (def.game === 'exercise') {
      const breakdown = $('action-results');
      breakdown.hidden = false;
      breakdown.replaceChildren();
      document.querySelectorAll('.action-list li').forEach((item, i) => {
        const row = document.createElement('span');
        row.textContent = item.lastChild.textContent;
        const percent = document.createElement('b');
        percent.textContent = Math.round(100 * (state.rates[i] || 0)) + '%';
        row.append(percent);
        breakdown.append(row);
      });
    }
    if (def.game === 'exercise' && mode === 'camera') {
      offerDiary($('diary-action'), state.rates, Math.round(elapsed / 1000), difficultyLabel.textContent);
    }
    cleanup();
    panel.hidden = true;
    stop.hidden = true;
    status.textContent = '';
    $('result-title').textContent = `本局 ${score} 分`;
    $('result-detail').textContent = difficultyLabel.textContent + ' · ' +
      (def.game === 'exercise' ? '各动作到位率' : out.detail);
    $('result-best').textContent = stats
      ? `${stats.isNewBest ? '新纪录！ ' : ''}最高 ${stats.best} 分 · 岛民积分 ${stats.arcadePoints}`
      : mode === 'debug' ? '调试成绩不计入积分。' : '本局分数不计入岛民积分。';
    result.hidden = false;
    $('result-title').focus();
  }

  function loop(now) {
    const dt = Math.min(90, Math.max(0, now - previous));
    previous = now;
    input.tick?.(dt);
    const channels = input.channels();
    tune?.update(channels);
    const canPlay = !document.hidden && (mode !== 'camera' || cameraState === 'live');
    let done = false;
    if (canPlay) {
      elapsed += dt;
      done = Boolean(def.tick(state, channels, dt, now, input)?.done) || elapsed >= def.durationMs;
    }
    const remaining = Math.max(0, def.durationMs - elapsed);
    def.draw?.(state, channels, now, dt);
    def.hud?.(state, remaining, def.durationMs);
    const timeText = def.timerText?.(state, elapsed, def.durationMs) ?? formatTime(remaining);
    if (timer.textContent !== timeText) timer.textContent = timeText;
    const hintText = canPlay ? (def.hint?.(state) || '') : '游戏已暂停';
    if (hint.textContent !== hintText) hint.textContent = hintText;
    if (done) finish();
    else frame = requestAnimationFrame(loop);
  }

  function beginRound() {
    state = def.create(def.difficulties?.[difficulty]);
    elapsed = 0;
    previous = performance.now();
    frame = requestAnimationFrame(loop);
  }

  async function start(selected) {
    if (selected === 'keyboard' && !game.controls) return;
    cleanup();
    mode = selected;
    $('diary-action').replaceChildren();
    $('diary-action').hidden = true;
    difficultyLabel.hidden = !def.difficulties;
    difficultyLabel.textContent = levels.find(button => button.dataset.level === difficulty).textContent;
    setup.hidden = true;
    result.hidden = true;
    panel.hidden = false;
    panel.dataset.input = selected;
    if (controls) controls.hidden = selected !== 'keyboard';
    stop.hidden = false;
    $('hud-score').textContent = '0';
    $('hud-extra').textContent = '';
    $('hud-progress').style.width = '0';
    timer.textContent = '';
    hint.textContent = '';

    if (selected === 'debug') {
      const feed = createDebugFeed(time => def.debugSchedule(time, state));
      input = { mode, channels: feed.channels, tick: feed.update };
      tag.textContent = '调试模式';
      status.textContent = '调试模式';
      beginRound();
      return;
    }
    if (selected === 'keyboard') {
      const keyboard = createKeyboard();
      input = { mode, channels: keyboard.channels, dispose: keyboard.dispose };
      addTouchControls(controls, game.controls, keyboard);
      tag.textContent = '按键模式';
      status.textContent = def.keyboardHint;
      $('stage').focus({ preventScroll: true });
      beginRound();
      return;
    }

    const request = new AbortController();
    let message = '';
    controller = request;
    status.textContent = '正在开启摄像头…';
    try {
      input = await connectCamera(request);
    } catch {
      if (!request.signal.aborted) {
        showSetup((message || CAMERA_STATES.error[2]) + cameraFallback, true);
      }
    }

    async function connectCamera(request) {
      const camera = await openCamera({
        video,
        signal: request.signal,
        onState(next, detail) {
          if (request.signal.aborted) return;
          cameraState = next;
          const [label, tone, description] = CAMERA_STATES[next];
          message = detail || description;
          tag.textContent = label;
          tag.dataset.tone = tone;
          status.textContent = message;
          if (next === 'live' && !state) beginRound();
          if (next === 'error' && input) showSetup(message + cameraFallback, true);
        },
      });
      request.signal.throwIfAborted();
      return { mode: 'camera', channels: camera.channels, mouth: camera.mouth };
    }
  }

  cameraButton.addEventListener('click', () => start('camera'));
  if (def.difficulties) {
    $('difficulty-options').hidden = false;
    levels.forEach(button => button.addEventListener('click', () => describeDifficulty(button.dataset.level)));
    describeDifficulty(difficulty);
  }
  $('use-keyboard')?.addEventListener('click', () => start('keyboard'));
  $('btn-again').addEventListener('click', () => start(mode));
  $('change-mode').addEventListener('click', () => showSetup('', true));
  stop.addEventListener('click', () => showSetup('已退出本局。', true));
  document.addEventListener('visibilitychange', () => {
    previous = performance.now();
    if (!document.hidden && video.srcObject && video.paused) video.play().catch(() => {});
  });
  window.addEventListener('pagehide', () => showSetup());
  if (debugEnabled()) start('debug');
  else if (game.controls && new URLSearchParams(location.search).get('input') === 'keyboard') start('keyboard');
}
