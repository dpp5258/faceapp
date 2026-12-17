import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const source = readFileSync(new URL('../web/shared/care.js', import.meta.url), 'utf8');
const cottage = vm.runInNewContext(source + '\nSkinCare');

test('weekly plans agree across Sunday and the year boundary', () => {
  assert.equal(cottage.careWeek(new Date(2027,0,3,23,59)).key, '2026-12-28');
  assert.equal(cottage.careWeek(new Date(2027,0,4,0,1)).key, '2027-01-04');
});

test('calendar fetches the whole boundary day, including entries across pages', async () => {
  const item = day => ({created_at: day + 'T14:00:00'});
  const data = {entries:[item('2026-01-01')], next_before:3};
  const calls = [];
  await cottage.careEntriesThrough(data, {
    async careOverview(limit, before) {
      calls.push(before);
      return {entries:[item(before === 3 ? '2026-01-01' : '2025-12-31')], next_before:before-1};
    }
  }, () => true, '2026-01-01');
  assert.deepEqual(calls,[3,2]);
  assert.equal(data.entries.length,3);
  assert.equal(data.next_before,1);
});

test('closing the cottage stops page loading and leaves the existing page alone', async () => {
  let active = true;
  const data = {entries:[{created_at:'2026-01-02T01:00:00'}],next_before:2};
  await cottage.careEntriesThrough(data, {
    async careOverview() {
      active = false;
      return {entries:[{created_at:'2026-01-01T12:00:00'}],next_before:null};
    }
  }, () => active, '2026-01-01');
  assert.equal(data.entries.length,1);
  assert.equal(data.next_before,2);
});

test('summary counts days separately from entries and excludes older notes', () => {
  const today = new Date().toISOString();
  const summary = cottage.careSummary([
    {created_at:today,feelings:['干燥']},
    {created_at:today,feelings:['干燥','泛红']},
    {created_at:'2000-01-01T10:00:00Z',feelings:['紧绷']},
  ]);
  assert.match(summary,/1 天里写下了 2 篇/);
  assert.match(summary,/干燥」2 次/);
  assert.doesNotMatch(summary,/紧绷/);
});

test('comparison is suppressed when the latest record was excluded from the trend', () => {
  const record = {id:3,skin_score:73.3};
  const previous = {id:1,create_time:'2026-12-10 08:00:00',skin_score:71.1};
  assert.match(cottage.careDelta(record,[previous, record]),/\+2.2 分/);
  assert.match(cottage.careDelta(record,[previous, {...record,id:2}]),/暂时没有/);
  assert.match(cottage.careDelta(record,[record]),/暂时没有/);
});
