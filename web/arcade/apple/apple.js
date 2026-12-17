// ① 吃苹果 —— 按仓库旧实现（features/eat_apple/，7ba32ba 删除前的版本）
//
// 旧算法（2026-12-03 前的 features/eat_apple）：
//   · 苹果从画面上方随机 x 落下，每 45 帧一个（≈1.5 s @30fps）
//   · 每帧 y += 6（800×600 画面，≈180 px/s）
//   · 嘴角 mouth_left/mouth_right = 脸框 (x+0.3w, y+0.75h) / (x+0.7w, y+0.75h)
//   · 碰撞：苹果中心到「嘴角线段」的距离 < 苹果半径 40 + 嘴厚 15  → 吃到，score += 1
//   · 掉出屏幕 → lives -= 1；lives 0 → game over
//   · 没有任何「张嘴」判定
//
// 本例用 MediaPipe 的 61/291 号（真实嘴角）代替 YuNet 脸框推算；其余数值同比例换算到 0..1
// （800×600 → 归一化：40/600=0.0667 半径、15/600=0.025 容差、6/600*30=0.30/秒 速度、45 帧@30fps=1.5s）

import { appleScore } from '../shared/scoring.js';
import { startGame } from '../shared/session.js';

const $ = (id) => document.getElementById(id);
const video = $('camera');
const canvas = $('stage');
const ctx = canvas.getContext('2d');

const SPEED = 0.30;          // 归一化高度 / 秒（旧 6 px/帧 @30fps, 600 高）
const SPAWN_MS = 1500;       // 旧 45 帧 @30fps
const APPLE_R = 0.0667;      // 旧 40 px / 600
const MOUTH_TOL = 0.025;     // 旧 15 px / 600
const LIVES = 3;
const DURATION = 30 * 60 * 1000;   // 旧版没有时限，只兜个底
const DIFFICULTIES = {
  easy: { speed: 0.22, spawnMs: 1850, lives: 5, description: '苹果落得更慢，有 5 次漏接机会。' },
  standard: { speed: SPEED, spawnMs: SPAWN_MS, lives: LIVES, description: '适中的下落速度，有 3 次漏接机会。' },
  challenge: { speed: 0.40, spawnMs: 1200, lives: 2, description: '苹果落得更快、出现更密，有 2 次漏接机会。' },
};

function create(profile) {
  return {
    profile,
    t: 0,
    apples: [],
    spawnIn: 700,
    eaten: 0,
    missed: 0,
    lives: profile.lives,
    mouth: null,
    virtualX: 0.5,
    hint: '苹果会从上方掉下来，用嘴接住',
  };
}

function pointToSegmentDist(px, py, x1, y1, x2, y2) {
  const dx = x2 - x1;
  const dy = y2 - y1;
  const lenSq = dx * dx + dy * dy;
  if (lenSq === 0) return Math.hypot(px - x1, py - y1);
  const t = Math.max(0, Math.min(1, ((px - x1) * dx + (py - y1) * dy) / lenSq));
  return Math.hypot(px - (x1 + t * dx), py - (y1 + t * dy));
}

function tick(s, ch, dt, now, input) {
  s.t += dt;

  // ── 嘴的位置 ──
  if (input && input.mode === 'camera') {
    s.mouth = input.mouth ? input.mouth() : null;
  } else if (input && input.mode === 'keyboard') {
    // 摄像头不可用时的键盘兜底：← → 移动一个虚拟嘴
    s.virtualX = Math.min(0.86, Math.max(0.14, s.virtualX + (ch.yaw ?? 0) * 0.6 * dt / 1000));
    s.mouth = {
      left: { x: s.virtualX - 0.12, y: 0.76 },
      right: { x: s.virtualX + 0.12, y: 0.76 },
    };
  } else {
    // ?debug=1：固定一个嘴的位置，方便自动验证
    s.mouth = { left: { x: 0.38, y: 0.74 }, right: { x: 0.62, y: 0.74 } };
  }

  // ── 生成 ──
  s.spawnIn -= dt;
  if (s.spawnIn <= 0) {
    s.apples.push({ x: 0.05 + Math.random() * 0.90, y: -0.14 });
    s.spawnIn = s.profile.spawnMs;
  }

  // 画面宽高比（把 x 也换算成「高」的单位，这样距离与旧 800×600 一致）
  const aspect = (video.videoWidth || 4) / (video.videoHeight || 3);

  // ── 移动 + 碰撞（旧算法：点到嘴角线段距离 < 半径 + 嘴厚）──
  const survivors = [];
  for (const a of s.apples) {
    a.y += s.profile.speed * dt / 1000;

    let eaten = false;
    if (s.mouth) {
      const d = pointToSegmentDist(
        a.x * aspect, a.y,
        s.mouth.left.x * aspect, s.mouth.left.y,
        s.mouth.right.x * aspect, s.mouth.right.y,
      );
      if (d < APPLE_R + MOUTH_TOL) {
        s.eaten += 1;
        eaten = true;
      }
    }
    if (eaten) continue;

    if (a.y > 1 + APPLE_R) {
      s.missed += 1;
      s.lives -= 1;
    } else {
      survivors.push(a);
    }
  }
  s.apples = survivors;

  s.hint = s.mouth
    ? (s.lives > 1 ? '把嘴对准落下来的苹果' : '最后一次机会！')
    : '把脸放进画面里，让镜头看到你的嘴';
  if (input.mode === 'keyboard') s.hint = '左右移动果篮，接住苹果';
  return { done: s.lives <= 0 };
}

