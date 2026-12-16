(function () {
  'use strict';

  const metrics = {
    skin_score: '综合分', acne_score: '痘痘', pore_score: '毛孔',
    redness_score: '泛红', uniform_score: '均匀度'
  };
  const svgNamespace = 'http://www.w3.org/2000/svg';

  function svgElement(tag, attributes) {
    const element = document.createElementNS(svgNamespace, tag);
    for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
    return element;
  }

  function drawChart(container, points, metric, api) {
    const svg = svgElement('svg', {
      viewBox: '0 0 420 176', role: 'img',
      'aria-label': metrics[metric] + '趋势，纵轴 0 至 100 分'
    });
    const y = score => 156 - score * 1.4;
    for (const ticks of [0, 25, 50, 75, 100]) {
      const grid = svgElement('line', { x1: 36, x2: 408, y1: y(ticks), y2: y(ticks) });
      const tick = svgElement('text', { x: 29, y: y(ticks) + 4, 'text-anchor': 'end' });
      tick.textContent = ticks;
      svg.append(grid, tick);
    }

    const times = points.map(point => Date.parse(String(point.create_time).replace(' ', 'T')));
    const span = times.at(-1) - times[0];
    const hasTimeAxis = times.every(Number.isFinite) && span > 0;
    const coords = points.map((point, index) => {
      const offset = hasTimeAxis
        ? (times[index] - times[0]) / span : index / (points.length - 1);
      return [36 + 372 * offset, y(point[metric])];
    });
    svg.append(svgElement('polyline', { points: coords.map(pair => pair.join(',')).join(' ') }));
    coords.forEach(([cx, cy], index) => {
      const dot = svgElement('circle', { cx, cy, r: 3 });
      const title = svgElement('title', {});
      title.textContent = `${points[index].create_time} · ${points[index][metric].toFixed(1)} 分`;
      const link = svgElement('a', { href: api.reportUrl(points[index].id), 'aria-label': title.textContent });
      link.append(title, dot);
      svg.append(link);
    });

    const dates = document.createElement('p');
    dates.className = 'detect-trend-dates';
    for (const point of [points[0], points.at(-1)]) {
      const date = document.createElement('span');
      date.textContent = point.create_time.slice(0, 10);
      dates.append(date);
    }

    const details = document.createElement('details');
    const summary = document.createElement('summary');
    summary.textContent = `查看 ${points.length} 个数据点`;
    const list = document.createElement('ol');
    for (const point of points) {
      const item = document.createElement('li');
      const link = document.createElement('a');
      link.href = api.reportUrl(point.id);
      link.textContent = `${point.create_time} · ${point[metric].toFixed(1)} 分`;
      item.append(link);
      list.append(item);
    }
    details.append(summary, list);
    container.replaceChildren(svg, dates, details);
  }

  function render(panel, api, onExpired, options = {}) {
    panel.innerHTML = `<h2>皮肤趋势</h2>
      <div class="detect-trend-controls" hidden>
        <label>算法版本 <select data-trend-version aria-label="算法版本"></select></label>
        <label data-trend-metric-label>指标 <select data-trend-metric aria-label="指标"></select></label>
      </div>
      <p class="detect-trend-protocol"></p>
      <p class="detect-trend-status" role="status"></p>
      <div class="detect-trend-chart"></div>`;
    const controls = panel.querySelector('.detect-trend-controls');
    const version = panel.querySelector('[data-trend-version]');
    const metric = panel.querySelector('[data-trend-metric]');
    const metricLabel = panel.querySelector('[data-trend-metric-label]');
    let period;
    if (options.cottage || options.clinic) {
      const details = document.createElement('details');
      details.className = 'care-protocol';
      details.innerHTML = '<summary>检测条件</summary>';
      details.append(version.parentElement, panel.querySelector('.detect-trend-protocol'));
      controls.after(details);
      controls.insertAdjacentHTML('afterbegin', '<select aria-label="趋势时间范围"><option value="7">近 7 天</option><option value="30" selected>近 30 天</option><option value="">全部时间</option></select>');
      period = controls.firstElementChild;
      period.dataset.period='';
      if(['7','30',''].includes(options.state?.get('days')))period.value=options.state.get('days');
      period.onchange = load;
    }
    const protocol = panel.querySelector('.detect-trend-protocol');
    const status = panel.querySelector('.detect-trend-status');
    const chart = panel.querySelector('.detect-trend-chart');
    let points = [];
    let requestId = 0;

    for (const [key, label] of Object.entries(metrics)) metric.add(new Option(label, key));
    const preset=options.state?.get('metric');
    if(Object.hasOwn(metrics,preset))metric.value=preset;
    let selectedVersion=options.state?.get('version')||'';
    const summary=document.createElement('div');
    if(options.clinic){
      summary.className='trend-snapshot';
      chart.before(summary);
    }
    function renderSeries(){
      if(options.clinic){
        const key=metric.value,latest=points.at(-1),previous=points.at(-2);
        summary.textContent=metrics[key]+'　'+latest[key].toFixed(1)+' 分　 ·　较上次 '+
          clinicDiff(latest[key],previous[key])+'　 ·　'+points.length+' 次同条件检测';
      }
      drawChart(chart, points, metric.value, api);
    }
    metric.onchange = renderSeries;

    async function load() {
      const current = ++requestId;
      const selection = selectedVersion || version.value;
      selectedVersion='';summary.textContent='';
      chart.replaceChildren();
      metricLabel.hidden = true;
      protocol.textContent = '';
      if (!api || !api.isLoggedIn()) {
        controls.hidden = true;
        status.textContent = '请在皮肤观察室登录，再查看你的检测趋势。';
        return;
      }
      status.textContent = '正在加载检测趋势…';
      try {
        const report = await api.trend(selection, period?.value);
        if (current !== requestId || !status.isConnected) return;
        version.replaceChildren(new Option('最新可用版本', ''));
        for (const name of report.available_versions) version.add(new Option(name, name));
        version.value = report.available_versions.includes(selection) ? selection : '';
        controls.hidden = report.available_versions.length === 0;
        if (period) version.closest('details').hidden = controls.hidden;
        protocol.textContent = report.protocol_label || '';
        status.textContent = report.reason;
        points = report.points;
        if (report.status === 'ok') {
          metricLabel.hidden = false;
          renderSeries();
        }
      } catch (error) {
        if (current !== requestId || !status.isConnected) return;
        if (!api.isLoggedIn()) {
          controls.hidden = true;
          onExpired();
        }
        status.textContent = api.friendly(error);
      }
    }

    version.onchange = load;
    load();
  }

  window.SkinIsland = window.SkinIsland || {};
  window.SkinIsland.trend = { render };
})();
