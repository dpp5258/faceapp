/* Draw stored face geometry on the overview and acne report. */
(function () {
  'use strict';

  const NS = 'http://www.w3.org/2000/svg';
  const REGIONS = [
    ['all', '全脸'], ['forehead', '额头'], ['right_cheek', '本人右脸颊'],
    ['left_cheek', '本人左脸颊'], ['nose', '鼻部'], ['chin', '下巴']
  ];
  let nextClipId = 0;

  function svgNode(name, attributes) {
    const node = document.createElementNS(NS, name);
    for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
    return node;
  }

  function outlinePaths(polygons) {
    return polygons.filter(polygon => polygon.length > 2)
      .map(polygon => 'M' + polygon.map(point => point.join(',')).join('L') + 'Z').join(' ');
  }

  function hasGeometry(visual) {
    return Boolean(visual && visual.version === 1 && visual.regions
      && visual.size && visual.face_outline);
  }

  function renderMap(box, visual, imageUrl, onSelect) {
    if (!hasGeometry(visual)) {
      if (imageUrl) {
        const img = document.createElement('img');
        img.src = imageUrl;
        img.alt = '本次检测照片';
        box.replaceChildren(img);
      }
      return null;
    }
    const [width, height] = visual.size;
    const outline = outlinePaths([visual.face_outline]);
    const svg = svgNode('svg', {
      viewBox: (visual.face_bounds || [0, 0, width, height]).join(' '),
      role: 'img', 'aria-label': '额头、两侧脸颊、鼻部和下巴的分区图'
    });
    svg.append(svgNode('path', { class: 'report-face-outline', d: outline, 'vector-effect': 'non-scaling-stroke' }));
    if (imageUrl) {
      const clipId = 'detect-acne-clip-' + (++nextClipId);
      const defs = svgNode('defs', {});
      const clip = svgNode('clipPath', { id: clipId });
      clip.append(svgNode('path', { d: outline }));
      defs.append(clip);
      svg.append(defs, svgNode('image', {
        x: 0, y: 0, width, height, href: imageUrl, 'clip-path': 'url(#' + clipId + ')',
        class: 'report-face-photo', preserveAspectRatio: 'none'
      }));
    }
    const zones = new Map();
    for (const [key, label] of REGIONS) {
      const area = visual.regions[key];
      if (!area) continue;
      const shape = svgNode('path', {
        class: 'report-face-zone', 'data-region': key,
        d: outlinePaths(area.outlines), 'fill-rule': 'evenodd', 'vector-effect': 'non-scaling-stroke'
      });
      const title = svgNode('title', {});
      title.textContent = label;
      shape.append(title);
      shape.addEventListener('click', () => onSelect(key));
      zones.set(key, shape);
      svg.append(shape);
    }
    box.replaceChildren(svg);
    return {
      select(key) {
        for (const [name, shape] of zones) {
          shape.classList.toggle('is-active', name === key);
          shape.classList.toggle('is-muted', key !== 'all' && name !== key);
        }
      }
    };
  }

  function render(box, visual, imageUrl, onSelect, inspector) {
    if (!hasGeometry(visual)) {
      const empty = document.createElement('p');
      empty.className = 'detect-empty';
      empty.textContent = '这条记录没有痘痘点位。';
      box.replaceChildren(empty);
      return;
    }

    const [width, height] = visual.size;
    const areas = visual.regions;
    const names = new Map(REGIONS);
    let region;
    const controls = document.createElement('div');
    controls.className = 'viewer-controls';

    const toggleLabel = document.createElement('label');
    toggleLabel.className = 'detect-acne-toggle';
    const toggle = document.createElement('input');
    toggle.type = 'checkbox';
    toggle.checked = Boolean(imageUrl);
    toggle.disabled = !imageUrl;
    toggleLabel.append(toggle, '显示原始照片');
    controls.append(toggleLabel);

    const viewport = svgNode('svg', { class: 'detect-acne-viewport', role: 'img' });
    const clipId = 'detect-acne-clip-' + (++nextClipId);
    const clip = svgNode('clipPath', { id: clipId });
    const clipRect = svgNode('rect', {});
    clip.append(clipRect);
    const defs = svgNode('defs', {});
    defs.append(clip);
    const layers = svgNode('g', { 'clip-path': 'url(#' + clipId + ')' });
    const photo = svgNode('image', {
      x: 0, y: 0, width, height, href: imageUrl || '',
      preserveAspectRatio: 'none', visibility: imageUrl ? 'visible' : 'hidden'
    });
    const geometry = svgNode('g', {});
    layers.append(photo, geometry);
    viewport.append(defs, layers);
    const status = document.createElement('p');
    status.className = 'detect-acne-status';
    status.setAttribute('role', 'status');
    const detail = document.createElement('div');
    detail.className = 'acne-point-detail';
    detail.hidden = true;

    function showPoint([x, y], regionName) {
      const size = Math.min(width, height, Math.max(46, (visual.face_bounds?.[2] || width) * .17));
      const cropX = Math.max(0, Math.min(width - size, x - size / 2));
      const cropY = Math.max(0, Math.min(height - size, y - size / 2));
      const crop = svgNode('svg', { viewBox: [cropX, cropY, size, size].join(' '), role: 'img',
        'aria-label': regionName + '的疑似点位原图局部' });
      crop.append(svgNode('image', { x: 0, y: 0, width, height, href: imageUrl, preserveAspectRatio: 'none' }));
      crop.append(svgNode('circle', { cx: x, cy: y, r: size * .07, fill: 'none',
        stroke: '#df365b', 'stroke-width': '1.5', 'vector-effect': 'non-scaling-stroke' }));
      const caption = document.createElement('p');
      caption.textContent = regionName + ' · 疑似点位局部';
      detail.replaceChildren(crop, caption);
      detail.hidden = false;
    }

    const fit = window.SkinIsland.reportRaster.mountZoom(viewport, controls);
    function select(key, notify = true) {
      region = key;
      detail.hidden = true;
      const current = areas[key];
      const all = key === 'all';
      const bounds = current ? current.bounds : visual.face_bounds || [0, 0, width, height];
      fit(bounds);
      ['x', 'y', 'width', 'height'].forEach((name, index) => clipRect.setAttribute(name, bounds[index]));

      const paths = [svgNode('path', {
        class: 'detect-acne-outline',
        d: outlinePaths([visual.face_outline]),
        'vector-effect': 'non-scaling-stroke'
      })];
      const spots = [];
      for (const [name, area] of Object.entries(areas)) {
        if (current && name !== key) continue;
        const shape = svgNode('path', {
          class: 'detect-acne-region-outline',
          d: outlinePaths(area.outlines),
          'fill-rule': 'evenodd',
          'vector-effect': 'non-scaling-stroke'
        });
        if (all) {
          shape.classList.add('is-target');
          shape.addEventListener('click', () => select(name));
        }
        paths.push(shape);
        if (all || current) for (const point of area.spots) spots.push({ point, name });
      }

      if (spots.length) {
        const d = spots.map(({point: [x, y]}) => 'M' + x + ',' + y + 'h0.01').join(' ');
        for (const name of ['detect-acne-dot-halo', 'detect-acne-dot']) {
          paths.push(svgNode('path', {
            class: name, d, 'stroke-linecap': 'round', 'vector-effect': 'non-scaling-stroke'
          }));
        }
        if (imageUrl) for (const [index, {point, name}] of spots.entries()) {
          const [cx, cy] = point;
          const regionName = new Map(REGIONS).get(name);
          const target = svgNode('circle', { class: 'acne-point-target', cx, cy, r: Math.max(5, bounds[2] * .012),
            role: 'button', tabindex: 0, 'aria-label': regionName + '疑似点位 ' + (index + 1) });
          target.addEventListener('click', () => showPoint(point, regionName));
          target.addEventListener('keydown', event => {
            if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); showPoint(point, regionName); }
          });
          paths.push(target);
        }
      }
      geometry.replaceChildren(...paths);
      const label = names.get(key);
      status.textContent = all || current
        ? label + ' · ' + spots.length + ' 处疑似痘痘点位'
        : label + '未取得有效图像';
      if (!imageUrl) status.textContent += ' · 原照片不可用';
      viewport.setAttribute('aria-label', status.textContent);
      if (notify && onSelect) onSelect(key);
    }

    toggle.addEventListener('change', () => {
      photo.setAttribute('visibility', toggle.checked ? 'visible' : 'hidden');
    });
    box.replaceChildren(viewport, controls);
    inspector.append(status, detail);
    select('all', false);
    return { select, get region() { return region; } };
  }

  window.SkinIsland = window.SkinIsland || {};
  window.SkinIsland.acne = { render, renderMap, regions: REGIONS };
})();
