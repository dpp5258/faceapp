// ② 面部操（跟练）—— 用 6 个通道（arcade-design.md §10.2）
//
// 屏幕提示一个动作 → 做出并保持 → 进度条填满 → 下一个
// 流程：准备 3 秒 → 动作（限时由难度决定）→ 间隔 2 秒 → 下一动作 → 结算
// score = round(100 * Σ r_i / 6)，r_i = 到位率（保持够了 = 1.0）

import { createHold } from '../shared/judge.js';
import { exerciseScore } from '../shared/scoring.js';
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

// 课程（方案）：每个都标注了"使用场景" + 动作表
// 一个动作 = 一个表情肌通道的保持（两段阈值 high/low + 保持时长 holdMs）
const ROUTINES = {
  rehab: {
    name: '康复六动作',
    scene: '场景：面神经康复 / 面肌功能训练。临床康复常规六动作：抬眉 → 闭眼 → 耸鼻 → 示齿 → 鼓腮 → 撅嘴，每个保持 5 秒（每天 2–3 次）。',
    actions: [
      { short: '抬眉', prompt: '抬眉：眉毛用力往上抬', channel: 'brow', high: 0.55, low: 0.25, holdMs: 5000, dir: 'high' },
      { short: '闭眼', prompt: '闭眼：先轻轻闭，再用力紧闭', channel: 'blink', high: 0.6, low: 0.3, holdMs: 5000, dir: 'high' },
      { short: '耸鼻', prompt: '耸鼻：鼻子向上皱', channel: 'nose', high: 0.5, low: 0.25, holdMs: 5000, dir: 'high' },
      { short: '示齿', prompt: '示齿：嘴角向两边拉，露出牙齿', channel: 'smile', high: 0.55, low: 0.3, holdMs: 5000, dir: 'high' },
      { short: '鼓腮', prompt: '鼓腮：鼓起双腮', channel: 'puff', high: 0.5, low: 0.25, holdMs: 5000, dir: 'high' },
      { short: '撅嘴', prompt: '撅嘴：嘴唇向前撅起', channel: 'pucker', high: 0.5, low: 0.25, holdMs: 5000, dir: 'high' },
    ],
  },
  yoga: {
    name: '面部瑜伽',
    scene: '场景：日常面部外观保养 / 面颊提拉（按常见「面部瑜伽」模板：额头 → 眼周 → 面颊 → 口周 → 下颌；去掉舌头、手指按压等监测不到的动作）。',
    actions: [
      { short: '抬眉', prompt: '额头提升：眉毛用力向上抬', channel: 'brow', high: 0.55, low: 0.25, holdMs: 5000, dir: 'high' },
      { short: '瞪眼', prompt: '睁大眼：眼睛睁大，眉毛放松', channel: 'eyeWide', high: 0.5, low: 0.25, holdMs: 5000, dir: 'high' },
      { short: '提颊', prompt: '提颊微笑：嘴角向两边上方拉，颧部上提', channel: 'smile', high: 0.55, low: 0.3, holdMs: 5000, dir: 'high' },
      { short: '鼓腮', prompt: '颊部鼓气：双腮鼓起来', channel: 'puff', high: 0.5, low: 0.25, holdMs: 5000, dir: 'high' },
      { short: '撅嘴', prompt: '撅嘴：嘴唇向前撅起', channel: 'pucker', high: 0.5, low: 0.25, holdMs: 5000, dir: 'high' },
      { short: '张嘴', prompt: '狮子口：张大嘴，下巴打开', channel: 'jaw', high: 0.5, low: 0.25, holdMs: 5000, dir: 'high' },
      { short: '仰望', prompt: '亲吻天花板：抬头看上方 + 撅嘴',
        read: (c) => Math.min(Math.max(0, c.pitch ?? 0), c.pucker ?? 0),
        debug: () => ({ pitch: 1, pucker: 1 }),
        channel: 'pucker', pose: 'kiss',
        high: 0.45, low: 0.22, holdMs: 5000, dir: 'high' },
      { short: '上视', prompt: '眼睛向上看：眼珠向上转', channel: 'gazeY', high: 0.5, low: 0.25, holdMs: 5000, dir: 'high' },
    ],
  },
  omt: {
    name: '口面肌功能',
    scene: '场景：口面肌功能训练（OMT）相关——口呼吸、吞咽、打鼾 / 睡眠呼吸暂停等（证据主要在吞咽与呼吸方向，美容向证据弱）。',
    actions: [
      { short: '闭唇', prompt: '闭唇保持：双唇轻轻闭合，别咬紧', channel: 'jaw', high: 0, low: -0.2, holdMs: 5000, dir: 'low' },
      { short: '撅嘴', prompt: '撅嘴：嘴唇向前撅起', channel: 'pucker', high: 0.5, low: 0.25, holdMs: 5000, dir: 'high' },
      { short: '鼓腮', prompt: '鼓腮：鼓起双腮', channel: 'puff', high: 0.5, low: 0.25, holdMs: 5000, dir: 'high' },
      { short: '张嘴', prompt: '张嘴：把嘴张开', channel: 'jaw', high: 0.5, low: 0.25, holdMs: 5000, dir: 'high' },
      { short: '微笑', prompt: '微笑：嘴角向两边拉', channel: 'smile', high: 0.5, low: 0.25, holdMs: 5000, dir: 'high' },
      { short: '抬眉', prompt: '抬眉：眉毛向上抬', channel: 'brow', high: 0.5, low: 0.25, holdMs: 5000, dir: 'high' },
    ],
  },
};

