import test from 'node:test';
import assert from 'node:assert/strict';
import { completeVisit, dailySummary, recordPlay, resetAll, summary } from '../web/arcade/shared/store.js';
import { SCORING_VERSION } from '../web/arcade/games.js';
import { appleScore, blinkScore, dodgeScore, exerciseScore } from '../web/arcade/shared/scoring.js';

const today = new Date(2026,11,16,23,59);
const tomorrow = new Date(2026,11,17,0,0);

test('daily tasks reward once per local day and do not modify standard scores', () => {
  resetAll();
  assert.equal(completeVisit('exercise',today),20);
  assert.equal(completeVisit('exercise',today),0);
  assert.equal(completeVisit('blink',today),45);
  assert.equal(completeVisit('dodge',today),0);
  assert.equal(dailySummary(today).stars,65);
  assert.equal(summary().arcadePoints,0);
  assert.ok(dailySummary(tomorrow).missions.every(m=>!m.done));
  assert.equal(completeVisit('blink',tomorrow),15);
  assert.equal(dailySummary(tomorrow).stars,80);
});

test('trimming the play window keeps history best scores and counts', () => {
  const store = new Map();
  globalThis.localStorage = {
    setItem: (key, value) => store.set(key, value),
    getItem: key => store.get(key),
    removeItem: key => store.delete(key),
  };
  try {
    recordPlay({ game: 'apple', score: 95 });
    for (let i = 0; i < 200; i += 1) recordPlay({ game: 'exercise', score: 10 });
    const stats = summary();
    assert.equal(stats.plays, 201);
    assert.equal(stats.best.apple, 95);
    assert.equal(stats.best.exercise, 10);
    assert.equal(stats.counts.apple, 1);
    assert.equal(stats.counts.exercise, 200);
    assert.equal(stats.arcadePoints, 105);
    const saved = JSON.parse(store.get('faceapp.arcade.v1'));
    assert.equal(saved.plays.length, 200);
    assert.equal(saved.totals.best.apple, 95);
  } finally {
    delete globalThis.localStorage;
  }
});

test('saves without totals still derive scores from the play window', () => {
  const store = new Map();
  globalThis.localStorage = {
    setItem: (key, value) => store.set(key, value),
    getItem: key => store.get(key),
    removeItem: key => store.delete(key),
  };
  try {
    store.set('faceapp.arcade.v1', JSON.stringify({
      version: 1, scoring: SCORING_VERSION, arcadePoints: 61,
      plays: [
        { game: 'apple', score: 61, scoring: SCORING_VERSION },
        { game: 'apple', score: 12, scoring: SCORING_VERSION },
      ],
    }));
    const stats = summary();
    assert.equal(stats.best.apple, 61);
    assert.equal(stats.plays, 2);
    assert.equal(stats.arcadePoints, 61);
    assert.equal(recordPlay({ game: 'apple', score: 30 }).isNewBest, false);
  } finally {
    delete globalThis.localStorage;
  }
});

test('browser storage survives navigation, old scores and repeat visits', () => {
  const store = new Map();
  globalThis.localStorage = {
    setItem: (key,value) => store.set(key,value),
    getItem: key => store.get(key),
    removeItem: key => store.delete(key)
  };
  try {
    recordPlay({ game:'apple', score:35 });
    assert.equal(completeVisit('unknown',today),0);
    assert.equal(completeVisit('dodge',today),0);
    assert.equal(completeVisit('apple',today),30);
    recordPlay({ game:'apple', score:7 });
    recordPlay({ game:'blink', score:90 });
    assert.equal(completeVisit('blink',today),15);
    assert.equal(dailySummary(today).stars,45);
    assert.equal(summary().arcadePoints,125);
    assert.equal(summary().plays,3);
  } finally {
    delete globalThis.localStorage;
  }
});

test('score curves need a near-perfect standard round to reach 100', () => {
  // 吃苹果：吃 25 个 = 50 分，50 个（约 75 秒零失误）才满分
  assert.equal(appleScore({ eaten: 25 }), 50);
  assert.equal(appleScore({ eaten: 50 }), 100);
  assert.equal(appleScore({ eaten: 80 }), 100);
  // 摇头赛车：36 秒零金币不再是 100 分；45 秒不撞 86 分，得再吃约 7 枚金币
  assert.equal(dodgeScore({ distance: 400, coins: 0 }), 67);
  assert.equal(dodgeScore({ distance: 517.5, coins: 0 }), 86);
  assert.equal(dodgeScore({ distance: 517.5, coins: 7 }), 100);
  // 眨眼接豆：30 秒约 39 颗豆，命中 60% = 67 分，70% 才 99 分
  assert.equal(blinkScore({ caught: 23, missed: 16 }), 67);
  assert.equal(blinkScore({ caught: 27, missed: 12 }), 99);
  // 面部操：各动作到位率的平均值（只完成 3 个动作 = 50 分）
  assert.equal(exerciseScore([1, 1, 1, 1, 1, 1]), 100);
  assert.equal(exerciseScore([0.5, 0.5, 0.5, 0.5, 0.5, 0.5]), 50);
  assert.equal(exerciseScore([1, 1, 1]), 50);
  // 负分不出现
  assert.equal(blinkScore({ caught: 0, missed: 20 }), 0);
});

test('scores recorded under an older scoring version stop counting', () => {
  const store = new Map();
  globalThis.localStorage = {
    setItem: (key, value) => store.set(key, value),
    getItem: key => store.get(key),
    removeItem: key => store.delete(key),
  };
  try {
    store.set('faceapp.arcade.v1', JSON.stringify({
      version: 1, scoring: 'arcade-1.0', arcadePoints: 400,
      plays: [{ game: 'apple', score: 100, scoring: 'arcade-1.0' }],
      totals: { scoring: 'arcade-1.0', best: { apple: 100 }, counts: { apple: 5 } },
    }));
    const stats = summary();
    assert.equal(stats.best.apple, 0);
    assert.equal(stats.counts.apple, 0);
    assert.equal(stats.arcadePoints, 0);
    assert.equal(SCORING_VERSION, 'arcade-1.1');
  } finally {
    delete globalThis.localStorage;
  }
});
