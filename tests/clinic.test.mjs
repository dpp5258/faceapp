import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const target = { addEventListener() {} };
const clinic = vm.createContext({ districtDialog: target, root: target, window: target });
for (const file of ['hospital.js', 'rest-chat.js']) {
  vm.runInContext(readFileSync(new URL('../web/' + file, import.meta.url), 'utf8'), clinic);
}

const sample = {
  skin_score: 80, acne_score: 79, pore_score: 65, redness_score: 83, uniform_score: 88,
  quality_flag: 'ok', data_status: 'ok', capture_source: 'pc',
  algorithm_version: 'cv-1.6', analysis_edge: 1200, frame_count: 1
};

test('clinic renders five scores and does not turn missing values into zero', () => {
  const html = clinic.clinicScores({ ...sample, pore_score: null, acne_score: 0 });
  assert.equal(html.match(/<dd>/g).length, 5);
  assert.match(html, /毛孔<\/dt><dd>—/);
  assert.match(html, /痘痘<\/dt><dd>0\.0/);
});

test('comparison requires matching conditions, valid measurements and complete scores', () => {
  assert.equal(clinic.clinicComparable(sample, { ...sample, data_status: 'ai_failed' }), true);
  for (const change of [
    {algorithm_version: 'other'}, {frame_count: 3}, {analysis_edge: 900},
    {capture_source: 'mobile'}, {quality_flag: 'poor'}, {is_demo: true},
    {pore_score: null}, {data_status: 'failed'}
  ]) {
    assert.equal(clinic.clinicComparable(sample, { ...sample, ...change }), false);
  }
  assert.equal(clinic.clinicDiff(72.1, 72.11), '持平');
  assert.equal(clinic.clinicDiff(73.4, 71), '+2.4');
});

test('lounge suggests trend questions only with comparable history', () => {
  const single = clinic.restQuestions([sample]).join(' ');
  assert.match(single, /毛孔/);
  assert.doesNotMatch(single, /变化/);
  const old = { ...sample, pore_score: 76 };
  assert.match(clinic.restQuestions([sample, old]).join(' '), /变化/);
  assert.doesNotMatch(clinic.restQuestions([sample, { ...old, is_demo: true }]).join(' '), /变化/);
});
