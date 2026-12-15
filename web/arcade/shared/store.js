// 积分读写（v1 本机 localStorage；v2 换后端，接口不变）
//
// 数据形状见 arcade-design.md §9.4 / §18：
//   localStorage key: faceapp.arcade.v1
//   { version, scoring, arcadePoints, plays: [ { game, score, raw, durationMs, input, scoring, at } ] }
//
// 对外接口（v1/v2 一致）：
//   summary()            -> { arcadePoints, plays, best: { apple: 93, ... } }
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

function emptyState() {
  return { version: STORE_VERSION, scoring: SCORING_VERSION, arcadePoints: 0, plays: [] };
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

function computeBest(plays) {
  const best = {};
  const counts = {};
  for (const id of GAME_IDS) { best[id] = 0; counts[id] = 0; }

  for (const p of plays) {
    if (!p || !GAME_IDS.includes(p.game)) continue;
    if (p.scoring !== SCORING_VERSION) continue;
    if (typeof p.score !== 'number' || !Number.isFinite(p.score)) continue;
    counts[p.game] += 1;
    if (p.score > best[p.game]) best[p.game] = p.score;
  }
  const arcadePoints = GAME_IDS.reduce((sum, id) => sum + best[id], 0);
  return { best, counts, arcadePoints };
}

/** 汇总：总积分 = 各游戏历史最高分之和（满分 400） */
export function summary() {
  const state = load();
  const { best, counts, arcadePoints } = computeBest(state.plays);
  return { arcadePoints, plays: state.plays.length, best, counts, scoring: SCORING_VERSION };
}

/** 记录一局：只取最高分；保留最近 MAX_PLAYS 局 */
export function recordPlay(play) {
  const state = load();
  const game = play && play.game;
  if (!GAME_IDS.includes(game)) {
    return { ok: false, error: 'unknown game' };
  }
  let score = Number(play.score);
  if (!Number.isFinite(score)) score = 0;
  score = Math.max(0, Math.min(100, Math.round(score)));

  const before = computeBest(state.plays);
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

  const after = computeBest(state.plays);
  state.arcadePoints = after.arcadePoints;
  save(state);

  return {
    ok: true,
    isNewBest: score > prevBest,
    best: after.best[game] ?? 0,
    arcadePoints: after.arcadePoints,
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
