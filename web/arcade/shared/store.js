// 积分读写（v1 本机 localStorage；v2 换后端，接口不变）
//
// 数据形状见 arcade-design.md §9.4 / §18：
//   localStorage key: faceapp.arcade.v1
//   { version, scoring, arcadePoints, plays: [ { game, score, raw, durationMs, input, scoring, at } ],
//     totals: { scoring, best: {...}, counts: {...} }, totalPlays, daily, stars }
//
// ⚠️ `plays` 只留最近 MAX_PLAYS 局（防 localStorage 涨爆），所以**不能**从 plays 反推历史最好成绩：
//    `totals` 就是那份「不受淘汰影响」的汇总，每次 recordPlay 时前进一局（§9.4 的要求）。
//    老数据没有 `totals` 时，首次读取从窗口内的 plays 重算一次兜底。
//
// 对外接口（v1/v2 一致）：
//   summary()            -> { arcadePoints, plays, best: { apple: 93, ... }, counts }
//   recordPlay(play)     -> { ok, isNewBest, best, arcadePoints }

import { GAMES, SCORING_VERSION } from '../games.js';

const KEY = 'faceapp.arcade.v1';
const STORE_VERSION = 1;
const MAX_PLAYS = 200;
const GAME_IDS = GAMES.map((g) => g.id);

let memoryFallback = null;   // localStorage 不可用（隐私模式等）时的内存兜底

function storageOk() {
  try {
    const k = '__arcade_probe__';
    localStorage.setItem(k, '1');
    localStorage.removeItem(k);
    return true;
  } catch (e) {
    return false;
  }
}

function zeroByGame() {
  const map = {};
  for (const id of GAME_IDS) map[id] = 0;
  return map;
}

function emptyTotals() {
  return { scoring: SCORING_VERSION, best: zeroByGame(), counts: zeroByGame() };
}

/** 校验存档里的 totals；口径（scoring）变了就当没有 —— 不同口径的分数不能相加 */
function normalizeTotals(raw) {
  if (!raw || typeof raw !== 'object' || raw.scoring !== SCORING_VERSION) return null;
  const totals = emptyTotals();
  for (const id of GAME_IDS) {
    const best = Number(raw.best?.[id]);
    if (Number.isFinite(best) && best > 0) totals.best[id] = Math.min(100, Math.round(best));
    const count = Number(raw.counts?.[id]);
    if (Number.isFinite(count) && count > 0) totals.counts[id] = Math.floor(count);
  }
  return totals;
}

/** 把一个窗口里的若干局「前进」到汇总上（逐局 +1 次场次、最高分取大），不重复计数 */
function advanceTotals(totals, plays) {
  const next = {
    scoring: SCORING_VERSION,
    best: { ...totals.best },
    counts: { ...totals.counts },
  };
  for (const p of plays) {
    if (!p || !GAME_IDS.includes(p.game)) continue;
    if (p.scoring !== SCORING_VERSION) continue;
    if (typeof p.score !== 'number' || !Number.isFinite(p.score)) continue;
    next.counts[p.game] += 1;
    if (p.score > next.best[p.game]) next.best[p.game] = p.score;
  }
  return next;
}

function pointsOf(totals) {
  return GAME_IDS.reduce((sum, id) => sum + totals.best[id], 0);
}

function emptyState() {
  return {
    version: STORE_VERSION,
    scoring: SCORING_VERSION,
    arcadePoints: 0,
    plays: [],
    totals: emptyTotals(),
    totalPlays: 0,
  };
}

function load() {
  if (!storageOk()) {
    if (!memoryFallback) memoryFallback = emptyState();
    return memoryFallback;
  }
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return emptyState();
    const data = JSON.parse(raw);
    if (!data || typeof data !== 'object' || !Array.isArray(data.plays)) return emptyState();
    return {
      version: STORE_VERSION,
      scoring: typeof data.scoring === 'string' ? data.scoring : SCORING_VERSION,
      arcadePoints: Number.isFinite(data.arcadePoints) ? data.arcadePoints : 0,
      plays: data.plays,
      totals: normalizeTotals(data.totals),   // null = 老存档，summary() 里从 plays 重算兜底
      totalPlays: Number.isFinite(data.totalPlays) ? data.totalPlays : null,
      daily: data.daily,
      stars: data.stars,
    };
  } catch (e) {
    return emptyState();
  }
}

