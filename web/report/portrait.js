(function () {
  'use strict';

  const NS = 'http://www.w3.org/2000/svg';
  const regions = [
    ['forehead', '额头', '额头'], ['left_cheek', '左颊', '本人左脸颊'],
    ['nose', '鼻部', '鼻部'], ['right_cheek', '右颊', '本人右脸颊'], ['chin', '下巴', '下巴']
  ];
  const regionNames = new Map([['all', '全脸'], ...regions.map(([key, , name]) => [key, name])]);

  function svgNode(name, attributes = {}) {
    const element = document.createElementNS(NS, name);
    for (const [key, value] of Object.entries(attributes)) element.setAttribute(key, value);
    return element;
  }

  function paths(polygons) {
    return polygons.filter(points => points.length > 2)
      .map(points => 'M' + points.map(point => point.join(',')).join('L') + 'Z').join(' ');
  }

  function placeImage(image, source) {
    if (!source) {
      image.setAttribute('visibility', 'hidden');
      return;
    }
    if (image.getAttribute('href') !== source.url) image.setAttribute('href', source.url);
    ['x', 'y', 'width', 'height'].forEach((key, index) => image.setAttribute(key, source.bounds[index]));
    image.setAttribute('visibility', 'visible');
  }

  function mount(container, geometry, original, { explore, lock }) {
    const stage = container.closest('.report-stage');
    const callout = stage.querySelector('[data-callout]');
    const tools = stage.querySelector('[data-zoom-tools]');
    if (!geometry) {
      if (original) {
        const image = document.createElement('img');
        image.src = original.url;
        image.alt = '原始检测照片';
        container.append(image);
      }
      return null;
    }

    const face = paths([geometry.face_outline]);
    const bounds = geometry.face_bounds || [0, 0, ...geometry.size];
    const svg = svgNode('svg', { class: 'report-portrait', 'aria-label': '可交互面部影像' });
    const defs = svgNode('defs');
    const blur = bounds[2] * .032;
    const [x, y, width, height] = bounds;
    const extent = { x: x - blur * 4, y: y - blur * 4, width: width + blur * 8, height: height + blur * 8 };
    const feather = svgNode('filter', { id: 'portrait-edge-feather', filterUnits: 'userSpaceOnUse', ...extent });
    feather.append(svgNode('feGaussianBlur', { stdDeviation: blur }));
    const matte = svgNode('mask', { id: 'portrait-face-matte', maskUnits: 'userSpaceOnUse', ...extent });
    matte.append(svgNode('path', {
      d: face, fill: 'white', stroke: 'white', 'stroke-width': blur * 1.5, filter: 'url(#portrait-edge-feather)',
    }));
    const compareClip = svgNode('clipPath', { id: 'portrait-compare-clip' });
    const compareRect = svgNode('rect');
    compareClip.append(compareRect);
    defs.append(feather, matte, compareClip);
    const silhouette = svgNode('path', { d: face, class: 'portrait-silhouette' });
    const imageGroup = svgNode('g');
    const base = svgNode('image', { preserveAspectRatio: 'none' });
    const extra = svgNode('image', { preserveAspectRatio: 'none' });
    const divider = svgNode('line', { class: 'portrait-divider', 'vector-effect': 'non-scaling-stroke' });
    imageGroup.append(base, extra, divider);
    const zones = svgNode('g');
    const points = svgNode('g', { class: 'portrait-points' });
    const regionPaths = new Map();
    const pointTargets = new Map();
    for (const [key, , name] of regions) {
      const area = geometry.regions[key];
      if (!area) continue;
      const zone = svgNode('path', {
        d: paths(area.outlines), 'fill-rule': 'evenodd', 'vector-effect': 'non-scaling-stroke',
        class: 'portrait-zone', 'data-zone': key, 'data-face-hit': key,
      });
      regionPaths.set(key, zone);
      zones.append(zone);
      const group = svgNode('g', { 'data-zone': key });
      points.append(group);
      area.spots.forEach(([x, y], index) => {
        const radius = Math.max(4, bounds[2] * .012);
        const target = svgNode('circle', {
          cx: x, cy: y, r: radius, class: 'portrait-point', 'data-face-hit': key,
          tabindex: '0', role: 'button', 'aria-label': name + '疑似点位 ' + (index + 1),
          'vector-effect': 'non-scaling-stroke',
        });
        const point = { key, x, y, index };
        pointTargets.set(target, point);
        group.append(target);
      });
    }
    svg.append(defs, silhouette, imageGroup, zones, points);
    container.append(svg);

    let area = 'all';
    let selectedPoint = null;
    let pinned = false;
    let fullPhoto = false;
    let layer = {};
    let view = bounds;
    function placeCallout() {
      const shape = regionPaths.get(area);
      const matrix = svg.getScreenCTM();
      if (!shape || !matrix) {
        callout.hidden = true;
        return;
      }
      const zone = shape.getBBox();
      const center = new DOMPoint(selectedPoint?.x ?? zone.x + zone.width / 2,
        selectedPoint?.y ?? zone.y + zone.height / 2).matrixTransform(matrix);
      const frame = callout.parentElement.getBoundingClientRect();
      const x = center.x - frame.left;
      const y = center.y - frame.top;
      const inside = x > 10 && x < frame.width - 10 && y > 18 && y < frame.height - 18;
      callout.hidden = !inside;
      if (!inside) return;
      callout.style.left = x + 'px';
      callout.style.top = y + 'px';
      callout.classList.toggle('on-left', x + 155 > frame.width);
    }

    function updateClip() {
      const [x, y, width, height] = view;
      const split = x + width * layer.amount;
      [['x', split], ['y', y], ['width', width], ['height', height]].forEach(([key, value]) => {
        compareRect.setAttribute(key, value);
      });
      [['x1', split], ['x2', split], ['y1', y], ['y2', y + height]].forEach(([key, value]) => {
        divider.setAttribute(key, value);
      });
    }

    const fit = window.SkinIsland.reportRaster.mountZoom(svg, tools, {
      fullscreen: stage,
      onView(nextView) { view = nextView; if (layer.compare) updateClip(); placeCallout(); },
    });
    fit(bounds);
    new ResizeObserver(placeCallout).observe(container);

    svg.addEventListener('pointermove', event => {
      if (event.pointerType === 'touch' || event.buttons) return;
      const target = event.target.closest('[data-face-hit]');
      explore(target?.dataset.faceHit || 'all', pointTargets.get(target) || null);
    });
    svg.addEventListener('pointerleave', () => explore('all', null));
    svg.addEventListener('click', event => {
      const target = event.target.closest('[data-face-hit]');
      if (target) lock(target.dataset.faceHit, pointTargets.get(target) || null);
    });
    points.addEventListener('focusin', event => {
      const point = pointTargets.get(event.target);
      if (point) explore(point.key, point);
    });
    points.addEventListener('focusout', () => explore('all', null));
    points.addEventListener('keydown', event => {
      const point = pointTargets.get(event.target);
      if (point && (event.key === 'Enter' || event.key === ' ')) {
        event.preventDefault();
        lock(point.key, point);
      }
    });

    return {
      select(key, point, locked) {
        if (key === area && point === selectedPoint && locked === pinned) return;
        area = key;
        selectedPoint = point;
        pinned = locked;
        for (const [name, path] of regionPaths) {
          path.classList.toggle('is-active', name === key);
          path.classList.toggle('is-muted', key !== 'all' && name !== key);
        }
        for (const [target, data] of pointTargets) {
          target.classList.toggle('is-active', point === data);
          target.classList.toggle('is-muted', key !== 'all' && data.key !== key);
        }
        callout.textContent = point ? regionNames.get(key) + ' · 点位 ' + (point.index + 1) : regionNames.get(key);
        callout.classList.toggle('is-pinned', locked);
        callout.dataset.zone = key;
        placeCallout();
      },
      setLayer(next) {
        if (Object.keys(next).every(key => next[key] === layer[key])) return;
        layer = next;
        placeImage(base, layer.base);
        placeImage(extra, layer.extra);
        if (!layer.full && layer.base && layer.base === original) {
          base.setAttribute('mask', 'url(#portrait-face-matte)');
        } else base.removeAttribute('mask');
        silhouette.setAttribute('visibility', layer.base || layer.extra ? 'hidden' : 'visible');
        extra.setAttribute('opacity', layer.overlay ? layer.amount : 1);
        if (layer.compare) {
          extra.setAttribute('clip-path', 'url(#portrait-compare-clip)');
          updateClip();
        } else extra.removeAttribute('clip-path');
        divider.setAttribute('visibility', layer.compare ? 'visible' : 'hidden');
        points.toggleAttribute('hidden', !layer.points);
        zones.classList.toggle('quiet', Boolean(layer.full));
        if (fullPhoto !== Boolean(layer.full)) {
          fullPhoto = Boolean(layer.full);
          fit(fullPhoto ? original.bounds : bounds);
        }
      },
    };
  }

  function thumbnails(container) {
    const figures = Array.from({ length: 2 }, () => {
      const figure = document.createElement('figure');
      const image = svgNode('image', { preserveAspectRatio: 'none' });
      const svg = svgNode('svg', { 'aria-hidden': 'true', preserveAspectRatio: 'xMidYMid slice' });
      const label = document.createElement('figcaption');
      svg.append(image);
      figure.append(svg, label);
      container.append(figure);
      return { figure, image, svg, label };
    });
    return (sources, bounds) => {
      figures.forEach(({ figure, image, svg, label }, index) => {
        const source = sources[index];
        figure.hidden = !source;
        if (!source) return;
        placeImage(image, source);
        svg.setAttribute('viewBox', (source.crop || bounds || source.bounds).join(' '));
        label.textContent = source.title;
      });
      container.classList.toggle('is-empty', !sources.length);
      container.classList.toggle('is-pair', sources.length > 1);
    };
  }

  window.SkinIsland.reportPortrait = { regions, regionNames, mount, thumbnails, svgNode };
})();
