// ④ 眨眼接豆 —— 用 leftBlink / rightBlink（arcade-design.md §10.4）
//
// 3×3 格子随机亮起豆子，眨一下眼接住当前格；亮 1.5s 后熄灭算漏。
// 眨眼是快事件 → 用事件型判定（createEvent），不是保持型。
// 30 秒到。
// score = clamp(round(caught*8 - missed*4), 0, 100)

import { createEvent } from '../shared/judge.js';
import { blinkScore } from '../shared/scoring.js';
import { startGame } from '../shared/session.js';

const $ = (id) => document.getElementById(id);
const canvas = $('stage');
const ctx = canvas.getContext('2d');
const W = canvas.width;
const H = canvas.height;

const DURATION = 30000;
const CELLS = 9;
const GRID_LEFT = 130;
const GRID_TOP = 70;
const CELL = 80;
const GAP = 10;
const DIFFICULTIES = {
  easy: { lifeScale: 1.4, spawnScale: 1.2, description: '豆子亮得更久，留更多时间反应。' },
  standard: { lifeScale: 1, spawnScale: 1, description: '豆子亮起约 1–1.5 秒。' },
  challenge: { lifeScale: 0.8, spawnScale: 0.9, description: '豆子亮起时间更短，出现得也更快。' },
};

function create(profile) {
  return {
    profile,
    t: 0,
    beans: [],          // { cell, left }
    spawnIn: 600,
    caught: 0,
    missed: 0,
    blink: createEvent({
      low: 0.2,
      high: 0.5,
      cooldownMs: 250,
      pick: (ch) => Math.max(ch.leftBlink ?? 0, ch.rightBlink ?? 0),
    }),
    hint: '眨一下眼接住亮起的豆子',
  };
}

function spawn(s) {
  const used = new Set(s.beans.map((b) => b.cell));
  const free = [];
  for (let i = 0; i < CELLS; i += 1) if (!used.has(i)) free.push(i);
  if (!free.length) return;

  const life = Math.max(1000, 1500 - (s.t / DURATION) * 500) * s.profile.lifeScale;
  const count = Math.random() < (0.1 + 0.35 * (s.t / DURATION)) ? 2 : 1;

  for (let n = 0; n < count && free.length; n += 1) {
    const at = Math.floor(Math.random() * free.length);
    const cell = free.splice(at, 1)[0];
    s.beans.push({ cell, left: life, total: life });
  }
}

function tick(s, ch, dt, now) {
  s.t += dt;

  s.spawnIn -= dt;
  if (s.spawnIn <= 0) {
    spawn(s);
    s.spawnIn = Math.max(700, 1150 - (s.t / DURATION) * 300) * s.profile.spawnScale;
  }

  // 眨眼事件
  const fired = s.blink.feed(ch, dt, now).fired;

  // 豆子寿命：必须每帧衰减
  for (const b of s.beans) b.left -= dt;

  const caught = fired && s.beans.length > 0;
  if (caught) {
    // 接住"最紧急"的那一颗
    s.beans.sort((a, b) => a.left - b.left);
    s.beans.shift();
    s.caught += 1;
  }

  const alive = [];
  for (const b of s.beans) {
    if (b.left <= 0) s.missed += 1;
    else alive.push(b);
  }
  s.beans = alive;

  s.hint = caught ? '接住！' : (s.beans.length ? '眨一下眼！' : '等豆子亮起来…');
  return {};
}

function draw(s) {
  ctx.clearRect(0, 0, W, H);
  ctx.fillStyle = '#f6f1f8';
  ctx.fillRect(0, 0, W, H);

  for (let i = 0; i < CELLS; i += 1) {
    const r = Math.floor(i / 3), c = i % 3;
    const x = GRID_LEFT + c * (CELL + GAP);
    const y = GRID_TOP + r * (CELL + GAP);
    ctx.fillStyle = '#e8dff2';
    ctx.strokeStyle = '#cbbadf';
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.roundRect(x, y, CELL, CELL, 14);
    ctx.fill();
    ctx.stroke();
  }

  for (const b of s.beans) {
    const r = Math.floor(b.cell / 3), c = b.cell % 3;
    const cx = GRID_LEFT + c * (CELL + GAP) + CELL / 2;
    const cy = GRID_TOP + r * (CELL + GAP) + CELL / 2;
    const p = Math.max(0, b.left / b.total);

    ctx.shadowColor='#ffbd42';ctx.shadowBlur=22;
    ctx.fillStyle = '#ffb63f';
    ctx.beginPath();
    ctx.arc(cx, cy, 22, 0, Math.PI * 2);
    ctx.fill();
    ctx.shadowBlur=0;
    ctx.fillStyle='#63432e';
    for(const side of [-1,1]){
      ctx.beginPath();ctx.arc(cx+side*7,cy-3,2.6,0,Math.PI*2);ctx.fill();
    }
    ctx.strokeStyle='#63432e';ctx.beginPath();ctx.arc(cx,cy+3,6,0,Math.PI);ctx.stroke();

    ctx.beginPath();
    ctx.strokeStyle = '#193e4b';
    ctx.globalAlpha = 0.6;
    ctx.setLineDash([5, 4]);
    ctx.arc(cx, cy, 28, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * p);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.globalAlpha = 1;
  }

  ctx.fillStyle = '#496b76';
  ctx.font = '14px "PingFang SC", "Microsoft YaHei", sans-serif';
  ctx.textAlign = 'left';
  ctx.fillText(`接住 ${s.caught}   漏掉 ${s.missed}`, 14, H - 18);
}

function finish(s) {
  // 口径见 shared/scoring.js：接住×5 − 漏掉×3，满分 ≈ 命中率 70%
  const score = blinkScore({ caught: s.caught, missed: s.missed });
  return {
    score,
    raw: { caught: s.caught, missed: s.missed },
    detail: `接住 ${s.caught} 颗 · 漏掉 ${s.missed} 颗 · 用时 ${(s.t / 1000).toFixed(0)} 秒`,
  };
}

startGame({
  game: 'blink',
  durationMs: DURATION,
  difficulties: DIFFICULTIES,
  keyboardHint: 'E = 眨眼',
  debugSchedule: (t) => ({
    leftBlink: (t % 1200) < 200 ? 0.9 : 0.02,
    rightBlink: (t % 1200) < 200 ? 0.9 : 0.02,
  }),
  create,
  tick,
  draw,
  hud: (s, remaining, duration) => {
    const scoreEl = $('hud-score');
    if (scoreEl) scoreEl.textContent = String(blinkScore({ caught: s.caught, missed: s.missed }));
    const extra = $('hud-extra');
    if (extra) extra.textContent = `接到 ${s.caught} · 漏掉 ${s.missed}`;
    const bar = $('hud-progress');
    if (bar) bar.style.width = Math.round(((duration - remaining) / duration) * 100) + '%';
  },
  hint: (s) => s.hint,
  finish,
});