function save(state) {
  if (!storageOk()) { memoryFallback = state; return; }
  try {
    localStorage.setItem(KEY, JSON.stringify(state));
  } catch (e) {
    memoryFallback = state;
  }
}

/** 取存档里的汇总；老存档没有 totals 时，从窗口内的 plays 重算一次兜底 */
function totalsOf(state) {
  return state.totals ?? advanceTotals(emptyTotals(), state.plays);
}

/** 汇总：总积分 = 各游戏历史最高分之和（满分 400） */
export function summary() {
  const state = load();
  const totals = totalsOf(state);
  return {
    arcadePoints: pointsOf(totals),
    plays: state.totalPlays ?? state.plays.length,
    best: totals.best,
    counts: totals.counts,
    scoring: SCORING_VERSION,
  };
}

/** 记录一局：只取最高分；plays 只留最近 MAX_PLAYS 局，汇总不受淘汰影响 */
export function recordPlay(play) {
  const state = load();
  const game = play && play.game;
  if (!GAME_IDS.includes(game)) {
    return { ok: false, error: 'unknown game' };
  }
  let score = Number(play.score);
  if (!Number.isFinite(score)) score = 0;
  score = Math.max(0, Math.min(100, Math.round(score)));

  const before = totalsOf(state);
  const prevBest = before.best[game] ?? 0;

  const entry = {
    game,
    score,
    raw: play.raw ?? null,
    durationMs: Number(play.durationMs) || 0,
    input: play.input === 'keyboard' ? 'keyboard' : (play.input === 'camera' ? 'camera' : (play.input || 'camera')),
    scoring: play.scoring || SCORING_VERSION,
    at: play.at || new Date().toISOString(),
  };

  state.plays.push(entry);
  if (state.plays.length > MAX_PLAYS) {
    state.plays = state.plays.slice(state.plays.length - MAX_PLAYS);
  }

  // 只把「这一局」前进到汇总上，不从被截断的 plays 反推
  const after = advanceTotals(before, [entry]);
  state.totals = after;
  state.totalPlays = (state.totalPlays ?? state.plays.length - 1) + 1;
  state.arcadePoints = pointsOf(after);
  save(state);

  return {
    ok: true,
    isNewBest: score > prevBest,
    best: after.best[game] ?? 0,
    arcadePoints: pointsOf(after),
  };
}

/** 清空本机记录（供调试用，普通页面不提供入口） */
export function resetAll() {
  memoryFallback = emptyState();
  if (storageOk()) {
    try { localStorage.removeItem(KEY); } catch (e) { /* ignore */ }
  }
}

// 游园星与标准难度的历史最高分分开累计。仅保存当天完成过的游戏种类。
function daily(state, now) {
  const date = [now.getFullYear(), now.getMonth() + 1, now.getDate()].join('-');
  const games = state.daily?.date === date && Array.isArray(state.daily.games)
    ? [...new Set(state.daily.games.filter(g => GAME_IDS.includes(g)))] : [];
  return { date, games };
}

function missions(games) {
  return [
    { name: '完成面部操', reward: 20, done: games.includes('exercise') },
    { name: '完成眨眼接豆', reward: 15, done: games.includes('blink') },
    { name: '体验两种游戏', reward: 30, done: games.length >= 2 },
  ];
}

export function dailySummary(now = new Date()) {
  const state = load();
  return { missions: missions(daily(state, now).games), stars: Number(state.stars) || 0 };
}

export function completeVisit(id, now = new Date()) {
  const state = load();
  state.daily = daily(state, now);
  const games = state.daily.games;
  if (!GAME_IDS.includes(id) || games.includes(id)) return 0;
  const before = missions(games);
  games.push(id);
  const bonus = missions(games).reduce((total, task, i) =>
    total + (task.done && !before[i].done ? task.reward : 0), 0);
  state.stars = (Number(state.stars) || 0) + bonus;
  save(state);
  return bonus;
}
