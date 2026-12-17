(async function () {
  'use strict';
  const url = new URL(location.href);
  const view = url.searchParams.get('view');
  if (view === 'records') {
    location.replace('./records/');
    return;
  }
  if (view === 'detect') {
    url.searchParams.delete('view');
    window.history.replaceState(window.history.state, '', url);
  }
  const api = window.SkinIsland.detectApi;
  const get = id => document.getElementById(id);
  if (!api.isLoggedIn()) return;

  function showMember(signedIn) {
    get('home-insights').hidden = !signedIn;
    get('home-login').hidden = signedIn;
    get('home-guest-note').hidden = signedIn;
  }

  const status = get('latest-status');
  const trendStatus = get('latest-trend');
  showMember(true);
  status.textContent = '正在读取检测记录…';
  trendStatus.textContent = '正在读取肌肤变化…';
  const [history, care, trend, plan] = await Promise.allSettled([api.history(1, 1), api.careOverview(1), api.trend(), api.weeklyCarePlan(SkinCare.careWeek().key)]);
  if (!api.isLoggedIn()) {
    showMember(false);
    return;
  }
  if (history.status === 'fulfilled') {
    const item = history.value.items[0];
    if (item) {
      const link = get('latest-link');
      link.href = api.reportUrl(item.id);
      const score = item.skin_score;
      get('latest-score').textContent = Number.isFinite(score) ? score.toFixed(1) : '—';
      get('latest-unit').hidden = !Number.isFinite(score);
      const date = get('latest-time');
      date.textContent = item.create_time?.slice(0, 16) || '时间未记录';
      if (item.create_time) date.dateTime = item.create_time.replace(' ', 'T');
      link.hidden = false;
      status.textContent = '';
      if (item.image_path) {
        api.imageUrl(item.id).then(url => {
          const photo = get('latest-image');
          photo.src = url;
          photo.hidden = false;
        }).catch(() => {
          if (!api.isLoggedIn()) showMember(false);
        });
      }
    } else status.textContent = '完成首次检测后，可在这里查看影像和评分。';
  } else status.textContent = '暂时无法读取检测记录。';

  if (care.status === 'fulfilled') {
    const { profile, entries } = care.value;
    const summary = [profile.type === '未填写' ? '' : profile.type, ...profile.concerns].filter(Boolean).join(' · ');
    if (summary) get('home-profile').textContent = summary;
    if (entries.length) get('home-diary').textContent = '最近一次记录 · ' + SkinCare.entryDay(entries[0]);
  }
  if (plan.status === 'fulfilled' && plan.value.items.length) {
    const tasks = plan.value.items;
    get('home-plan').textContent = '已完成 ' + tasks.filter(item => item.completed).length + ' / ' + tasks.length + ' 项';
  }
  const chart = get('home-chart');
  const points = trend.status === 'fulfilled' && trend.value.status === 'ok'
    ? trend.value.points.filter(point => Number.isFinite(point.skin_score)) : [];
  chart.hidden = !window.SkinIsland.seriesChart.render(chart, points);
  if (chart.hidden) {
    trendStatus.textContent = trend.status === 'rejected' ? '暂时无法读取趋势。' : '累计三次同口径检测后可查看趋势。';
  } else {
    const change = points.at(-1).skin_score - points.at(-2).skin_score;
    trendStatus.textContent = Math.abs(change) < .05 ? '最近两次同口径综合评分持平'
      : '较上次同口径检测 ' + (change > 0 ? '+' : '−') + Math.abs(change).toFixed(1) + ' 分';
  }
})();