let routineId = 'rehab';
const currentRoutine = () => ROUTINES[routineId] ?? ROUTINES.rehab;

const PREP_MS = 3000;
const GAP_MS = 3000;
const DIFFICULTIES = {
  easy: { thresholdScale: 0.75, holdScale: 0.6, timeoutMs: 24000,
    description: '动作幅度要求较低，每个动作保持 3 秒，每个动作最多 24 秒。' },
  standard: { thresholdScale: 1, holdScale: 1, timeoutMs: 20000,
    description: '每个动作保持 5 秒，每个动作最多 20 秒。' },
  challenge: { thresholdScale: 1, holdScale: 1.2, timeoutMs: 18000,
    description: '沿用标准动作幅度，每个动作保持 6 秒，每个动作最多 18 秒。' },
};
const MAX_ROUND_MS = Math.max(...Object.values(ROUTINES).map(r => r.actions.length)) * (PREP_MS + GAP_MS
  + Math.max(...Object.values(DIFFICULTIES).map(profile => profile.timeoutMs)) + 300);

function normalize(ch) {
  return { ...ch, roll: (ch.roll ?? 0) / (ROLL_FULL * Math.PI / 180) };
}

function create(profile) {
  return {
    timeoutMs: profile.timeoutMs,
    actions: currentRoutine().actions.map(action => ({
      ...action,
      high: action.high * profile.thresholdScale,
      low: action.low * profile.thresholdScale,
      holdMs: action.holdMs * profile.holdScale,
    })),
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
  return s.actions[Math.min(s.idx, s.actions.length - 1)];
}

function tick(s, ch, dt, now) {
  s.t += dt;
  s.phaseT += dt;

  if (s.phase === 'gap') {
    if (s.phaseT >= GAP_MS) {
      s.idx += 1;
      if (s.idx >= s.actions.length) {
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
    s.hold = createHold({ channel: a.channel, low: a.low, high: a.high, holdMs: a.holdMs, dir: a.dir, read: a.read ?? null });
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
  if (r.done || s.phaseT >= s.timeoutMs) {
    s.rates.push(Math.max(0, Math.min(1, r.progress)));
    s.lastResult = r.done ? `做到位了 ✓` : `时间到，到位 ${Math.round(r.progress * 100)}%`;
    s.phase = 'gap';
    s.phaseT = 0;
  }
  return {};
}

function scoreNow(s) {
  return exerciseScore(s.rates, s.actions.length);
}

// Draw the six cues independently of the player's video and recognition thresholds.
function drawCoach(a, s) {
  // 准备阶段：循环示范；保持阶段：幅度跟着到位进度走（保持越多，动作越到位）
  const wave = (s.phase === 'act' && s.hold)
    ? Math.max(.2, s.hold.progress)
    : (1 - Math.cos(s.t * .003)) / 2;
  const w = wave;
  const ch = a.channel;
  function oval(x, y, rw, rh, color) {
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.ellipse(x, y, rw, rh, 0, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.save();
  ctx.translate(260, 204 - (a.pose === 'kiss' ? 18 * w : 0));
  // 耳朵
  for (const side of [-1, 1]) {
    ctx.save(); ctx.translate(side * 42, -39); ctx.rotate(side * .36);
    oval(0, 0, 21, 43, '#d77b36');
    oval(0, -6, 12, 28, '#9d4e36');
    ctx.restore();
  }
  // 脸
  oval(0, 0, 74 + (ch === 'puff' ? 12 * w : 0), 63 + (ch === 'puff' ? 10 * w : 0), '#e99f52');
  // 腮红：鼓腮时鼓起来
  const cheekR = 10 + (ch === 'puff' ? 15 * w : 0);
  for (const side of [-1, 1]) {
    oval(side * 44, 20, cheekR, cheekR * .78, '#ef8d75');
  }
  // 眼睛：闭眼时变成一条线
  const closed = ch === 'blink' ? w : 0;
  for (const side of [-1, 1]) {
    if (closed > .35) {
      ctx.strokeStyle = '#283533'; ctx.lineWidth = 4; ctx.lineCap = 'round';
      ctx.beginPath(); ctx.moveTo(side * 29 - 9, -7); ctx.lineTo(side * 29 + 9, -7); ctx.stroke();
    } else {
      const ew = ch === 'eyeWide' ? w : 0;
      oval(side * 29, -7, 7 + ew * 2, 9 + ew * 4, '#283533');
    }
  }
  // 眉毛：抬眉时上移
  const browLift = ch === 'brow' ? 17 * w : 0;
  ctx.strokeStyle = '#7a4a28'; ctx.lineWidth = 4; ctx.lineCap = 'round';
  for (const side of [-1, 1]) {
    ctx.beginPath();
    ctx.moveTo(side * 29 - 10, -28 - browLift);
    ctx.quadraticCurveTo(side * 29, -34 - browLift, side * 29 + 10, -28 - browLift);
    ctx.stroke();
  }
  // 鼻子：耸鼻时上提 + 鼻侧皱纹
  const noseUp = ch === 'nose' ? 7 * w : 0;
  oval(0, 8 - noseUp, 10, 7, '#273635');
  if (ch === 'nose') {
    ctx.strokeStyle = '#c8813f'; ctx.lineWidth = 2.5;
    for (const side of [-1, 1]) {
      ctx.beginPath();
      ctx.moveTo(side * 14, 0 - noseUp);
      ctx.lineTo(side * 19, 12 - noseUp);
      ctx.stroke();
    }
  }
  // 嘴
  if (ch === 'pucker') {
    oval(0, 30, 6 + 2 * w, 4 + 7 * w, '#69312d');
  } else if (ch === 'smile') {
    const half = 16 + 12 * w;
    ctx.fillStyle = '#69312d';
    ctx.beginPath();
    ctx.moveTo(-half, 22);
    ctx.quadraticCurveTo(0, 26 + 16 * w, half, 22);
    ctx.quadraticCurveTo(0, 40 + 6 * w, -half, 22);
    ctx.fill();
    // 露齿
    ctx.fillStyle = '#fff8ea';
    ctx.beginPath();
    ctx.moveTo(-half * .62, 25);
    ctx.quadraticCurveTo(0, 29 + 9 * w, half * .62, 25);
    ctx.quadraticCurveTo(0, 35 + 4 * w, -half * .62, 25);
    ctx.fill();
  } else if (ch === 'puff') {
    ctx.strokeStyle = '#613628'; ctx.lineWidth = 4; ctx.lineCap = 'round';
    ctx.beginPath(); ctx.moveTo(-13, 28); ctx.lineTo(13, 28); ctx.stroke();
  } else {
    ctx.strokeStyle = '#613628'; ctx.lineWidth = 4; ctx.lineCap = 'round';
    ctx.beginPath();
    ctx.moveTo(-16, 24);
    ctx.quadraticCurveTo(0, 32, 16, 24);
    ctx.stroke();
  }
  ctx.restore();
}

function draw(s) {
  const a = currentAction(s);
  const active = s.phase === 'act';
  const p = s.hold?.progress || 0;
  ctx.fillStyle = '#f2f8eb';
  ctx.fillRect(0,0,W,H);
  ctx.textAlign='center';
  ctx.fillStyle='#42685c';
  ctx.font='16px "Microsoft YaHei",sans-serif';
  ctx.fillText('柯基教练 · 动作示范',260,35);
  ctx.fillStyle='#1e463c';
  ctx.font='bold 26px "Microsoft YaHei",sans-serif';
  ctx.fillText(a.prompt,260,78);
  for(const [amount,color] of [[1,'#dbe8d8'],[p,'#26846c']]){
    ctx.beginPath();ctx.lineWidth=9;ctx.strokeStyle=color;
    ctx.arc(260,198,99,-Math.PI/2,-Math.PI/2+Math.PI*2*amount);ctx.stroke();
  }
  drawCoach(a,s);
  ctx.font='bold 20px "Microsoft YaHei",sans-serif';
  ctx.fillText(active ? '保持进度 '+Math.round(p*100)+'%' :
    s.phase==='prep' ? '准备 · '+Math.ceil((PREP_MS-s.phaseT)/1000) : s.lastResult,260,341);
  const labels = s.actions.map(a => a.short);
  const n = labels.length, gap = 6, pad = 12;
  const bw = Math.min(68, (W - pad * 2 - gap * (n - 1)) / n);
  ctx.font = (n > 6 ? 12 : 15) + 'px "Microsoft YaHei",sans-serif';
  labels.forEach((label, i) => {
    const x = pad + i * (bw + gap) + bw / 2;
    ctx.fillStyle = i === s.idx ? '#205e54' : '#dce9dc';
    ctx.beginPath(); ctx.roundRect(x - bw / 2, 366, bw, 35, 15); ctx.fill();
    ctx.fillStyle = i === s.idx ? '#fff' : '#35564b';
    ctx.fillText(s.rates[i] >= 1 ? '✓' + label : label, x, 389);
  });
}

function finish(s) {
  const score = scoreNow(s);
  return {
    score,
    raw: { rates: s.rates.map((r) => Math.round(r * 100) / 100) },
    detail: `${s.actions.length} 个动作到位率：${s.rates.map((r) => Math.round(r * 100) + '%').join(' / ')}`,
  };
}

// 课程选择（使用场景写着 #routine-description 里）
const routineButtons = [...document.querySelectorAll('#routine-options [data-routine]')];
const routineDesc = $('routine-description');
function applyRoutine(id) {
  routineId = ROUTINES[id] ? id : 'rehab';
  const r = currentRoutine();
  routineButtons.forEach(b => b.setAttribute('aria-pressed', String(b.dataset.routine === routineId)));
  if (routineDesc) routineDesc.textContent = r.scene;
  const list = document.querySelector('.action-list');
  if (list) list.innerHTML = r.actions.map((a, i) => `<li><b>${i + 1}</b>${a.short}</li>`).join('');
}
routineButtons.forEach(b => b.addEventListener('click', () => applyRoutine(b.dataset.routine)));
{
  const initial = new URLSearchParams(location.search).get('routine');
  applyRoutine(ROUTINES[initial] ? initial : 'rehab');
}

startGame({
  game: 'exercise',
  durationMs: MAX_ROUND_MS,
  difficulties: DIFFICULTIES,
  debugSchedule: (_time, state) => {
    if (state?.phase !== 'act') return {};
    const a = currentAction(state);
    if (a.debug) return a.debug();
    return { [a.channel]: a.dir === 'low' ? -1 : 1 };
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
    if (extra) extra.textContent = `动作 ${Math.min(s.idx + 1, s.actions.length)} / ${s.actions.length}`;
    if (progressEl && s.hold) progressEl.style.width = Math.round(s.hold.progress * 100) + '%';
    const scoreEl = $('hud-score');
    if (scoreEl) scoreEl.textContent = String(scoreNow(s));
  },
  hint: (s) => {
    if (s.phase === 'prep') return `准备：${currentAction(s).prompt}`;
    if (s.phase === 'act') return `${currentAction(s).prompt}，累计到位 ${currentAction(s).holdMs / 1000} 秒`;
    if (s.phase === 'gap') return s.lastResult;
    return '完成';
  },
  finish,
});
