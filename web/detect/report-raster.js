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

  function mountZoom(svg, container, { fullscreen = svg, onView = () => {} } = {}) {
    const tools = document.createElement('div');
    tools.className = 'image-tools';
    let bounds, zoom = 1, offset = [0,0], origin;
    function button(symbol, label, action) {
      const control = document.createElement('button');
      control.type = 'button'; control.textContent = symbol; control.title = label;
      control.setAttribute('aria-label',label); control.onclick = action;
      tools.append(control);
      return control;
    }
    const smaller = button('−','缩小',() => { zoom = Math.max(1, zoom - .5); draw(); });
    const reset = button('100%','重置视图',() => { zoom = 1; offset = [0,0]; draw(); });
    reset.className = 'zoom-value';
    const larger = button('+','放大',() => { zoom = Math.min(4, zoom + .5); draw(); });
    if (fullscreen.requestFullscreen) button('⛶','全屏',() => fullscreen.requestFullscreen().catch(() => {}));
    function draw() {
      if (!bounds) return;
      const [x,y,w,h] = bounds;
      const width = w/zoom, height = h/zoom;
      const dx = (w-width)/2, dy = (h-height)/2;
      offset = [Math.max(-dx,Math.min(dx,offset[0])),Math.max(-dy,Math.min(dy,offset[1]))];
      const view = [x+dx+offset[0],y+dy+offset[1],width,height];
      svg.setAttribute('viewBox',view.join(' '));
      svg.classList.toggle('can-pan', zoom > 1);
      reset.textContent = Math.round(zoom*100) + '%';
      smaller.disabled = zoom === 1;
      larger.disabled = zoom === 4;
      onView(view);
    }
    svg.addEventListener('pointerdown', event => {
      if (zoom === 1 || event.button !== 0) return;
      origin = [event.clientX,event.clientY];
    });
    svg.addEventListener('pointermove', event => {
      if (!origin || !event.buttons) return;
      const scale = svg.getScreenCTM()?.a;
      if (!scale) return;
      if (!svg.hasPointerCapture(event.pointerId)) {
        if (Math.hypot(event.clientX-origin[0],event.clientY-origin[1]) < 4) return;
        svg.setPointerCapture(event.pointerId);
      }
      offset = [offset[0]-(event.clientX-origin[0])/scale,offset[1]-(event.clientY-origin[1])/scale];
      origin = [event.clientX,event.clientY]; draw();
    });
    for (const event of ['pointerup','pointercancel','pointerleave']) svg.addEventListener(event,() => { origin = null; });
    container.append(tools);
    return next => { bounds = next; zoom = 1; offset = [0,0]; draw(); };
  }

  function render(box, { geometry, asset, picture, original, alternate, title, regional, compareContainer }) {
    const id = 'report-raster-clip-' + (++rasterCount);
    const svg = node('svg', { class: 'report-raster-canvas', role: 'img', 'aria-label': title });
    const defs = node('defs', {});
    const clip = node('clipPath', { id });
    const rect = node('rect', {});
    clip.append(rect);
    defs.append(clip);
    const group = node('g', { 'clip-path': 'url(#' + id + ')' });
    const compareClip = node('clipPath', { id: id + '-compare' });
    const compareRect = node('rect', {});
    compareClip.append(compareRect);
    defs.append(compareClip);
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
    controls.className = 'report-raster-controls viewer-controls';
    const modes = document.createElement('div');
    modes.className = 'segmented image-modes';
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
    let viewport;
    let mode;
    let selectedRegion;
    let zoom = 1;
    let pan = [0, 0];
    const toolsBar = document.createElement('div');
    toolsBar.className = 'image-tools';
    const makeButton = (symbol, text, action) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = symbol;
      button.title = text;
      button.setAttribute('aria-label', text);
      button.onclick = action;
      toolsBar.append(button);
      return button;
    };
    const smaller = makeButton('−', '缩小', () => { zoom = Math.max(1, zoom - .5); updateViewport(); });
    const reset = makeButton('100%', '重置视图', () => { zoom = 1; pan = [0, 0]; updateViewport(); });
    reset.className = 'zoom-value';
    const larger = makeButton('+', '放大', () => { zoom = Math.min(4, zoom + .5); updateViewport(); });
    if (svg.requestFullscreen) makeButton('⛶', '全屏', () => svg.requestFullscreen().catch(() => {}));
    controls.append(toolsBar);
    const rangeLabel = document.createElement('label');
    const rangeText = document.createElement('span');
    const range = document.createElement('input');
    range.type = 'range';
    range.min = 0;
    range.max = 100;
    range.value = 50;
    range.oninput = () => setMode(mode);
    rangeLabel.append(rangeText, range);
    rangeLabel.hidden = true;
    const rangeContainer = document.createElement('div');
    rangeContainer.className = 'image-adjustment';
    rangeContainer.append(rangeLabel);
    const compareButton = original ? makeButton('◧', '拖动对比', () => setMode(mode === 'compare' ? 'enhanced' : 'compare')) : null;

    const label = document.createElement('p');
    label.className = 'report-secondary report-raster-status';
    label.setAttribute('role', 'status');
    if (compareContainer) {
      const choices = new Map(Object.entries(geometry.regions).map(([key, area]) => [key, area.bounds]));
      if (choices.size > 1) {
        const compare = document.createElement('div');
        compare.className = 'texture-pair';
        const panels = document.createElement('div');
        for (const [index, label] of ['区域一', '区域二'].entries()) {
          const column = document.createElement('div');
          const field = document.createElement('label');
          const selectRegion = document.createElement('select');
          selectRegion.className = 'field';
          for (const [key, name] of window.SkinIsland.acne.regions) {
            if (choices.has(key)) selectRegion.add(new Option(name, key));
          }
          selectRegion.selectedIndex = index;
          field.append(label, selectRegion);
          const crop = node('svg', { role: 'img' });
          crop.append(imageLayer(picture, asset.bounds));
          function update() {
            crop.setAttribute('viewBox', choices.get(selectRegion.value).join(' '));
            crop.setAttribute('aria-label', selectRegion.selectedOptions[0].textContent + '纹理增强图');
          }
          selectRegion.onchange = update;
          update();
          column.append(field, crop);
          panels.append(column);
        }
        const reveal = document.createElement('details');
        const caption = document.createElement('summary');
        caption.textContent = '并排查看两个区域';
        compare.append(panels);
        reveal.append(caption, compare);
        compareContainer.replaceChildren(reveal);
      }
    }

    function setMode(next) {
      mode = next;
      const comparison = mode === 'compare';
      compareButton?.setAttribute('aria-pressed', String(comparison));
      const overlay = layers.get(mode)?.transparent;
      rangeLabel.hidden = !comparison && !overlay;
      rangeText.textContent = comparison ? '原图与分析图分界' : '泛红叠加透明度';
      for (const [name, layer] of layers) {
        const visible = name === mode || ((comparison || overlay) && name === 'original')
          || (comparison && name === 'enhanced');
        layer.image.setAttribute('visibility', visible ? 'visible' : 'hidden');
        layer.image.removeAttribute('clip-path');
        layer.image.setAttribute('opacity', name === mode && overlay ? Number(range.value) / 100 : 1);
        layer.button.setAttribute('aria-pressed', String(name === mode));
      }
      if (comparison) {
        const enhanced = layers.get('enhanced').image;
        group.insertBefore(enhanced, outline);
        enhanced.setAttribute('clip-path', 'url(#' + id + '-compare)');
      } else if (overlay) {
        group.insertBefore(layers.get(mode).image, outline);
      }
      outline.setAttribute('visibility', overlay ? 'hidden' : 'visible');
      svg.classList.toggle('is-transparent', Boolean(overlay && !original));
      svg.setAttribute('aria-label', comparison ? '原图与' + title + '对比' : layers.get(mode).label);
      if (viewport) updateViewport();
    }

    function updateViewport() {
      const [x, y, width, height] = viewport;
      const w = width / zoom, h = height / zoom;
      pan = [
        Math.max(-(width - w) / 2, Math.min((width - w) / 2, pan[0])),
        Math.max(-(height - h) / 2, Math.min((height - h) / 2, pan[1])),
      ];
      const view = [x + (width - w) / 2 + pan[0], y + (height - h) / 2 + pan[1], w, h];
      svg.setAttribute('viewBox', view.join(' '));
      reset.textContent = Math.round(zoom * 100) + '%';
      smaller.disabled = zoom <= 1;
      larger.disabled = zoom >= 4;
      svg.classList.toggle('can-pan', zoom > 1);
      [view[0] + w * Number(range.value) / 100, view[1], w, h].forEach((value, index) => {
        compareRect.setAttribute(['x', 'y', 'width', 'height'][index], value);
      });
    }

    svg.addEventListener('pointerdown', event => {
      if (zoom <= 1 || event.button !== 0) return;
      svg.setPointerCapture(event.pointerId);
    });
    svg.addEventListener('pointermove', event => {
      if (!svg.hasPointerCapture(event.pointerId)) return;
      const scale = svg.getScreenCTM()?.a;
      if (!scale) return;
      pan = [pan[0] - event.movementX / scale, pan[1] - event.movementY / scale];
      updateViewport();
    });

    function select(key) {
      selectedRegion = key;
      const area = regional ? geometry.regions[key] : null;
      const [ax, ay, aw, ah] = asset.bounds;
      const bounds = area ? [
        Math.max(ax, area.bounds[0]), Math.max(ay, area.bounds[1]),
        Math.min(ax + aw, area.bounds[0] + area.bounds[2]),
        Math.min(ay + ah, area.bounds[1] + area.bounds[3]),
      ] : [ax, ay, ax + aw, ay + ah];
      viewport = [bounds[0], bounds[1], bounds[2] - bounds[0], bounds[3] - bounds[1]];
      zoom = 1;
      pan = [0, 0];
      updateViewport();
      ['x', 'y', 'width', 'height'].forEach((name, index) => rect.setAttribute(name, viewport[index]));
      outline.setAttribute('d', area ? area.outlines.filter(path => path.length > 2)
        .map(path => 'M' + path.map(point => point.join(',')).join('L') + 'Z').join(' ') : '');
      if (regional) {
        label.textContent = key !== 'all' && !area
          ? '该区域没有可用图像，当前显示全脸。' : '';
      }
      label.hidden = !label.textContent;
    }

    const canvas = document.createElement('div');
    canvas.className = 'raster-stage';
    canvas.append(svg, rangeContainer, label);
    box.replaceChildren(canvas, controls);
    setMode('enhanced');
    return { select, regional, get region() { return selectedRegion; } };
  }

  window.SkinIsland.reportRaster = { render, mountZoom };
})();
