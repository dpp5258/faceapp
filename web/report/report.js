(function () {
  'use strict';

  const { regions, regionNames, svgNode } = window.SkinIsland.reportPortrait;
  const $ = selector => document.querySelector(selector);
  const metrics = [
    { key: 'acne', label: '痘痘', face: 'acne_score', region: 'acne_score', mode: 'acne' },
    { key: 'pore', label: '毛孔', face: 'pore_score', region: 'pore_score', mode: 'texture' },
    { key: 'red', label: '泛红', face: 'redness_score', region: 'red_score', mode: 'redness' },
    { key: 'even', label: '均匀度', face: 'uniform_score', region: 'even_score' },
  ];
  const fmt = value => Number.isFinite(value) ? value.toFixed(1) : '—';
  const pct = value => Math.max(0, Math.min(100, value)) + '%';

  function el(tag, className, content) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (content !== undefined) node.textContent = content;
    return node;
  }

  function regionScore(record, key) {
    const cell = record.region_metrics?.[key];
    return cell?.valid === false ? null : cell?.total_score;
  }

  function metricScore(record, key, metric) {
    if (key === 'all') return record[metric.face];
    const cell = record.region_metrics?.[key];
    if (cell?.valid !== false && !cell?.failed_metrics?.includes(metric.key)) return cell?.[metric.region];
  }

  function renderTrend(record) {
    const chart = $('[data-trend-chart]');
    const note = $('[data-trend-note]');
    note.textContent = '正在读取同口径记录…';
    window.SkinIsland.detectApi.trend(record.algorithm_version).then(result => {
      const points = (result.points || []).filter(point => Number.isFinite(point.skin_score));
      const index = points.findIndex(point => String(point.id) === String(record.id));
      if (index < 0 && result.status === 'ok') {
        note.textContent = '这条记录暂无可比较的全脸趋势。';
        return;
      }
      if (result.status !== 'ok' || index < 2) {
        note.textContent = '本次及此前的同口径记录达到 3 条后可查看变化。';
        return;
      }
      const series = points.slice(Math.max(0, index - 11), index + 1);
      const day = point => point.create_time.slice(5, 10).replace('-', '/');
      const stamp = point => Date.parse(point.create_time.replace(' ', 'T'));
      const start = stamp(series[0]);
      const end = stamp(series.at(-1));
      const svg = svgNode('svg', {
        viewBox: '0 0 260 110', role: 'img', 'aria-label': '同口径全脸综合评分趋势',
      });
      for (const tick of [100, 50, 0]) {
        const y = 8 + (100 - tick) * .8;
        svg.append(svgNode('line', { class: 'chart-gridline', x1: 27, y1: y, x2: 250, y2: y }));
        const label = svgNode('text', { x: 19, y: y + 3, 'text-anchor': 'end' });
        label.textContent = tick;
        svg.append(label);
      }
      const coordinates = series.map((point, i) => [
        28 + 218 * (end > start ? (stamp(point) - start) / (end - start) : i / (series.length - 1)),
        8 + (100 - point.skin_score) * .8
      ]);
      svg.append(svgNode('polyline', { points: coordinates.map(pair => pair.join(',')).join(' ') }));
      coordinates.forEach(([cx, cy], i) => {
        const dot = svgNode('circle', { cx, cy, r: i === coordinates.length - 1 ? 4 : 2.5 });
        const title = svgNode('title');
        title.textContent = series[i].create_time + ' · ' + fmt(series[i].skin_score) + ' 分';
        dot.append(title);
        svg.append(dot);
      });
      for (const [point, x, align] of [[series[0], 28, 'start'], [series.at(-1), 247, 'end']]) {
        const text = svgNode('text', { x, y: 106, 'text-anchor': align });
        text.textContent = day(point);
        svg.append(text);
      }
      const change = series.at(-1).skin_score - series.at(-2).skin_score;
      chart.replaceChildren(svg);
      note.textContent = change === 0 ? '与上次同口径记录持平'
        : '较上次同口径记录 ' + (change > 0 ? '+' : '−') + fmt(Math.abs(change)) + ' 分';
    }).catch(() => { note.textContent = '暂时无法读取同口径记录。'; });
  }

  function mount(record, geometry) {
    if (record.visuals?.native) return mountEvidence(record);
    const box = $('[data-score-card]');
    const header = el('header', 'report-card-head');
    const heading = el('h2', '', '综合评分');
    const scope = el('span');
    header.append(heading, scope);
    const reading = el('div', 'score-reading');
    const dial = svgNode('svg', { viewBox: '0 0 94 94', 'aria-hidden': 'true', class: 'score-dial' });
    const defs = svgNode('defs');
    const gradient = svgNode('linearGradient', { id: 'score-dial-gradient', x2: '80%', y2: '100%' });
    gradient.append(svgNode('stop', { offset: '0%' }), svgNode('stop', { offset: '100%' }));
    defs.append(gradient);
    const track = svgNode('circle', { cx: 47, cy: 47, r: 40, pathLength: 100, class: 'dial-track' });
    const arc = svgNode('circle', { cx: 47, cy: 47, r: 40, pathLength: 100, class: 'dial-arc' });
    dial.append(defs, track, arc);
    const numbers = el('div', 'score-numbers');
    const number = el('strong', 'score-value');
    const unit = el('span', 'score-unit', ' / 100');
    const total = el('div', 'score-total');
    total.append(number, unit);
    numbers.append(total, el('p', '', '图像特征参考分'));
    reading.append(dial, numbers);
    box.replaceChildren(header, reading);

    const metricRows = metrics.map(metric => {
      const item = el('div', 'report-metric');
      item.dataset.metric = metric.key;
      const summary = el('div', 'metric-summary');
      const number = el('strong');
      summary.append(el('span', '', metric.label), number);
      const track = el('div', 'metric-track');
      track.setAttribute('aria-hidden', 'true');
      const fill = el('i');
      track.append(fill);
      item.append(summary, track);
      $('[data-metrics]').append(item);
      return { metric, item, number, fill };
    });

    const chart = $('[data-region-chart]');
    const axis = el('div', 'region-axis');
    for (const tick of ['0', '50', '100']) axis.append(el('span', '', tick));
    chart.append(axis);
    const scoreRows = regions.map(([key, label, name]) => {
      const item = el('div', 'region-chart-row');
      item.dataset.zone = key;
      const text = el('span', 'region-chart-label', label);
      text.title = name;
      const track = el('div', 'region-chart-track');
      track.setAttribute('aria-hidden', 'true');
      const value = regionScore(record, key);
      if (Number.isFinite(value)) {
        const bar = el('i');
        bar.style.width = pct(value);
        bar.classList.toggle('is-zero', value === 0);
        track.append(bar);
      }
      item.append(text, track, el('strong', '', fmt(value)));
      chart.append(item);
      return [key, item];
    });

    const counts = new Map(regions.flatMap(([key, label, name]) => {
      const area = geometry?.regions[key];
      return area ? [[key, { label, name, count: area.spots.length }]] : [];
    }));
    const maxCount = Math.max(1, ...Array.from(counts.values(), item => item.count));
    const candidateRows = Array.from(counts, ([key, { label, name, count }]) => {
      const item = el('div', 'candidate-column');
      item.dataset.zone = key;
      item.title = name + ' · ' + count + ' 处';
      const plot = el('div', 'candidate-scale');
      const bar = el('div', 'candidate-bar');
      bar.style.height = (count / maxCount * 76) + '%';
      bar.append(el('span', '', count));
      plot.append(bar);
      item.append(plot, el('span', 'candidate-label', label));
      $('[data-candidate-chart]').append(item);
      return [key, item];
    });
    const totalCount = Array.from(counts.values(), item => item.count).reduce((a, b) => a + b, 0);
    const scoreNote = $('[data-score-note]');
    const candidateNote = $('[data-candidate-note]');
    candidateNote.textContent = counts.size ? '' : '这条记录暂无点位数据。';
    candidateNote.hidden = Boolean(counts.size);
    renderTrend(record);

    return (key, mode) => {
      const name = regionNames.get(key);
      const score = key === 'all' ? record.skin_score : regionScore(record, key);
      const hasScore = Number.isFinite(score);
      heading.textContent = key === 'all' ? '综合评分' : '分区评分';
      scope.textContent = name;
      number.textContent = fmt(score);
      unit.hidden = !hasScore;
      box.dataset.zone = key;
      arc.style.strokeDasharray = hasScore ? Math.max(0, Math.min(100, score)) + ' 100' : '0 100';

      for (const { metric, item, number, fill } of metricRows) {
        const value = metricScore(record, key, metric);
        number.textContent = fmt(value);
        fill.style.width = Number.isFinite(value) ? pct(value) : '0%';
        item.classList.toggle('is-mode', metric.mode === mode);
      }
      for (const [region, item] of scoreRows) item.classList.toggle('is-active', region === key);
      scoreNote.textContent = key === 'nose' && !record.region_metrics?.nose ? '旧版记录暂无鼻部评分。'
        : key !== 'all' && !hasScore ? '本次未测得该区域评分。' : '';
      scoreNote.hidden = !scoreNote.textContent;

      $('[data-candidate-scope]').textContent = name;
      $('[data-candidate-count]').textContent = key === 'all' && counts.size ? totalCount : counts.get(key)?.count ?? '—';
      for (const [region, item] of candidateRows) item.classList.toggle('is-active', region === key);
      $('[data-report-trend]').hidden = key !== 'all' || mode !== 'overview';
    };
  }

  function mountEvidence(record) {
    const evidence = record.visuals.native;
    const q = evidence.quality;
    const chart = $('[data-region-chart]');
    const metricsBox = $('[data-metrics]');
    const candidateNote = $('[data-candidate-note]');
    const reason = {resolution:'有效脸宽不足', focus:'清晰度不足', exposure_or_glare:'曝光或反光',
      uneven_light:'光照不均', pose:'姿态偏离', occlusion_or_coverage:'有效皮肤面积不足', acne_model_error:'检测模型不可用'};
    const causes = key => {
      const list = key === 'acne' ? evidence.acne.reasons : q[key]?.reasons;
      return Array.isArray(list) && list.length ? '不可分析 · '+list.map(item=>reason[item] || item).join('、') : '此区域暂无有效结果';
    };
    const card = $('[data-score-card]');
    const header = el('header','report-card-head');
    const face = el('span');
    header.append(el('h2','','高清影像测量'),face);
    const pixels = el('strong','native-pixels');
    const legacy = el('details','report-secondary');
    legacy.append(el('summary','','旧版综合参考分 '+fmt(record.skin_score)),el('p','','沿用 '+record.algorithm_version+' 评分口径。'));
    card.replaceChildren(header,pixels,el('span','score-unit',' 有效皮肤像素'),legacy);
    const metricTitle = $('#metrics-title');
    metricTitle.textContent = '局部特征';
    metricTitle.nextElementSibling.textContent = '原照';
    $('[data-report-trend]').hidden = true;
    $('#regions-title').textContent = '相对高红度面积';
    return (key, mode) => {
      const values = evidence.regions[key] || {};
      const name = regionNames.get(key);
      face.textContent = name;
      pixels.textContent = Number.isFinite(values.effective_pixels) ? values.effective_pixels.toLocaleString() : '—';
      card.dataset.zone = key;
      const rows = [
        ['痘痘候选密度', values.acne && values.acne.per_megapixel+' 处/兆像素', 'acne'],
        ['相对高红度面积', values.redness && values.redness.area_percent+'%', 'redness'],
        ['局部纹理强度', values.texture?.relative_strength, 'texture'],
        ['毛孔状候选', values.pore && values.pore.count+' 处', 'pore'],
        ['疑似肤色不均面积', values.pigment && values.pigment.area_percent+'%', 'pigment']
      ];
      metricsBox.replaceChildren();
      for (const [label,value,kind] of rows) {
        const row = el('div','evidence-reading');
        row.append(el('span','',label),el('strong','',value ?? causes(kind)));
        metricsBox.append(row);
      }
      chart.replaceChildren();
      const maximum = Math.max(1, ...regions.map(([id])=>evidence.regions[id]?.redness?.area_percent || 0));
      if (q.redness?.ok) {
        const axis = el('div','region-axis');
        axis.append(el('span','','0%'),el('span','', maximum.toFixed(2)+'%'));
        chart.append(axis);
      }
      for (const [id,label] of regions) {
        const row = el('div','region-chart-row');
        row.dataset.zone = id;
        row.classList.toggle('is-active',id===key);
        const value = evidence.regions[id]?.redness?.area_percent;
        const track = el('div','region-chart-track');
        const bar = el('i');
        bar.style.width = Number.isFinite(value) ? pct(100*value/maximum) : '0%';
        track.append(bar);
        row.append(el('span','',label),track,el('strong','',Number.isFinite(value)?value+'%':'—'));
        chart.append(row);
      }
      if (mode === 'redness' && Array.isArray(values.redness?.histogram) && Array.isArray(evidence.red_bins)) {
        const histogram = el('div','evidence-histogram');
        histogram.setAttribute('aria-label','区域相对红度直方图');
        const maxCount = Math.max(1,...values.redness.histogram);
        values.redness.histogram.forEach((count,index) => {
          const bar = el('i');
          bar.style.height = pct(100*count/maxCount);
          bar.title = evidence.red_bins[index]+' 至 '+evidence.red_bins[index+1]+' a* · '+count+' 像素';
          histogram.append(bar);
        });
        chart.append(histogram);
      }
      if (mode === 'pore' && Array.isArray(values.pore?.diameter_histogram) && Array.isArray(values.pore.diameter_bins_px)) {
        const bins = values.pore.diameter_bins_px;
        const sizes = values.pore.diameter_histogram.map((count,i) => bins[i]+'–'+bins[i+1]+' px · '+count+' 处');
        metricsBox.append(el('p','report-secondary','密度 '+values.pore.per_megapixel+' 处/兆像素。直径分布：'+sizes.join('，')+'。'));
      }
      $('[data-candidate-scope]').textContent = name;
      $('[data-candidate-count]').textContent = values.acne?.count ?? '—';
      candidateNote.hidden = false;
      candidateNote.textContent = values.acne
        ? (/^acne-yolo(?:-v\d+)?:/.test(evidence.acne.method) ? '痘痘专用模型候选' : '传统颜色与形态候选，未使用深度模型')
        : causes('acne');
      const candidateChart = $('[data-candidate-chart]');
      candidateChart.replaceChildren();
      const largest = Math.max(1, ...regions.map(([id])=>evidence.regions[id]?.acne?.count || 0));
      for (const [id,label] of regions) {
        const count = evidence.regions[id]?.acne?.count;
        if (!Number.isFinite(count)) continue;
        const item = el('div','candidate-column');
        item.dataset.zone = id;
        item.classList.toggle('is-active',id===key);
        const plot = el('div','candidate-scale');
        const bar = el('div','candidate-bar');
        bar.style.height = pct(76*count/largest);
        bar.append(el('span','',count));
        plot.append(bar);
        item.append(plot,el('span','candidate-label',label));
        candidateChart.append(item);
      }
    };
  }

  window.SkinIsland.reportData = { mount };
})();
