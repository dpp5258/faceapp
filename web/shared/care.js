// Shared by the professional pages and the island. Weeks start on local Monday.
const SkinCare = (() => {
'use strict';
const SKIN_TYPES = ['未填写', '不确定', '干性', '油性', '混合性', '中性'];
const SKIN_CONCERNS = ['干燥紧绷', '出油', '泛红', '痘痘印记', '毛孔纹理'];
const CARE_FEELINGS = ['无明显不适', '干燥', '紧绷', '出油', '泛红'];

function careDay(date) {
  return [date.getFullYear(), date.getMonth() + 1, date.getDate()].map(v => String(v).padStart(2,'0')).join('-');
}

function careStart(days) {
  const start = new Date();
  start.setDate(start.getDate() - days + 1);
  return careDay(start);
}

function entryDay(entry) {
  return careDay(new Date(entry.created_at.replace(' ', 'T')));
}

// Diary pagination is by time, then id, newest first. Fetch through the whole boundary day.
async function careEntriesThrough(data, api, active, firstDay) {
  while (active() && data.next_before != null && entryDay(data.entries.at(-1)) >= firstDay) {
    const page = await api.careOverview(50, data.next_before);
    if (!active()) return;
    data.entries.push(...page.entries);
    data.next_before = page.next_before;
  }
}

function careSummary(entries) {
  const start = careStart(30);
  const recent = entries.filter(entry => entryDay(entry) >= start);
  if (!recent.length) return '最近还没有记录。写下今天的感受，慢慢积累自己的观察。';
  const counts = new Map();
  for (const entry of recent) {
    for (const feeling of entry.feelings) counts.set(feeling, (counts.get(feeling) || 0) + 1);
  }
  const top = [...counts].sort((a,b) => b[1] - a[1]).slice(0, 3);
  const days = new Set(recent.map(entryDay)).size;
  return `你在 ${days} 天里写下了 ${recent.length} 篇日记。` +
    (top.length ? '你记录的感受有' + top.map(([label,n]) => `「${label}」${n} 次`).join('、') + '。' : '');
}

// Only compare the latest assessment when it belongs to the backend's comparable series.
function careDelta(record, points) {
  if (points.length < 2 || points.at(-1).id !== record.id ||
      !Number.isFinite(record.skin_score) || !Number.isFinite(points.at(-2).skin_score)) return '暂时没有可对比的同条件记录';
  const previous = points.at(-2);
  const diff = Number((record.skin_score - previous.skin_score).toFixed(1));
  const date = previous.create_time.slice(5,10).replace('-', '/');
  return `较 ${date} 同条件检测` + (diff ? ` ${diff > 0 ? '+' : ''}${diff.toFixed(1)} 分` : '持平');
}

async function careComparison(api, record, target, active, expired) {
  try {
    const report = await api.trend();
    if (active()) target.textContent = careDelta(record, report.points);
  } catch (error) {
    if (!active()) return;
    if (!api.isLoggedIn()) expired();
    else target.textContent = api.friendly(error);
  }
}

function careWeek(today = new Date()) {
  const monday = new Date(today);
  monday.setDate(monday.getDate() - (monday.getDay() + 6) % 7);
  return { key: careDay(monday), label: careWeekLabel(monday) };
}

function careWeekLabel(monday, showYear = false) {
  const sunday = new Date(monday);
  sunday.setDate(sunday.getDate() + 6);
  const format = new Intl.DateTimeFormat('zh-CN', { month: 'long', day: 'numeric' });
  const year = showYear ? monday.getFullYear() + '年' : '';
  const endYear = sunday.getFullYear() !== monday.getFullYear() ? sunday.getFullYear() + '年' : '';
  return year + format.format(monday) + ' 至 ' + endYear + format.format(sunday);
}

return {SKIN_TYPES, SKIN_CONCERNS, CARE_FEELINGS, careDay, entryDay, careStart, careEntriesThrough, careSummary, careDelta, careComparison, careWeek, careWeekLabel};
})();
