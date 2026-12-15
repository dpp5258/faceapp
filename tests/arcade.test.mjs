import test from 'node:test';
import assert from 'node:assert/strict';
import { completeVisit, dailySummary, recordPlay, resetAll, summary } from '../web/arcade/shared/store.js';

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
