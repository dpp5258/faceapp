// ② 面部操（跟练）—— 用 6 个通道（arcade-design.md §10.2）
//
// 屏幕提示一个动作 → 做出并保持 → 进度条填满 → 下一个
// 流程：准备 3 秒 → 动作（超时 20 秒自动跳过并说明）→ 间隔 2 秒 → 下一动作 → 6 个动作 → 结算
// score = round(100 * Σ r_i / 6)，r_i = 到位率（保持够了 = 1.0）

import { createHold, clampScore } from '../shared/judge.js';
import { startGame } from '../shared/session.js';

const $ = (id) => document.getElementById(id);
const canvas = $('stage');
const ctx = canvas.getContext('2d');
const W = canvas.width;
const H = canvas.height;
const progressEl = $('hud-progress');

// ⚠ roll 在 motion.js 里是**弧度**（±radians(28)），不是 −1…1
//   这里用 22/28 作为 |roll| 阈值（等价于 |roll| ≥ radians(22)）
const ROLL_FULL = 28;
const ROLL_THRESHOLD = 22 / ROLL_FULL;

const ACTIONS = [
  { prompt: '张嘴，说啊——', channel: 'jaw', high: 0.6, low: 0.35, holdMs: 2000, dir: 'high' },
  { prompt: '轻轻微笑，别露齿', channel: 'smile', high: 0.5, low: 0.25, holdMs: 3000, dir: 'high' },
  { prompt: '向左转头，看左前方', channel: 'yaw', high: 0.6, low: 0.35, holdMs: 2000, dir: 'low' },
  { prompt: '向右转头，看右前方', channel: 'yaw', high: 0.6, low: 0.35, holdMs: 2000, dir: 'high' },
  { prompt: '抬头看看天花板', channel: 'pitch', high: 0.6, low: 0.35, holdMs: 2000, dir: 'high' },
  { prompt: '把头歪向一边，耳朵靠肩', channel: 'roll', high: ROLL_THRESHOLD, low: 0.5, holdMs: 2000, dir: 'abs' },
];

const PREP_MS = 3000;
const GAP_MS = 2000;
const ACTION_TIMEOUT_MS = 20000;

function normalize(ch) {
  return { ...ch, roll: (ch.roll ?? 0) / (ROLL_FULL * Math.PI / 180) };
}

function create() {
  return {
    idx: 0,
    phase: 'prep',          // prep | act | gap | done
    phaseT: 0,
    hold: null,
    rates: [],
    lastResult: '',
    t: 0,
  };
}

function currentAction(s) {
  return ACTIONS[Math.min(s.idx, ACTIONS.length - 1)];
}

function tick(s, ch, dt, now) {
  s.t += dt;
  s.phaseT += dt;

  if (s.phase === 'gap') {
    if (s.phaseT >= GAP_MS) {
      s.idx += 1;
      if (s.idx >= ACTIONS.length) {
        s.phase = 'done';
        return { done: true };
      }
      s.hold = null;
      s.phase = 'prep';
      s.phaseT = 0;
    }
    return {};
  }

  const a = currentAction(s);
  if (!s.hold) {
    s.hold = createHold({ channel: a.channel, low: a.low, high: a.high, holdMs: a.holdMs, dir: a.dir });
  }

  if (s.phase === 'prep') {
    if (s.phaseT >= PREP_MS) {
      s.phase = 'act';
      s.phaseT = 0;
    }
    return {};
  }

  // act
  const r = s.hold.feed(normalize(ch), dt);
  if (r.done || s.phaseT >= ACTION_TIMEOUT_MS) {
    s.rates.push(Math.max(0, Math.min(1, r.progress)));
    s.lastResult = r.done ? `做到位了 ✓` : `时间到，到位 ${Math.round(r.progress * 100)}%`;
    s.phase = 'gap';
    s.phaseT = 0;
  }
  return {};
}

function scoreNow(s) {
  const sum = s.rates.reduce((a, b) => a + b, 0);
  return Math.round((100 * sum) / ACTIONS.length);
}

