/* Display stored report pictures and the original in the same face coordinates. */
(function () {
  'use strict';

  const NS = 'http://www.w3.org/2000/svg';
  let rasterCount = 0;

  function node(name, attributes) {
    const result = document.createElementNS(NS, name);
    for (const [key, value] of Object.entries(attributes)) result.setAttribute(key, value);
    return result;
  }

  function imageLayer(url, [x, y, width, height]) {
    return node('image', { x, y, width, height, href: url, preserveAspectRatio: 'none' });
  }

  function render(box, { sidebar, geometry, asset, picture, original, alternate, title, regional, onSelect }) {
    const id = 'report-raster-clip-' + (++rasterCount);
    const svg = node('svg', { class: 'report-raster-canvas', role: 'img', 'aria-label': title });
    const defs = node('defs', {});
    const clip = node('clipPath', { id });
    const rect = node('rect', {});
    clip.append(rect);
    defs.append(clip);
    const group = node('g', { 'clip-path': 'url(#' + id + ')' });
    const layers = new Map([
      ['enhanced', { image: imageLayer(picture, asset.bounds), label: title }],
    ]);
    if (original) layers.set('original', { image: imageLayer(original, [0, 0, ...geometry.size]), label: '原图' });
    if (alternate) {
      layers.set(alternate.mode, {
        image: imageLayer(alternate.picture, asset.bounds), label: alternate.label, transparent: alternate.transparent
      });
    }
    for (const layer of layers.values()) group.append(layer.image);
    const outline = node('path', {
      class: 'report-raster-outline', 'fill-rule': 'evenodd', 'vector-effect': 'non-scaling-stroke'
    });
    group.append(outline);
    svg.append(defs, group);

    const controls = document.createElement('div');
    controls.className = 'report-raster-controls';
    const modes = document.createElement('div');
    modes.className = 'report-regions';
    modes.setAttribute('role', 'group');
    modes.setAttribute('aria-label', '图像模式');
    for (const [name, layer] of layers) {
      const button = document.createElement('button');
      button.type = 'button';
      button.dataset.rasterMode = name;
      button.textContent = layer.label;
      button.addEventListener('click', () => setMode(name));
      layer.button = button;
      modes.append(button);
    }
    controls.append(modes);

    const label = document.createElement('p');
    label.className = 'report-secondary report-raster-status';
    label.setAttribute('role', 'status');
    const regionButtons = new Map();
    if (regional) {
      const regions = document.createElement('div');
      regions.className = 'report-regions';
      regions.dataset.textureRegions = '';
      regions.setAttribute('role', 'group');
      regions.setAttribute('aria-label', '纹理查看分区');
      for (const [key, name] of window.SkinIsland.acne.regions) {
        const button = document.createElement('button');
        button.type = 'button';
        button.dataset.region = key;
        button.textContent = name;
        button.addEventListener('click', () => select(key));
        regionButtons.set(key, button);
        regions.append(button);
      }
      controls.append(regions);
    }

    function setMode(mode) {
      for (const [name, layer] of layers) {
        layer.image.setAttribute('visibility', name === mode ? 'visible' : 'hidden');
        layer.button.setAttribute('aria-pressed', String(name === mode));
      }
      const active = layers.get(mode);
      outline.setAttribute('visibility', active.transparent ? 'hidden' : 'visible');
      svg.classList.toggle('is-transparent', Boolean(active.transparent));
      svg.setAttribute('aria-label', mode === 'original' ? title + '原图对照' : active.label);
    }

    function select(key) {
      const area = regional ? geometry.regions[key] : null;
      const [ax, ay, aw, ah] = asset.bounds;
      const bounds = area ? [
        Math.max(ax, area.bounds[0]), Math.max(ay, area.bounds[1]),
        Math.min(ax + aw, area.bounds[0] + area.bounds[2]),
        Math.min(ay + ah, area.bounds[1] + area.bounds[3]),
      ] : [ax, ay, ax + aw, ay + ah];
      const viewport = [bounds[0], bounds[1], bounds[2] - bounds[0], bounds[3] - bounds[1]];
      svg.setAttribute('viewBox', viewport.join(' '));
      ['x', 'y', 'width', 'height'].forEach((name, index) => rect.setAttribute(name, viewport[index]));
      outline.setAttribute('d', area ? area.outlines.filter(path => path.length > 2)
        .map(path => 'M' + path.map(point => point.join(',')).join('L') + 'Z').join(' ') : '');
      if (regional) {
        for (const [name, button] of regionButtons) button.setAttribute('aria-pressed', String(name === key));
        label.textContent = key !== 'all' && !area
          ? regionButtons.get(key).textContent + '未取得有效图像，当前显示全脸。' : '';
        if (onSelect) onSelect(key);
      }
      label.hidden = !label.textContent;
    }

    box.replaceChildren(svg);
    sidebar.replaceChildren(controls, label);
    setMode('enhanced');
    return { select };
  }

  window.SkinIsland.reportRaster = { render };
})();
