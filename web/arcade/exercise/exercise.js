// ② 面部操（跟练）—— 用 6 个通道（arcade-design.md §10.2）
//
// 屏幕提示一个动作 → 做出并保持 → 进度条填满 → 下一个
// 流程：准备 3 秒 → 动作（限时由难度决定）→ 间隔 2 秒 → 下一动作 → 结算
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
  { prompt: '轻轻抬头', channel: 'pitch', high: 0.6, low: 0.35, holdMs: 2000, dir: 'high' },
  { prompt: '轻轻把头歪向一侧', channel: 'roll', high: ROLL_THRESHOLD, low: 0.5, holdMs: 2000, dir: 'abs' },
];

const PREP_MS = 3000;
const GAP_MS = 2000;
const DIFFICULTIES = {
  easy: { thresholdScale: 0.75, holdScale: 0.5, timeoutMs: 24000,
    description: '动作幅度要求较低，累计到位 1–1.5 秒，每个动作最多 24 秒。' },
  standard: { thresholdScale: 1, holdScale: 1, timeoutMs: 20000,
    description: '累计到位 2–3 秒，每个动作最多 20 秒。' },
  challenge: { thresholdScale: 1, holdScale: 1.5, timeoutMs: 18000,
    description: '沿用标准动作幅度，累计到位 3–4.5 秒，每个动作最多 18 秒。' },
};
const MAX_ROUND_MS = ACTIONS.length * (PREP_MS + GAP_MS
  + Math.max(...Object.values(DIFFICULTIES).map(profile => profile.timeoutMs)) + 300);

function normalize(ch) {
  return { ...ch, roll: (ch.roll ?? 0) / (ROLL_FULL * Math.PI / 180) };
}

function create(profile) {
  return {
    timeoutMs: profile.timeoutMs,
    actions: ACTIONS.map(action => ({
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
  if (r.done || s.phaseT >= s.timeoutMs) {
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

// Draw the six cues independently of the player's video and recognition thresholds.
function drawCoach(a, t) {
  const wave = (1 - Math.cos(t * .003)) / 2;
  const yaw = a.channel === 'yaw' ? (a.dir === 'low' ? -1 : 1) * wave : 0;
  const lift = a.channel === 'pitch' ? wave : 0;
  const smile = a.channel === 'smile' ? wave : 0;
  const open = a.channel === 'jaw' ? wave : 0;
  function oval(x,y,w,h,color) {
    ctx.fillStyle=color;
    ctx.beginPath();
    ctx.ellipse(x,y,w,h,0,0,Math.PI*2);
    ctx.fill();
  }
  ctx.save();
  ctx.translate(260,204);
  if(a.channel==='roll')ctx.rotate(wave*.4);
  for(const side of [-1,1]){
    ctx.save();ctx.translate(side*42,-39);ctx.rotate(side*.36);
    oval(0,0,21,43,'#d77b36');
    oval(0,-6,12,28,'#9d4e36');
    ctx.restore();
  }
  oval(0,0,74,63,'#e99f52');
  ctx.translate(yaw*30,-lift*24);
  oval(0,-7,16,46,'#fff3d5');
  oval(0,23,45,34,'#fff3d5');
  for(const side of [-1,1]){
    oval(side*29,-7,7,9-smile*6,'#283533');
    oval(side*40,7,10,5,'#ef8d75');
  }
  oval(0,8,10,7,'#273635');
  if(open>.04) {
    oval(0,26,12,4+14*open,'#69312d');
    oval(0,28+open*9,8,open*5,'#eb8c7b');
  }else{
    ctx.lineWidth=4;ctx.strokeStyle='#613628';ctx.lineCap='round';
    ctx.beginPath();ctx.moveTo(-16-smile*6,24-smile*6);
    ctx.quadraticCurveTo(0,30+smile*19,16+smile*6,24-smile*6);ctx.stroke();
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
  drawCoach(a,s.t);
  ctx.font='bold 20px "Microsoft YaHei",sans-serif';
  ctx.fillText(active ? '保持进度 '+Math.round(p*100)+'%' :
    s.phase==='prep' ? '准备 · '+Math.ceil((PREP_MS-s.phaseT)/1000) : s.lastResult,260,341);
  const labels=['张嘴','微笑','左转','右转','抬头','歪头'];
  ctx.font='15px "Microsoft YaHei",sans-serif';
  labels.forEach((label,i)=>{
    const x=65+i*78;
    ctx.fillStyle=i===s.idx?'#205e54':'#dce9dc';
    ctx.beginPath();ctx.roundRect(x-34,366,68,35,15);ctx.fill();
    ctx.fillStyle=i===s.idx?'#fff':'#35564b';
    ctx.fillText(s.rates[i]>=1?'✓ '+label:label,x,389);
  });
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
  durationMs: MAX_ROUND_MS,
  difficulties: DIFFICULTIES,
  debugSchedule: (_time, state) => {
    if (state?.phase !== 'act') return {};
    const action = currentAction(state);
    const magnitude = action.channel === 'roll' ? ROLL_FULL * Math.PI / 180 : 1;
    return { [action.channel]: action.dir === 'low' ? -magnitude : magnitude };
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
    if (s.phase === 'act') return `${currentAction(s).prompt}，累计到位 ${currentAction(s).holdMs / 1000} 秒`;
    if (s.phase === 'gap') return s.lastResult;
    return '完成';
  },
  finish,
});
