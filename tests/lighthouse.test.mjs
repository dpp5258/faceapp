import test from 'node:test';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
import { defaults, idle, sample, ignore } from '../web/lighthouse/state.mjs';

function episode(count, options = {}) {
  const settings = { ...defaults, ...options };
  let state = sample(idle(), count, 0, settings);
  return (time, n = count) => {
    state = sample(state, n, time * 1000, settings);
    return state.level;
  };
}

test('standard multi-person progression and persistent lock', () => {
  const step = episode(2);
  assert.deepEqual([1,2,14,15,29,30,60,120].map(t => step(t)),
    ['idle','observe','observe','notice','notice','warn','blur','locked']);
  assert.equal(step(121,1), 'locked');
  assert.equal(step(130,1), 'locked');
});

test('away skips warnings and masks until five seconds of recovery', () => {
  const step = episode(0);
  assert.equal(step(29), 'observe');
  assert.equal(step(30), 'blur');
  assert.equal(step(31,1), 'blur');
  assert.equal(step(35,1), 'blur');
  assert.equal(step(36,1), 'idle');
  assert.equal(episode(0)(60), 'locked');
});

test('brief lost frames do not reset an episode or escalate it during recovery', () => {
  const step = episode(2);
  assert.equal(step(14), 'observe');
  assert.equal(step(15,0), 'observe');
  assert.equal(step(16), 'notice');
  assert.equal(step(29,1), 'notice');
  assert.equal(step(30,1), 'notice');
  assert.equal(step(34,1), 'idle');
});

test('one-minute snooze and per-visit allowance do not disable away protection', () => {
  const warn = sample(sample(idle(), 2, 0, defaults), 2, 30000, defaults);
  const snooze = ignore(warn, 30000, false);
  assert.equal(sample(snooze, 2, 89999, defaults).level, 'ignored');
  assert.equal(sample(snooze, 2, 90000, defaults).level, 'observe');
  const allowed = ignore(warn, 30000, true);
  assert.equal(sample(allowed, 2, 130000, defaults).level, 'ignored');
  const absent = sample(allowed, 0, 131000, defaults);
  assert.equal(sample(absent, 0, 191000, defaults).level, 'locked');
});

test('sensitivity, individual controls and preserving blur on risk changes', () => {
  assert.equal(episode(2,{multiple:false})(180), 'idle');
  assert.equal(episode(0,{away:false})(180), 'idle');
  assert.equal(episode(2,{blur:false})(65), 'warn');
  assert.equal(episode(0,{lock:false})(70), 'blur');
  assert.equal(episode(2,{sensitivity:'strict'})(30), 'locked');
  assert.equal(episode(0,{sensitivity:'relaxed'})(30), 'observe');
  const step = episode(0);
  assert.equal(step(31), 'blur');
  step(32,2);
  assert.equal(step(34,2), 'blur');
});

function cameraFixture() {
  const window = new EventTarget();
  const dataset = {};
  const document = {documentElement:{dataset}, getElementById:() => null};
  const source = readFileSync(new URL('../web/lighthouse/priority.js', import.meta.url),'utf8');
  const camera = vm.runInNewContext(source + '\nFaceCamera', {window,document,Event});
  return {camera, window, dataset};
}

test('foreground ownership changes synchronously and stale releases cannot resume the guard', () => {
  const {camera, window} = cameraFixture();
  const changes = [];
  window.addEventListener('faceapp-camera-change', () => changes.push(camera.local));
  const first = camera.claim('检测');
  assert.deepEqual(changes, ['检测']);
  const second = camera.claim('动画');
  first();
  first();
  assert.equal(camera.local, '动画');
  second();
  assert.equal(camera.local, '');
  assert.deepEqual(changes, ['检测','检测','动画','']);
});

test('foreground requests cannot remove a mask or reacquire on a departing page', () => {
  const {camera, window, dataset} = cameraFixture();
  for (const level of ['locked','blur','covered']) {
    dataset.guard = level;
    assert.throws(() => camera.claim('检测'));
    assert.equal(dataset.guard,level);
  }
  delete dataset.guard;
  const release = camera.claim('游戏');
  window.dispatchEvent(new Event('pagehide'));
  release();
  assert.equal(camera.local,'');
  assert.throws(() => camera.claim('游戏'));
});
