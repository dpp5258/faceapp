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

  function render(box, visual, imageUrl, onSelect) {
    if (!hasGeometry(visual)) {
      const empty = document.createElement('p');
      empty.className = 'detect-empty';
      empty.textContent = '这条记录没有痘痘点位。';
      box.replaceChildren(empty);
      return;
    }

    const [width, height] = visual.size;
    const areas = visual.regions;
    const activeButtons = new Map();
    const controls = document.createElement('div');
    controls.className = 'detect-acne-controls';
    controls.setAttribute('role', 'group');
    controls.setAttribute('aria-label', '面部分区');
    for (const [key, name] of REGIONS) {
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = name;
      button.addEventListener('click', () => select(key));
      activeButtons.set(key, button);
      controls.append(button);
    }

    const toggleLabel = document.createElement('label');
    toggleLabel.className = 'detect-acne-toggle';
    const toggle = document.createElement('input');
    toggle.type = 'checkbox';
    toggle.checked = Boolean(imageUrl);
    toggle.disabled = !imageUrl;
    toggleLabel.append(toggle, '显示人脸照片');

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

    function select(key) {
      for (const [buttonKey, button] of activeButtons) {
        button.setAttribute('aria-pressed', String(buttonKey === key));
      }
      const current = areas[key];
      const all = key === 'all';
      const bounds = current ? current.bounds : visual.face_bounds || [0, 0, width, height];
      viewport.setAttribute('viewBox', bounds.join(' '));
      ['x', 'y', 'width', 'height'].forEach((name, index) => clipRect.setAttribute(name, bounds[index]));

      const paths = [svgNode('path', {
        class: 'detect-acne-outline',
        d: outlinePaths([visual.face_outline]),
        'vector-effect': 'non-scaling-stroke'
      })];
      let spots = [];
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
        if (all || current) spots = spots.concat(area.spots);
      }

      if (spots.length) {
        const d = spots.map(([x, y]) => 'M' + x + ',' + y + 'h0.01').join(' ');
        for (const name of ['detect-acne-dot-halo', 'detect-acne-dot']) {
          paths.push(svgNode('path', {
            class: name, d, 'stroke-linecap': 'round', 'vector-effect': 'non-scaling-stroke'
          }));
        }
      }
      geometry.replaceChildren(...paths);
      const label = activeButtons.get(key).textContent;
      status.textContent = all || current
        ? label + ' · ' + spots.length + ' 处疑似痘痘点位'
        : label + '未取得有效图像';
      if (!imageUrl) status.textContent += ' · 原照片不可用';
      viewport.setAttribute('aria-label', status.textContent);
      if (onSelect) onSelect(key);
    }

    toggle.addEventListener('change', () => {
      photo.setAttribute('visibility', toggle.checked ? 'visible' : 'hidden');
    });
    box.replaceChildren(controls, toggleLabel, viewport, status);
    select('all');
    return { select };
  }

  window.SkinIsland = window.SkinIsland || {};
  window.SkinIsland.acne = { render, renderMap, regions: REGIONS };
})();
