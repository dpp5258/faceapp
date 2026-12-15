// ③ 摇头赛车 —— 用 yaw（arcade-design.md §10.3）
//
// 小车由转头控制左右（yaw 是连续量，不需要阈值）；躲障碍 + 吃金币。
// 45 秒到，或撞 3 次。
// score = clamp(round(distance/4 + coins*3), 0, 100)

import { clampScore } from '../shared/judge.js';
import { startGame } from '../shared/session.js';

const $ = (id) => document.getElementById(id);
const canvas = $('stage');
const ctx = canvas.getContext('2d');
const W = canvas.width;
const H = canvas.height;

const DURATION = 45000;
const MAX_CRASH = 3;
const CAR_Y = H - 64;
const ROAD_LEFT = 70;
const ROAD_RIGHT = W - 70;

const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

function create() {
  return {
    t: 0,
    carX: W / 2,
    distance: 0,
    coins: 0,
    crashes: 0,
    objects: [],
    spawnIn: 500,
    roadPhase: 0,
  };
}

function spawnObject(s) {
  const isCoin = Math.random() < 0.35;
  const x = ROAD_LEFT + 30 + Math.random() * (ROAD_RIGHT - ROAD_LEFT - 60);
  s.objects.push({ x, y: -30, type: isCoin ? 'coin' : 'rock' });
}

function tick(s, ch, dt, now) {
  s.t += dt;

  const speed = 1 + 0.15 * Math.floor(s.t / 15000);   // 车速每 15 秒 +15%
  const yaw = clamp(ch.yaw ?? 0, -1, 1);

  // 方向盘：转头 → 横向移动（像素/毫秒）
  s.carX = clamp(s.carX + yaw * 0.42 * dt, ROAD_LEFT + 26, ROAD_RIGHT - 26);

  // 里程（米）
  s.distance += (10 * speed) * dt / 1000;
  s.roadPhase = (s.roadPhase + (0.28 * speed) * dt) % 40;

  // 生成
  s.spawnIn -= dt;
  if (s.spawnIn <= 0) {
    spawnObject(s);
    s.spawnIn = Math.max(280, 620 - (s.t / DURATION) * 240);
  }

  // 移动 + 碰撞
  for (const o of s.objects) {
    o.y += (0.26 * speed) * dt;
    if (o.y > CAR_Y - 34 && o.y < CAR_Y + 34 && Math.abs(o.x - s.carX) < 34) {
      if (o.type === 'rock') s.crashes += 1;
      else s.coins += 1;
      o.hit = true;
    }
  }
  s.objects = s.objects.filter((o) => !o.hit && o.y < H + 30);

  return { done: s.crashes >= MAX_CRASH };
}

function draw(s) {
  // 天空
  ctx.fillStyle = '#eef4f0';
  ctx.fillRect(0, 0, W, H);

  // 路面
  ctx.fillStyle = '#b9c2ae';
  ctx.fillRect(ROAD_LEFT, 0, ROAD_RIGHT - ROAD_LEFT, H);

  ctx.strokeStyle = '#fffaf0';
  ctx.lineWidth = 5;
  ctx.setLineDash([26, 22]);
  ctx.lineDashOffset = -s.roadPhase;
  for (const x of [W / 2 - 60, W / 2 + 60]) {
    ctx.beginPath();
    ctx.moveTo(x, 0);
    ctx.lineTo(x, H);
    ctx.stroke();
  }
  ctx.setLineDash([]);

  // 障碍 / 金币
  for (const o of s.objects) {
    ctx.beginPath();
    if (o.type === 'rock') {
      ctx.fillStyle = '#8d7565';
      ctx.arc(o.x, o.y, 16, 0, Math.PI * 2);
    } else {
      ctx.fillStyle = '#d1ae63';
      ctx.arc(o.x, o.y, 13, 0, Math.PI * 2);
    }
    ctx.fill();
  }

  // 小车
  ctx.save();
  ctx.translate(s.carX, CAR_Y);
  ctx.fillStyle = '#d98185';
  ctx.beginPath();
  ctx.roundRect(-26, -30, 52, 60, 12);
  ctx.fill();
  ctx.fillStyle = '#193e4b';
  ctx.fillRect(-18, -20, 36, 16);
  ctx.fillStyle = '#fffaf0';
  ctx.beginPath();
  ctx.arc(0, -6, 6, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();

  // 文字
  ctx.fillStyle = '#496b76';
  ctx.font = '14px "PingFang SC", "Microsoft YaHei", sans-serif';
  ctx.textAlign = 'left';
  ctx.fillText(`🪙 ${s.coins}   💥 ${s.crashes}`, 14, H - 18);
  ctx.textAlign = 'right';
  ctx.fillText(`${Math.round(s.distance)} m`, W - 14, H - 18);
}

function finish(s) {
  const score = clampScore(s.distance / 4 + s.coins * 3);
  return {
    score,
    raw: { distance: Math.round(s.distance), coins: s.coins, crashes: s.crashes },
    detail: `里程 ${Math.round(s.distance)} 米 · 金币 ${s.coins} · 撞 ${s.crashes} 次`,
  };
}

startGame({
  game: 'dodge',
  durationMs: DURATION,
  keyboardHint: '← → = 左右转',
  debugSchedule: (t) => ({ yaw: Math.sin(t / 700) * 0.9 }),
  create,
  tick,
  draw,
  hud: (s, remaining, duration) => {
    const scoreEl = $('hud-score');
    if (scoreEl) scoreEl.textContent = String(clampScore(s.distance / 4 + s.coins * 3));
    const extra = $('hud-extra');
    if (extra) extra.textContent = `撞 ${s.crashes} 次 · ${Math.round(s.distance)} 米`;
    const bar = $('hud-progress');
    if (bar) bar.style.width = Math.round(((duration - remaining) / duration) * 100) + '%';
  },
  hint: (s) => (s.t < 4000 ? '左右转头控制小车' : '躲开石头，接住金币'),
  finish,
});