/* 画布坐标换算：
   视频显示是 object-fit:contain + CSS scaleX(-1) 镜像（和工作室一致）
   → 内容区矩形 + 镜像后的 x */
function contentRect() {
  const cw = canvas.clientWidth;
  const ch = canvas.clientHeight;
  const vw = video.videoWidth || 640;
  const vh = video.videoHeight || 480;
  const s = Math.min(cw / vw, ch / vh);
  const w = vw * s;
  const h = vh * s;
  return { x: (cw - w) / 2, y: (ch - h) / 2, w, h };
}

function toDisplay(p, r) {
  return { x: r.x + (1 - p.x) * r.w, y: r.y + p.y * r.h };
}

function draw(s) {
  const cw = canvas.clientWidth;
  const ch = canvas.clientHeight;
  if (!cw || !ch) return;
  if (canvas.width !== Math.round(cw) || canvas.height !== Math.round(ch)) {
    canvas.width = Math.round(cw);
    canvas.height = Math.round(ch);
  }
  ctx.clearRect(0, 0, canvas.width, canvas.height);

  const r = contentRect();
  const live = !!video.srcObject;

  // 先把摄像头帧画到 canvas（镜像，和旧项目的 cv2.flip 一致）
  if (live && video.readyState >= 2) {
    ctx.save();
    ctx.translate(canvas.width, 0);
    ctx.scale(-1, 1);
    ctx.drawImage(video, r.x, r.y, r.w, r.h);
    ctx.restore();
  }

  if (!live) {
    const sky=ctx.createLinearGradient(0,0,0,ch);
    sky.addColorStop(0,'#8ccedc');sky.addColorStop(1,'#f5f1c4');
    ctx.fillStyle=sky;ctx.fillRect(0,0,cw,ch);
    ctx.fillStyle='#8cbb75';ctx.beginPath();ctx.ellipse(cw/2,ch, cw*.68,ch*.15,0,0,Math.PI*2);ctx.fill();
    if (s.mouth) {
      const left=r.x+s.mouth.left.x*r.w, right=r.x+s.mouth.right.x*r.w, y=r.y+s.mouth.left.y*r.h;
      ctx.fillStyle='#b86b34';ctx.beginPath();ctx.roundRect(left,y,right-left,36,12);ctx.fill();
      ctx.fillStyle='#e9ae63';ctx.fillRect(left-5,y-6,right-left+10,12);
      ctx.fillStyle='#fff4d9';ctx.fillRect(left+10,y+16,right-left-20,4);
    }
  }
  // 苹果
  const radius = APPLE_R * r.h;
  for (const a of s.apples) {
    const p = live ? toDisplay(a, r) : { x:r.x+a.x*r.w, y:r.y+a.y*r.h };
    ctx.beginPath();
    ctx.fillStyle = '#cf6553';
    ctx.arc(p.x, p.y, radius, 0, Math.PI * 2);
    ctx.fill();

    ctx.beginPath();
    ctx.fillStyle = '#327558';
    ctx.ellipse(p.x + radius * 0.5, p.y - radius * 0.85, radius * 0.45, radius * 0.22, -0.6, 0, Math.PI * 2);
    ctx.fill();

    ctx.beginPath();
    ctx.fillStyle = '#643d23';
    ctx.rect(p.x - radius * 0.1, p.y - radius * 1.25, radius * 0.18, radius * 0.45);
    ctx.fill();
  }
}

function finish(s) {
  // 口径见 shared/scoring.js：吃到一个 2 分，满分 = 50 个（约 75 秒零失误）
  const score = appleScore({ eaten: s.eaten });
  return {
    score,
    raw: { eaten: s.eaten, missed: s.missed, lives: s.lives },
    detail: `吃到 ${s.eaten} 个 · 漏掉 ${s.missed} 个`,
  };
}

function elapsed(s) {
  const sec = Math.floor(s.t / 1000);
  return `${String(Math.floor(sec / 60)).padStart(2, '0')}:${String(sec % 60).padStart(2, '0')}`;
}

startGame({
  game: 'apple',
  durationMs: DURATION,
  difficulties: DIFFICULTIES,
  keyboardHint: '← → 左右移动果篮',
  debugSchedule: () => ({}),
  create,
  tick,
  draw,
  timerText: (s) => elapsed(s),
  hud: (s) => {
    const scoreEl = $('hud-score');
    if (scoreEl) scoreEl.textContent = String(appleScore({ eaten: s.eaten }));
    const extra = $('hud-extra');
    if (extra) extra.textContent = `🍎 ${s.eaten} · ❤️ ${s.lives}`;
  },
  hint: (s) => s.hint,
  finish,
});