function draw(s, ch) {
  ctx.clearRect(0, 0, W, H);
  ctx.fillStyle = '#fff9eb';
  ctx.fillRect(0, 0, W, H);

  const a = currentAction(s);
  ctx.textAlign = 'center';

  // 动作提示
  ctx.fillStyle = '#193e4b';
  ctx.font = 'bold 28px "PingFang SC", "Microsoft YaHei", sans-serif';
  ctx.fillText(s.phase === 'prep' ? '准备…' : a.prompt, W / 2, 130);

  // 第几个动作
  ctx.fillStyle = '#496b76';
  ctx.font = '16px "PingFang SC", "Microsoft YaHei", sans-serif';
  ctx.fillText(`动作 ${Math.min(s.idx + 1, ACTIONS.length)} / ${ACTIONS.length}`, W / 2, 70);

  if (s.phase === 'act' && s.hold) {
    // 进度环
    const p = s.hold.progress;
    const cx = W / 2, cy = 260, r = 64;
    ctx.beginPath();
    ctx.strokeStyle = '#e7dfc9';
    ctx.lineWidth = 14;
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.stroke();

    ctx.beginPath();
    ctx.strokeStyle = '#9bcbbf';
    ctx.lineWidth = 14;
    ctx.arc(cx, cy, r, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * p);
    ctx.stroke();

    ctx.fillStyle = '#193e4b';
    ctx.font = 'bold 22px "PingFang SC", "Microsoft YaHei", sans-serif';
    ctx.fillText(`${Math.round(p * 100)}%`, cx, cy + 8);
  } else if (s.phase === 'gap') {
    ctx.fillStyle = '#496b76';
    ctx.font = '18px "PingFang SC", "Microsoft YaHei", sans-serif';
    ctx.fillText(s.lastResult, W / 2, 260);
  }

  // 底部：当前得分
  ctx.fillStyle = '#496b76';
  ctx.font = '14px "PingFang SC", "Microsoft YaHei", sans-serif';
  ctx.fillText(`当前得分 ${scoreNow(s)}`, W / 2, H - 30);
}

function finish(s) {
  const score = clampScore(scoreNow(s));
  return {
    score,
    raw: { rates: s.rates.map((r) => Math.round(r * 100) / 100) },
    detail: `6 个动作到位率：${s.rates.map((r) => Math.round(r * 100) + '%').join(' / ')}`,
  };
}

startGame({
  game: 'exercise',
  durationMs: 120000,             // 6 个动作（含准备/间隔）的上限；实际由 tick 决定何时结束
  keyboardHint: '空格=张嘴  ←→=转头  ↑↓=抬头低  Q/W=歪头  S=微笑  E=眨眼',
  debugSchedule: (t) => {
    const idx = Math.min(ACTIONS.length - 1, Math.floor(t / 7000));
    const a = ACTIONS[idx];
    const phase = (t % 7000) / 7000;
    if (phase < 0.42) return { [a.channel]: 0 };   // 准备/间隔：不动
    const v = a.dir === 'low' ? -1 : 1;
    return { [a.channel]: a.channel === 'roll' ? 0.95 * v : 0.95 * v };
  },
  create,
  tick,
  draw,
  timerText: (s) => {
    const sec = Math.floor(s.t / 1000);
    return `${String(Math.floor(sec / 60)).padStart(2, '0')}:${String(sec % 60).padStart(2, '0')}`;
  },
  hud: (s, remaining, duration) => {
    const extra = $('hud-extra');
    if (extra) extra.textContent = `动作 ${Math.min(s.idx + 1, ACTIONS.length)} / ${ACTIONS.length}`;
    if (progressEl && s.hold) progressEl.style.width = Math.round(s.hold.progress * 100) + '%';
    const scoreEl = $('hud-score');
    if (scoreEl) scoreEl.textContent = String(scoreNow(s));
  },
  hint: (s) => {
    if (s.phase === 'prep') return `准备：${currentAction(s).prompt}`;
    if (s.phase === 'act') return `${currentAction(s).prompt} —— 保持${Math.round(currentAction(s).holdMs / 1000)}秒`;
    if (s.phase === 'gap') return s.lastResult;
    return '完成';
  },
  finish,
});
