(async function () {
  'use strict';
  const api = window.SkinIsland.detectApi;
  const get = id => document.getElementById(id);
  const query = new URLSearchParams(location.search);
  const ids = ['first', 'second'].map(key => Number(query.get(key)));
  const names = {all:'全脸', forehead:'额头', right_cheek:'本人右脸颊', left_cheek:'本人左脸颊', nose:'鼻部', chin:'下巴'};
  const reasonLabels = {
    same_photo:'两条记录使用同一份原照', baseline_version:'历史算法版本不同', capture_protocol:'有一条记录来自连拍或演示',
    evidence_missing:'缺少独立的高清测量数据', evidence_version:'有效皮肤掩膜或特征口径不同',
    capture_quality:'至少一张照片未通过对比质量准入', capture_difference:'光照、距离或面部姿态差异较大',
    alignment_failed:'关键点对齐误差超限', landmarks_missing:'缺少可用关键点', face_too_small:'人脸有效尺寸太小',
    coverage:'共同有效皮肤面积不足'
  };
  const matchLabels = {new:'本次新检出', persistent:'两次均检出', not_detected:'本次未检出', independent:'该照片的独立候选'};
  const namespace = 'http://www.w3.org/2000/svg';
  const svgNode = (tag, values = {}) => {
    const node = document.createElementNS(namespace, tag);
    for (const [name,value] of Object.entries(values)) node.setAttribute(name, value);
    return node;
  };
  const element = (tag, text, cls) => {
    const node = document.createElement(tag);
    if (text) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  };
  const notice = get('compare-status');
  if (!ids.every(id => Number.isSafeInteger(id) && id > 0) || ids[0] === ids[1]) {
    notice.textContent = '请返回肌肤记录，选择两条不同的记录。';
    return;
  }
  const pair = {first:ids[0],second:ids[1]};
  const source = query.get('from');
  function showLogin() {
    const login = element('a', '登录后继续对比这两份报告');
    login.className = 'text-link';
    const params = new URLSearchParams({return:'compare',...pair});
    if (source) params.set('from',source);
    login.href = '../account/?' + params;
    notice.replaceChildren(login);
  }
  if (!api.isLoggedIn()) { showLogin(); return; }
  let data;
  try { data = await api.spatialCompare(...ids); }
  catch (error) { if (error.status === 401) showLogin(); else notice.textContent = api.friendly(error); return; }
  const {records, transform, registration, measurements} = data;
  const scale = {zoom:1, x:.5, y:.5, full:false};
  const view = get('compare-view');
  const input = get('compare-region');
  const slider = get('split-position');
  let selected = 'all', hovered = 'all', mode = 'original', layerRevision = 0;
  const regions = Object.keys(names).filter(key => key === 'all' || records.some(r => r.geometry?.regions?.[key]));
  for (const key of regions) input.add(new Option(names[key],key));

  function bounds(record) {
    const geometry = record.geometry;
    if (!geometry?.face_bounds || !geometry.size) return [0, 0, ...record.size];
    const [sx, sy] = record.size.map((size, index) => size / geometry.size[index]);
    return geometry.face_bounds.map((value,index) => value * (index%2 ? sy : sx));
  }
  function picture(record) {
    return svgNode('image', {href:record.url || '', x:0, y:0, width:record.size[0], height:record.size[1],
      preserveAspectRatio:'none'});
  }
  function transformText([[a,c,e],[b,d,f]]) { return 'matrix(' + [a,b,c,d,e,f].join(' ') + ')'; }
  try {
    await Promise.all(records.map(async record => {
      record.url = record.image ? await api.imageUrl(record.id).catch(() => null) : null;
      const preview = new Image();
      if (record.url) {
        preview.src = record.url;
        try { await preview.decode(); } catch (_) { record.url = null; }
      }
      if (!record.size.every(n => n > 0)) record.size = record.url ? [preview.naturalWidth, preview.naturalHeight] : [1,1];
    }));
  } catch (error) { notice.textContent = api.friendly(error); return; }
  if (!records.some(r => r.url)) { notice.textContent = '两份记录的原照均不可用。'; return; }
  const titles = ['较早影像', '较新影像'];
  const shots = records.map((record, index) => {
    const figure = element('div', '', 'compare-shot');
    const svg = svgNode('svg', {role:'group', 'aria-label':titles[index]});
    const g = svgNode('g');
    if (index === 1 && transform) g.setAttribute('transform',transformText(transform));
    const photo = picture(record), overlay = svgNode('image', {preserveAspectRatio:'none'});
    const marks = svgNode('g'), commonMarks = svgNode('g', {'pointer-events':'none'});
    g.append(photo, overlay);
    const geometry = record.geometry;
    if (geometry?.size) {
      const [sx, sy] = record.size.map((size, i) => size / geometry.size[i]);
      for (const [key, area] of Object.entries(geometry.regions)) {
        const d = area.outlines.filter(poly => poly.length > 2).map(poly =>
          'M' + poly.map(([x,y]) => [x*sx,y*sy].join(',')).join('L') + 'Z').join(' ');
        g.append(svgNode('path', {d, class:'compare-zone', 'fill-rule':'evenodd', 'data-zone':key}));
      }
    }
    g.append(marks);
    svg.append(g, commonMarks);
    figure.append(svg, element('span', record.url ? titles[index] : titles[index] + ' · 原照不可用'));
    get('compare-images').append(figure);
    const link = element('a', titles[index] + '报告', 'button small');
    const params = new URLSearchParams({from:'compare',...pair});
    if (source) params.set('origin',source);
    link.href = api.reportUrl(record.id) + '&' + params;
    get('compare-report-links').append(link);
    return {svg, marks, commonMarks, overlay, photo, record, bounds:bounds(transform ? records[0] : record), index};
  });
  const unit = (number, digits) => number.toFixed(digits);
  function paintMetrics() {
    const key = hovered === 'all' ? selected : hovered;
    for (const shape of view.querySelectorAll('[data-zone]')) shape.classList.toggle('is-active', shape.dataset.zone === key);
    const root = get('compare-metrics');
    root.replaceChildren();
    const readings = measurements?.regions?.[key];
    if (!readings) {
      root.append(element('p', measurements ? '此区域的共同有效皮肤不足。' : '当前仅支持人工影像观察。', 'note'));
      return;
    }
    const metrics = [
      ['疑似痘痘候选数',readings.acne_count,0,' 处','--series-acne'],
      ['相对高红度面积',readings.high_redness_pct,2,' %','--series-redness'],
      ['相对红度',readings.relative_redness,2,' a*','--series-redness'],
      ['局部纹理强度',readings.texture_strength,3,'','--series-total'],
      ['局部暗度差',readings.local_darkness,3,' L*','--series-evenness'],
      ['局部色差',readings.local_color_difference,3,'','--series-evenness'],
      ['肤色不均候选面积',readings.pigment_candidate_pct,2,' %','--series-evenness']
    ];
    for (const [title, pair, decimals, suffix, color] of metrics) {
      if (!pair) continue;
      const row = element('div', '', 'compare-measure');
      const label = element('p');
      label.append(element('span',title), element('strong',pair.map(v=>unit(v,decimals)).join(' → ')+suffix));
      row.append(label);
      const max = Math.max(1, ...pair.map(v=>Math.abs(v)));
      for (const [i,value] of pair.entries()) {
        const bar = element('i');
        bar.style.setProperty('--series-color','var('+color+')');
        bar.style.width = 100*Math.abs(value)/max+'%';
        if (!i) bar.style.opacity = '.5';
        row.append(bar);
      }
      root.append(row);
    }
    if (measurements.matches) {
      const tally = element('div','','compare-match-summary');
      for (const status of ['persistent','new','not_detected']) {
        const count = measurements.matches.filter(m=>m.status===status && (key==='all'||m.region===key)).length;
        const tag = element('span',matchLabels[status]+' '+count);
        tag.dataset.status = status;
        tally.append(tag);
      }
      root.append(tally);
    }
    root.append(element('p','共同有效取样 '+readings.common_pixels.toLocaleString()+' 像素','note'));
  }
  function viewBox() {
    for (const shot of shots) {
      const size = transform ? records[0].size : shot.record.size;
      const [x,y,w,h] = scale.full ? [0,0,...size] : shot.bounds;
      const width = w/scale.zoom, height = h/scale.zoom;
      shot.svg.setAttribute('viewBox',[x+scale.x*w-width/2,y+scale.y*h-height/2,width,height].join(' '));
    }
    get('zoom-reset').textContent = Math.round(100*scale.zoom)+'%';
  }
  const magnify = multiplier => { scale.zoom = Math.max(1,Math.min(5,scale.zoom*multiplier)); viewBox(); };
  get('zoom-in').onclick = () => magnify(1.25);
  get('zoom-out').onclick = () => magnify(.8);
  get('zoom-reset').onclick = () => { Object.assign(scale,{zoom:1,x:.5,y:.5}); viewBox(); };
  get('zoom-full').onclick = event => {
    scale.full = !scale.full;
    event.currentTarget.setAttribute('aria-pressed',String(scale.full));
    Object.assign(scale,{zoom:1,x:.5,y:.5});
    viewBox();
  };
  for (const {svg} of shots) {
    let start;
    svg.onpointerdown = event => {
      if (event.button !== 0 || event.target.closest('.compare-point')) return;
      start = [event.clientX,event.clientY,scale.x,scale.y];
      svg.setPointerCapture(event.pointerId);
    };
    svg.onpointermove = event => {
      if (start) {
        scale.x = Math.max(-.15,Math.min(1.15,start[2] - (event.clientX-start[0])/svg.clientWidth/scale.zoom));
        scale.y = Math.max(-.15,Math.min(1.15,start[3] - (event.clientY-start[1])/svg.clientHeight/scale.zoom));
        viewBox();
      }
      const key = event.target.closest('[data-zone]')?.dataset.zone || 'all';
      if (key !== hovered) { hovered = key; paintMetrics(); }
    };
    svg.onpointerup = svg.onpointercancel = () => { start = null; };
    svg.onpointerleave = () => { hovered = 'all'; paintMetrics(); };
    svg.addEventListener('wheel',event => { event.preventDefault(); magnify(event.deltaY < 0 ? 1.15 : .87); },{passive:false});
  }
  input.onchange = () => { selected = input.value; hovered = 'all'; paintMetrics(); };

  function crop(match) {
    const box = get('compare-crops');
    box.replaceChildren();
    shots.forEach((shot, i) => {
      const candidate = match[i ? 'after' : 'before'];
      const opposite = match[i ? 'before' : 'after'];
      let xy = candidate?.xy;
      if (!xy && opposite && transform) {
        const [[a,c,e],[b,d,f]] = transform;
        const matrix = new DOMMatrix([a,b,c,d,e,f]);
        const point = new DOMPoint(...opposite.xy).matrixTransform(i ? matrix.inverse() : matrix);
        xy = [point.x,point.y];
      }
      if (!xy || !shot.record.url) { box.append(element('p','对应局部不可用','note')); return; }
      const extent = Math.max(42, shot.record.size[0]*.10);
      const svg = svgNode('svg', {viewBox:[xy[0]-extent/2,xy[1]-extent/2,extent,extent].join(' '),
        role:'img','aria-label':titles[i]+'局部原照'});
      svg.append(picture(shot.record));
      box.append(svg);
    });
    get('target-info').textContent = [matchLabels[match.status],names[match.region],
      ...[match.before,match.after].map(p => Number.isFinite(p?.confidence) ? '模型置信 '+Math.round(p.confidence*100)+'%' : '')]
      .filter(Boolean).join(' · ');
    get('compare-details').hidden = false;
  }
  function marks(shot) {
    shot.marks.replaceChildren();
    shot.commonMarks.replaceChildren();
    if (mode === 'redness-change') {
      for (const [key, polygons] of Object.entries(measurements?.redness_changes || {})) {
        for (const points of polygons) {
          if (points.length < 3) continue;
          const path = 'M'+points.map(p=>p.join(',')).join('L')+'Z';
          shot.commonMarks.append(svgNode('path',{d:path,class:'compare-redness-change','data-direction':key}));
        }
      }
    }
    if (mode !== 'acne') return;
    const side = shot.index ? 'after' : 'before';
    const groups = measurements?.matches || (shot.record.native?.acne?.candidates || []).map(candidate =>
      ({status:'independent',region:candidate.region,[side]:candidate}));
    for (const item of groups) {
      const candidate = item[side];
      if (!candidate) continue;
      const [cx,cy] = candidate.xy;
      const dot = svgNode('circle',{cx,cy,r:Math.max(4,shot.record.size[0]*.007),class:'compare-point',
        'data-zone':item.region || 'all','data-status':item.status,tabindex:'0',role:'button','aria-label':matchLabels[item.status]});
      dot.onclick = () => crop(item);
      dot.onkeydown = event => { if (event.key==='Enter' || event.key===' ') {event.preventDefault(); crop(item);} };
      shot.marks.append(dot);
    }
  }
  function updateLayer() {
    const revision = ++layerRevision;
    get('compare-details').hidden = true;
    for (const shot of shots) {
      shot.overlay.removeAttribute('href');
      const layer = shot.record.layers[mode];
      if (layer && shot.record.geometry) {
        const [sx,sy] = shot.record.size.map((v,i)=>v/shot.record.geometry.size[i]);
        const [x,y,w,h] = layer.bounds.map((v,i)=>v*(i%2?sy:sx));
        api.imageUrl(shot.record.id, mode).then(url=>{
          if (revision!==layerRevision) return;
          for (const [key,value] of Object.entries({href:url,x,y,width:w,height:h})) shot.overlay.setAttribute(key,value);
        }).catch(()=>{});
      }
      marks(shot);
    }
    if (mode === 'redness-change') {
      const changed = Object.values(measurements.redness_changes).some(polygons=>polygons.length);
      get('compare-quality').textContent = changed
        ? '共同有效区域内，玫瑰色标记红度升高，蓝色标记红度降低。'
        : '共同有效区域未检出达到轮廓显示条件的红度差异。';
    } else {
      updateQualityNote();
    }
  }
  for (const button of document.querySelectorAll('[data-layer]')) {
    const key = button.dataset.layer;
    if (key==='redness-change') button.hidden = !measurements?.redness_changes;
    else if (key==='acne') button.disabled = !records.some(r=>r.native?.acne?.method && r.native.acne.method!=='unavailable');
    else if (key!=='original') button.disabled = !records.some(r=>r.layers[key]);
    button.onclick = () => {
      mode=key;
      for (const option of document.querySelectorAll('[data-layer]')) option.setAttribute('aria-pressed',String(option===button));
      updateLayer();
    };
  }
  const divider = get('split-divider');
  for (const button of document.querySelectorAll('[data-layout]')) button.onclick = () => {
    const split = button.dataset.layout === 'split';
    view.classList.toggle('is-split',split);
    divider.hidden = slider.hidden = !split;
    for (const option of document.querySelectorAll('[data-layout]')) option.setAttribute('aria-pressed',String(option===button));
  };
  function slide(value) { view.style.setProperty('--split',value+'%'); slider.value=value; }
  slider.oninput = () => slide(slider.value);
  divider.onpointerdown = event => divider.setPointerCapture(event.pointerId);
  divider.onpointermove = event => {
    if (!divider.hasPointerCapture(event.pointerId)) return;
    const rect = view.getBoundingClientRect();
    slide(Math.round(100*Math.max(0,Math.min(1,(event.clientX-rect.left)/rect.width))));
  };
  get('compare-dates').textContent = records.map(r=>r.date || '日期不详').join('  →  ');
  get('compare-validity').textContent = measurements ? '通过共同皮肤区域和拍摄质量检查。'
    : data.reasons.map(key=>reasonLabels[key]).filter(Boolean).join('；') + '。';
  get('compare-registration').textContent = Number.isFinite(registration.p90_error_face_width)
    ? '关键点误差 P90：脸宽的 '+(100*registration.p90_error_face_width).toFixed(1)+'%'+
      (measurements ? ' · 共同覆盖 '+ Math.round(100*measurements.common_coverage)+'%' : '')
    : '当前没有可用配准。';
  function updateQualityNote() {
    const note = get('compare-quality');
    note.textContent = records.map(r=>r.native ? r.native.quality.face_width+' px' : '暂无测量').join(' / ')+' 有效脸宽';
    if (measurements?.matches && records.some(r=>r.native.acne.method === 'cv-candidates')) {
      note.append('。传统候选匹配为影像线索，可能随取景和重采样改变。');
    }
  }
  updateQualityNote();
  if (!transform) get('compare-registration').append(' · 分割线仅用于人工观察');
  get('compare-workspace').hidden = false;
  notice.hidden = true;
  viewBox(); paintMetrics();
})();
