// 计分口径 —— 四款游戏的分数换算集中在这里，改系数只改这个文件
//
// ⚠️ 改了这里的任何系数，必须同步把 games.js 的 SCORING_VERSION 升一版：
//    不同口径的分数不能相加（见 arcade-design.md §9.3），旧口径成绩不再计入岛民积分。
//
// 2026-12-17 重新标定（arcade-1.1）—— 目标：四款游戏在「标准」难度下
//   新手 ≈ 20–40 分、普通 ≈ 40–60 分、熟练 ≈ 70–85 分、高手 100 分。
// 依据是实现参数按秒模拟出来的（tests/arcade.test.mjs 里有对应的校准断言）：
//   · 吃苹果   每 1.5 秒落一个 → 吃 50 个 ≈ 75 秒零失误（3 条命才结束）
//   · 摇头赛车 45 秒不撞能跑 517.5 米 → distance/6 只有 86 分，剩下 14 分必须靠金币
//   · 眨眼接豆 30 秒约生成 39 颗豆 → 命中率 70% 才接近满分（旧系数 60% 就封顶）
//   · 面部操   到位率本身就是 0–100 的语义，不再换算
//
// 旧口径（arcade-1.0）的问题留档：dodge 里程/4 → 36 秒零金币就 100 分（金币形同虚设）；
// blink caught*8-missed*4 → 30 秒约 39 颗豆，命中 60% 即封顶；apple 1 分/个 → 满分要
// 100 个苹果（150 秒零失误），实际一局 15–40 分，导致岛民积分实际只由苹果决定。

import { clampScore } from './judge.js';

export const APPLE_POINTS_PER_FRUIT = 2;
export const DODGE_POINTS_PER_METRE = 1 / 6;
export const DODGE_POINTS_PER_COIN = 2;
export const BLINK_POINTS_PER_CAUGHT = 5;
export const BLINK_POINTS_PER_MISS = 3;

/** 吃苹果：吃到数 × 2，满分 = 50 个 */
export function appleScore({ eaten = 0 } = {}) {
  return clampScore(eaten * APPLE_POINTS_PER_FRUIT);
}

/** 摇头赛车：里程/6 + 金币×2，满分 = 45 秒不撞 + 约 10 枚金币 */
export function dodgeScore({ distance = 0, coins = 0 } = {}) {
  return clampScore(distance * DODGE_POINTS_PER_METRE + coins * DODGE_POINTS_PER_COIN);
}

/** 眨眼接豆：接住×5 − 漏掉×3，满分 ≈ 命中率 70% */
export function blinkScore({ caught = 0, missed = 0 } = {}) {
  return clampScore(caught * BLINK_POINTS_PER_CAUGHT - missed * BLINK_POINTS_PER_MISS);
}

/** 面部操：各动作到位率（0–1）的平均值，满分 = 全部到位 */
export function exerciseScore(rates = [], actions = 6) {
  const sum = rates.reduce((total, value) => total + Math.min(1, Math.max(0, value)), 0);
  return clampScore((100 * sum) / Math.max(1, actions));
}
