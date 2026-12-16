(function () {
  'use strict';

  const ns = 'http://www.w3.org/2000/svg';
  function element(tag, attributes, text) {
    const node = document.createElementNS(ns, tag);
    for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function render(container, points, metric = 'skin_score') {
    container.replaceChildren();
    container.dataset.metric = metric;
    const latest = points.filter(point => Number.isFinite(point[metric])).slice(-18);
    if (latest.length < 3) return false;

    const left = 36, right = 579, top = 12, bottom = 129;
    const dates = latest.map(point => Date.parse(point.create_time.replace(' ', 'T')));
    const timeSpan = dates.at(-1) - dates[0];
    const coords = latest.map((point, index) => {
      const fraction = timeSpan > 0 && Number.isFinite(dates[index])
        ? (dates[index] - dates[0]) / timeSpan : index / (latest.length - 1);
      return [left + (right - left) * fraction, bottom - (bottom - top) * point[metric] / 100];
    });
    const svg = element('svg', { viewBox: '0 0 600 155', role: 'img', 'aria-label': '同口径评分趋势' });
    for (const score of [0, 25, 50, 75, 100]) {
      const y = bottom - (bottom - top) * score / 100;
      svg.append(element('line', { class: 'series-guide', x1: left, x2: right, y1: y, y2: y }),
        element('text', { x: left - 9, y: y + 3, 'text-anchor': 'end' }, score));
    }
    const path = coords.map(pair => pair.join(',')).join(' ');
    svg.append(element('polygon', { class: 'series-area', points: left + ',' + bottom + ' ' + path + ' ' + right + ',' + bottom }),
      element('polyline', { class: 'series-line', points: path }));
    for (const [index, [cx, cy]] of coords.entries()) {
      const marker = element('circle', { class: 'series-point', cx, cy, r: index === coords.length - 1 ? 4 : 2.7 });
      marker.append(element('title', {}, latest[index].create_time + ' · ' + latest[index][metric].toFixed(1) + ' 分'));
      svg.append(marker);
    }
    const firstTime = latest[0].create_time;
    const lastTime = latest.at(-1).create_time;
    const sameDay = firstTime.slice(0, 10) === lastTime.slice(0, 10);
    const sameMinute = sameDay && firstTime.slice(11, 16) === lastTime.slice(11, 16);
    for (const [time, x, align] of [[firstTime, left, 'start'], [lastTime, right, 'end']]) {
      const label = sameDay ? time.slice(11, sameMinute ? 19 : 16) : time.slice(5, 10).replace('-', '/');
      svg.append(element('text', { x, y: 148, 'text-anchor': align }, label));
    }
    container.append(svg);
    return true;
  }

  window.SkinIsland.seriesChart = { render };
})();
