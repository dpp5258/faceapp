(function () {
  'use strict';

  const api = window.SkinIsland.detectApi;
  const portraits = window.SkinIsland.reportPortrait;
  const $ = selector => document.querySelector(selector);
  const notice = $('[data-report-status]');
  const content = $('[data-report-content]');
  const regionSelect = $('[data-region-select]');
  const layerSelect = $('[data-layer-select]');
  const textureReference = $('[data-texture-reference]');
  const stageMessage = $('[data-stage-message]');
  const adjustment = $('[data-adjustment]');
  const adviceStatus = $('[data-advice-status]');
  const adviceText = $('[data-advice-text]');
  const adviceButton = $('[data-advice-generate]');
  const MAX_ADVICE_CHARS = 1500;
  const modes = {
    overview: { title: '面部分区', preview: 'texture' },
    acne: { title: '疑似痘痘点位' },
    redness: { title: '泛红分布', preview: 'redness' },
    texture: { title: '纹理增强', preview: 'texture' },
    pore: { title: '毛孔状候选', preview: 'texture' },
    pigment: { title: '可见肤色不均候选' },
    quality: { title: '局部亮度差异', preview: 'brightness' },
    care: { title: '面部分区' },
  };
  const assetTitles = {
    redness: '泛红图', redness_overlay: '泛红叠加', texture: '纹理增强',
    brightness: '五区亮度差异', brightness_full: '全脸亮度差异',
  };
  const issueNames = { blurry: '偏糊', overexposed: '过曝', underexposed: '欠曝' };
  const derivedAssets = { redness_overlay: 'redness', brightness_full: 'brightness' };
  const search = new URLSearchParams(location.search);
  const recordId = search.get('id') || search.get('record') || '';
  const tabs = Array.from(document.querySelectorAll('[data-report-tab]'));
  const requests = new Map();
  const rememberedLayers = new Map();
  const wholeFace = { key: 'all', point: null };

  let record;
  let geometry;
  let visuals;
  let original;
  let portrait;
  let drawThumbs;
  let updateData;
  let mode = 'overview';
  let choices = [];
  let hovered = wholeFace;
  let locked = null;
  let evidenceLayer;

  function hasAsset(kind) {
    return Boolean(geometry && (visuals[kind] || visuals[derivedAssets[kind]]));
  }

  function requestAsset(kind) {
    if (!kind || !hasAsset(kind)) return null;
    if (requests.has(kind)) return requests.get(kind);
    const task = { pending: true, source: null };
    requests.set(kind, task);
    const bounds = (visuals[kind] || visuals[derivedAssets[kind]])?.bounds || geometry.face_bounds;
    api.imageUrl(recordId, kind).then(url => {
      task.source = { url, bounds, title: assetTitles[kind] };
    }).catch(error => {
      if (error.status === 401) showLogin();
    }).finally(() => {
      task.pending = false;
      paint();
    });
    return task;
  }

  function layerChoices() {
    const face = { value: 'face', label: '面部原图' };
    if (!geometry) return [face];
    const analyzed = (kind, value = kind, flags = {}) => ({ kind, value, label: assetTitles[kind], ...flags });
    switch (mode) {
      case 'overview':
        return [{ value: 'regions', label: '面部分区' },
          ...(original ? [{ value: 'photo', label: '完整原照', full: true }] : [])];
      case 'acne':
        return [{ value: 'points', label: '原图与点位', points: true },
          { value: 'points-only', label: '仅显示点位', points: true, hideOriginal: true }];
      case 'redness':
        if (!hasAsset('redness')) return [face];
        return [
          ...(original && hasAsset('redness_overlay') ? [analyzed('redness_overlay', 'overlay', { overlay: true })] : []),
          analyzed('redness'),
          ...(original ? [face, analyzed('redness', 'compare', { label: '左右对照', compare: true })] : []),
        ];
      case 'texture':
        if (visuals.native && !visuals.native.quality.texture.ok) return [face];
        return [analyzed('texture'), ...(original ? [face,
          analyzed('texture', 'compare', { label: '左右对照', compare: true })] : [])];
      case 'pore':
      case 'pigment':
        return [face];
      case 'quality':
        return [analyzed('brightness'), analyzed('brightness_full'), ...(original ? [face] : [])];
      default:
        return [face];
    }
  }

  function chosenLayer() {
    return choices.find(item => item.value === layerSelect.value) || choices[0] || {};
  }

  function selected() {
    if (!locked) return hovered;
    return locked.point || hovered.key !== locked.key ? locked
      : { key: locked.key, point: hovered.point };
  }

  function explore(key, point) {
    const next = point ? { key, point } : key === 'all' ? wholeFace : { key, point: null };
    if (hovered.key === next.key && hovered.point === next.point) return;
    hovered = next;
    if (!locked?.point) paint();
  }

  function lock(key, point, toggle = true) {
    const clear = key === 'all' || (toggle && locked?.key === key && locked.point === point);
    locked = clear ? null : { key, point };
    regionSelect.value = locked?.key || 'all';
    paint();
  }

  function refreshLayer(layer) {
    const task = requestAsset(layer.kind);
    const source = task?.source;
    const amount = Number(adjustment.value) / 100;
    const overOriginal = layer.overlay || layer.compare;
    portrait?.setLayer({
      base: layer.hideOriginal ? null : overOriginal ? original : source || original,
      extra: overOriginal ? source : null,
      overlay: Boolean(source && layer.overlay), compare: Boolean(source && layer.compare),
      amount, points: layer.points, full: layer.full,
    });
    $('[data-stage-adjustment]').hidden = !(source && (layer.overlay || layer.compare));
    $('[data-adjustment-label]').textContent = layer.compare ? '分界' : '叠加透明度';
    let message = '';
    if (!geometry) message = original ? '这条记录暂无面部分区图。' : '这条记录暂无可用影像。';
    else if (task?.pending) message = '正在读取' + assetTitles[layer.kind] + '…';
    else if (layer.kind && !source) message = '这条记录暂无可用的' + assetTitles[layer.kind] + '。';
    else if (!original && !source && !layer.points) message = '原始照片不可用。';
    stageMessage.classList.toggle('empty-image', !geometry && !original && !source);
    stageMessage.textContent = message;
    stageMessage.hidden = !message;
  }

  function drawDetail(key, point, layer) {
    const preview = layer.kind || modes[mode].preview;
    const task = requestAsset(preview);
    const analyzed = task?.source;
    const enlarged = point && geometry?.face_bounds;
    const area = geometry?.regions[key];
    let crop = area?.bounds || geometry?.face_bounds;
    if (enlarged) {
      const size = Math.max(40, geometry.face_bounds[2] * .19);
      crop = [point.x - size / 2, point.y - size / 2, size, size];
    }
    // 透明泛红层需要与原照叠加，独立的局部预览使用后端已合成的泛红图。
    const detailSource = layer.overlay ? requestAsset('redness')?.source : analyzed;
    let sources = [original && { ...original, title: '原图' }, detailSource].filter(Boolean);
    if (point) sources = sources.filter(item => item.url === original?.url);
    const reference = mode === 'texture' ? textureReference.value : '';
    if (reference && detailSource) {
      sources = [
        { ...detailSource, title: portraits.regionNames.get(key) },
        { ...detailSource, title: portraits.regionNames.get(reference), crop: geometry.regions[reference].bounds },
      ];
    }
    drawThumbs(sources, crop);
    $('[data-detail-title]').textContent = point ? '点位放大' : '影像细节';
    $('[data-detail-scope]').textContent = portraits.regionNames.get(key);
    const caption = $('[data-detail-caption]');
    const brightness = preview === 'brightness' || preview === 'brightness_full';
    const samples = visuals[preview]?.samples;
    const sampleCount = samples && (key === 'all'
      ? Object.values(samples).reduce((sum, value) => sum + value, 0) : samples[key]);
    let text = '';
    if (point) {
      const reading = visuals.native?.acne?.candidates?.filter(c => c.region === key)[point.index];
      text = '疑似点位 ' + (point.index + 1) + ' · 原图局部';
      if (Number.isFinite(reading?.confidence)) text += ' · 模型置信 '+Math.round(100*reading.confidence)+'%';
    }
    else if (!sources.length) text = task?.pending ? '正在读取影像…' : '暂无可用的影像。';
    else if (key !== 'all' && !area) text = '该区域暂无局部裁切数据，当前显示全脸。';
    else if (brightness && Number.isFinite(sampleCount)) text = sampleCount + ' 个有效亮度取样窗口';
    else if (mode === 'redness' && detailSource) text = visuals.redness?.relative_local
      ? '相对局部肤色的红度 · 仅有效皮肤'
      : visuals.redness?.excludes_eyes_and_lips ? '相对红度分布 · 已排除眼睛与嘴唇' : '相对红度分布';
    caption.textContent = text;
    caption.hidden = !text;

    const legend = $('[data-legend]');
    const showLegend = Boolean(detailSource && (mode === 'redness' || brightness));
    legend.hidden = !showLegend;
    if (showLegend) {
      legend.dataset.palette = brightness ? 'brightness' : 'redness';
      legend.firstElementChild.textContent = brightness ? '亮度差异小' : '相对红度较低';
      legend.lastElementChild.textContent = brightness ? '亮度差异大' : '相对红度较高';
    }
  }

  function paint() {
    if (!record || !drawThumbs) return;
    const { key, point } = selected();
    const layer = chosenLayer();
    const visiblePoint = mode === 'acne' ? point : null;
    portrait?.select(key, visiblePoint, Boolean(locked));
    refreshLayer(layer);
    updateData(key, mode);
    drawDetail(key, visiblePoint, layer);
    drawNativeLayer(key);
    const status = $('[data-region-status]');
    status.textContent = locked ? '已锁定 · ' + portraits.regionNames.get(key) : '';
    status.classList.toggle('is-pinned', Boolean(locked));
    if (!locked && key === 'all' && geometry) {
      status.textContent = matchMedia('(hover: hover)').matches ? '悬停查看分区' : '轻触选择分区';
    }
    status.hidden = !status.textContent;
  }

  function drawNativeLayer(key) {
    const evidence = visuals.native;
    const svg = $('.report-portrait');
    if (!evidence || !svg || !geometry) return;
    if (!evidenceLayer) {
      evidenceLayer = portraits.svgNode('g', {class:'native-evidence-layer', 'aria-hidden':'true'});
      svg.append(evidenceLayer);
    }
    const candidates = mode === 'pore' ? (evidence.pores?.candidates || []).filter(c=>key==='all'||c.region===key) : [];
    const metric = ['pore','pigment','redness','texture'].includes(mode) ? evidence.quality[mode] : null;
    if (metric && !metric.ok) {
      stageMessage.textContent = '这张照片未达到该项测量条件，详见局部特征。';
      stageMessage.hidden = false;
    } else if (candidates.length > 250) {
      stageMessage.textContent = '影像展示前 250 处候选，统计包含全部候选。';
      stageMessage.hidden = false;
    }
    const signature = mode + ':' + key;
    if (evidenceLayer.dataset.signature === signature) return;
    evidenceLayer.dataset.signature = signature;
    evidenceLayer.replaceChildren();
    const [sx,sy] = geometry.size.map((value,i)=>value/evidence.image_size[i]);
    if (mode === 'redness' || mode === 'pigment') {
      const color = mode === 'redness' ? 'var(--series-redness)' : 'var(--series-evenness)';
      for (const polygon of evidence[mode+'_outlines'] || []) {
        const path = 'M' + polygon.map(([x,y])=>[x*sx,y*sy].join(',')).join('L') + 'Z';
        evidenceLayer.append(portraits.svgNode('path',{d:path,fill:'none',stroke:color,'stroke-opacity':'.8'}));
      }
    }
    for (const {xy:[x,y],diameter_px:size} of candidates.slice(0,250)) {
      evidenceLayer.append(portraits.svgNode('circle',{cx:x*sx,cy:y*sy,r:Math.max(1.4,size*sx/2),fill:'none',stroke:'var(--series-pore)'}));
    }
    if (mode === 'acne') {
      for (const {region,box} of evidence.acne.candidates) {
        if (!box || (key!=='all' && region!==key)) continue;
        const [x,y,w,h] = box;
        evidenceLayer.append(portraits.svgNode('rect',{x:x*sx,y:y*sy,width:w*sx,height:h*sy,fill:'none',stroke:'var(--series-acne)'}));
      }
    }
  }

  function showPage() {
    const requested = location.hash.slice(1);
    mode = Object.hasOwn(modes, requested) && (visuals.native || !['pore','pigment'].includes(requested)) ? requested : 'overview';
    hovered = wholeFace;
    for (const tab of tabs) {
      if (['pore','pigment'].includes(tab.dataset.reportTab)) tab.hidden = !visuals.native;
      if (tab.dataset.reportTab === mode) tab.setAttribute('aria-current', 'page');
      else tab.removeAttribute('aria-current');
    }
    $('[data-stage-label]').textContent = modes[mode].title;
    $('[data-quality-card]').hidden = mode !== 'quality';
    $('.report-advice').hidden = mode !== 'care';
    $('[data-candidate-card]').hidden = ['quality','care','pore','pigment'].includes(mode);
    $('[data-detail-card]').hidden = mode === 'care';
    textureReference.hidden = mode !== 'texture' || !hasAsset('texture') || textureReference.options.length < 3;
    $('.report-rail-right').scrollTop = 0;
    choices = layerChoices();
    layerSelect.replaceChildren(...choices.map(item => new Option(item.label, item.value)));
    layerSelect.value = rememberedLayers.get(mode) || choices[0].value;
    layerSelect.hidden = choices.length <= 1;
    paint();
  }

  function showQuality() {
    const root = $('[data-quality-detail]');
    const face = visuals.photo_quality;
    const capture = visuals.capture_quality;
    if (!face && !capture?.checks) {
      root.textContent = '这条记录暂无照片质量数据。';
      return;
    }
    const score = value => Number.isFinite(value) ? value + ' / 100' : '—';
    const ratio = value => Number.isFinite(value) ? (100 * value).toFixed(1) + '%' : '—';
    const checks = capture?.checks || {};
    const exposure = face?.exposure || checks.exposure;
    const rows = [
      ['面部质量参考分', score(face?.score)],
      ['清晰度', face ? score(face.sharpness?.score) : checks.sharpness ? checks.sharpness.ok ? '未提示模糊' : '可能偏糊' : '—'],
      ['曝光', face ? score(exposure?.score) : exposure ? exposure.ok ? '未提示异常' : '可能过曝或欠曝' : '—'],
      ['接近过曝像素', ratio(exposure?.over_ratio)],
      ['接近欠曝像素', ratio(exposure?.under_ratio)],
    ];
    if (checks.tilt) rows.push(['面部姿态', checks.tilt.ok ? '未提示明显倾斜' : '建议正对镜头']);
    if (checks.resolution && !checks.resolution.ok) rows.push(['图像尺寸', '建议使用更清晰的照片']);
    const native = visuals.native?.quality;
    if (native) rows.push(['原照有效脸宽', native.face_width+' px'],['两颊亮度差',native.cheek_light_delta ?? '—'],
      ['有效皮肤保留率',ratio(native.skin_coverage)],['皮肤掩膜',!native.mask_source ? '—' : String(native.mask_source).startsWith('face-parsing:') ? '语义分割 + 关键点' : '保守关键点掩膜']);
    const list = document.createElement('dl');
    list.className = 'report-quality-list';
    for (const [label, reading] of rows) {
      const term = document.createElement('dt');
      const value = document.createElement('dd');
      term.textContent = label;
      value.textContent = reading;
      list.append(term, value);
    }
    root.append(list);
    if (face?.issues?.length || capture?.violations?.length) {
      const note = document.createElement('p');
      note.className = 'report-secondary';
      note.textContent = face?.issues?.length ? face.issues.map(issue => issueNames[issue] || issue).join('、')
        : capture.violations.map(item => item.message).filter(Boolean).join(' ');
      root.append(note);
    }
  }

  function showMetadata() {
    const date = $('[data-report-date]');
    date.textContent = record.create_time || '时间未记录';
    if (record.create_time) date.dateTime = record.create_time.replace(' ', 'T');
    $('[data-report-quality]').textContent = [
      record.algorithm_version,
      visuals.native?.version,
      record.quality_flag === 'ok' ? '' : '部分指标未测得',
      record.frame_count > 1 ? record.frame_count + ' 帧汇总 · 影像来自代表帧' : '',
    ].filter(Boolean).join(' · ');

    $('[data-advice-plan]').href = '../records/?view=plan&record=' + encodeURIComponent(record.id);
    const chatLink = $('[data-advice-chat]');
    if (chatLink) {
      chatLink.href = '../island.html?clinic=rest&record=' + encodeURIComponent(record.id);
      chatLink.hidden = false;
    }
    const focus = $('[data-advice-focus]');
    if (visuals.native) {
      const full = visuals.native.regions.all || {};
      const heading = document.createElement('h3');
      heading.textContent = '本次影像依据';
      const note = document.createElement('p');
      note.textContent = [full.acne && full.acne.count+' 处疑似候选', full.redness && '相对高红度面积 '+full.redness.area_percent+'%']
        .filter(Boolean).join(' · ') || '本次局部特征不足，建议可结合自述和护理日记。';
      focus.append(heading,note);
      return;
    }
    const scores = [['痘痘', record.acne_score, 'acne'], ['毛孔', record.pore_score, 'pore'],
      ['泛红', record.redness_score, 'redness'], ['均匀度', record.uniform_score, 'evenness']]
      .filter(([, score]) => Number.isFinite(score)).sort((a, b) => a[1] - b[1]).slice(0, 2);
    if (!scores.length) {
      focus.hidden = true;
      return;
    }
    const heading = document.createElement('h3');
    heading.textContent = '本次参考分较低的指标';
    const readings = document.createElement('dl');
    for (const [name, score, key] of scores) {
      const label = document.createElement('dt');
      const value = document.createElement('dd');
      label.textContent = name;
      value.textContent = score.toFixed(1);
      value.dataset.adviceMetric = key;
      readings.append(label, value);
    }
    focus.append(heading, readings);
  }

  function showAdvice() {
    const detail = (record.suggestion || '').trim();
    const fallback = record.data_status === 'ai_failed';
    // ⚠️ 旧版 AI 输出曾经失控到 12~26 万字符（data_status='legacy_bad'，实测最长
    //    260,033 字符），而「我的记录」列表**不过滤** legacy_bad —— 这类记录点进来
    //    会把整页糊成一堵字墙。所以这里按展示上限截断，并明确告诉用户为什么。
    //    2026-12 起提示词已收紧 + 落库前 3000 字符兜底，新记录不会再出现这种长度。
    const legacy = record.data_status === 'legacy_bad';
    const tooLong = detail.length > MAX_ADVICE_CHARS;
    renderAdvice(tooLong ? detail.slice(0, 240) + '…' : detail);
    adviceStatus.textContent = detail
      ? (fallback ? '日常护理建议 · 可以重新生成'
        : legacy || tooLong ? '这条历史建议可能不完整，建议重新生成。'
          : '已保存的日常护理建议')
      : '可以根据本次检测生成日常护理建议。';
    const regenerate = fallback || legacy || tooLong;
    adviceButton.textContent = regenerate || detail ? '重新生成' : '生成建议';
    adviceButton.hidden = false;
    $('[data-advice-plan]').hidden = !detail || legacy || tooLong || Boolean(record.is_demo);
  }

  function renderAdvice(text) {
    const clean = text.replace(/\*\*([^*]+)\*\*/g, '$1');
    const lines = clean.split(/\r?\n/);
    adviceText.replaceChildren();
    let section = adviceText;
    let list;
    for (const line of lines) {
      const value = line.trim();
      if (!value) { list = undefined; continue; }
      const markdown = /^#{1,6}\s+(.+)$/.exec(value);
      const title = /^(?:(?:\d+[.)、])\s*)?(重点关注|晨间护理|早间护理|夜间护理|晚间护理|日常护理|注意事项|后续观察)(?:[：:]\s*|$)(.*)$/.exec(markdown?.[1] || value);
      if (markdown || title) {
        list = undefined;
        section = document.createElement('section');
        section.className = 'advice-section';
        const heading = document.createElement('h3');
        heading.textContent = title?.[1] || markdown[1];
        section.append(heading);
        adviceText.append(section);
        if (title?.[2]) {
          const paragraph = document.createElement('p');
          paragraph.textContent = title[2];
          section.append(paragraph);
        }
        continue;
      }
      const item = /^(?:[-*•]|\d+[.)、])\s*(.+)$/.exec(value);
      if (item) {
        if (!list) { list = document.createElement('ul'); section.append(list); }
        const li = document.createElement('li');
        li.textContent = item[1];
        list.append(li);
      } else {
        list = undefined;
        const paragraph = document.createElement('p');
        paragraph.textContent = value.replace(/^#{1,6}\s+/, '');
        section.append(paragraph);
      }
    }
    adviceText.hidden = !adviceText.childElementCount;
  }

  /**
   * 从流式原文里切出 `## suggestion` 之后的正文。
   *
   * 后端 `event: chunk` 送的是**原始 LLM 输出**（前面还有 `## core_summary`、
   * `## skin_type` 两节），直接把 raw 贴到界面上会先看到两个 `##` 标题再跳变。
   * 所以边收边把 `suggestion` 小节切出来 —— 这只是预览，`done` 到达后一律用
   * 落库的 `detail` 覆盖，解析不到就只显示进度。
   */
  function suggestionSection(raw) {
    const plain = raw.replace(/^#{1,6}[ \t]+/gm, '');
    const marker = /^[ \t]*suggestion[ \t]*\r?\n/im.exec(plain);
    return marker ? plain.slice(marker.index + marker[0].length) : '';
  }

  function paintAdvicePreview(raw) {
    const body = suggestionSection(raw).trim();
    if (!body) {
      adviceText.hidden = true;
      adviceStatus.textContent = '正在根据本次检测生成建议…';
      return;
    }
    const clipped = body.length > MAX_ADVICE_CHARS ? body.slice(0, MAX_ADVICE_CHARS) : body;
    renderAdvice(clipped);
    adviceStatus.textContent = '正在生成建议…';
  }

  async function generateAdvice() {
    adviceButton.disabled = true;
    $('.report-advice').setAttribute('aria-busy','true');
    adviceStatus.textContent = '正在根据本次检测生成建议…';
    adviceText.hidden = true;
    adviceText.textContent = '';
    let raw = '';
    try {
      const result = await api.generateAdvice(record.id, {
        force: Boolean((record.suggestion || '').trim()),
        onMeta(meta) {
          // 没配 Key 时后端会走规则模式，提前把话说清楚，别让人等完再猜
          if (meta.ai_enabled === false) {
            adviceStatus.textContent = '正在生成日常护理建议…';
          }
        },
        onChunk(text) {
          raw += text;
          paintAdvicePreview(raw);
        },
      });
      if (!result.persisted || !result.detail?.trim()) {
        throw new Error('建议暂未生成或保存，请重试。');
      }
      if (result.kept_previous) {
        showAdvice();
        adviceStatus.textContent = '重新生成失败，已保留原有建议。';
        return;
      }
      record.suggestion = result.detail;
      record.data_status = result.data_status;
      showAdvice();
      if (result.source === 'ai') adviceStatus.textContent = 'AI 护肤建议已保存。';
    } catch (error) {
      // 失败时把界面还原成"库里真实的状态"，不要留下半截预览冒充已保存
      showAdvice();
      adviceStatus.textContent = api.friendly(error);
      adviceButton.textContent = '重试生成';
    } finally {
      adviceButton.disabled = false;
      $('.report-advice').setAttribute('aria-busy','false');
    }
  }

  function showReanalysis() {
    if (!record.reanalysis) return;
    const box = $('[data-reanalysis]');
    const button = $('[data-reanalysis-button]');
    const link = $('[data-reanalysis-link]');
    const status = $('[data-reanalysis-status]');
    const reportUrl = id => {
      const url = new URL(api.reportUrl(id), location.origin);
      for (const key of ['from', 'origin', 'metric', 'days', 'version', 'first', 'second']) {
        if (search.has(key)) url.searchParams.set(key, search.get(key));
      }
      return url;
    };
    box.hidden = false;
    if (record.reanalysis.report_id) {
      link.href = reportUrl(record.reanalysis.report_id);
      link.hidden = false;
      return;
    }
    button.hidden = false;
    button.onclick = async () => {
      button.disabled = true;
      status.textContent = '正在重新分析原图…';
      status.hidden = false;
      try {
        const result = await api.reanalyze(record.id);
        location.assign(reportUrl(result.id));
      } catch (error) {
        if (error.status === 401) showLogin();
        else status.textContent = api.friendly(error);
        button.disabled = false;
      }
    };
  }

  function showLogin() {
    const link = document.createElement('a');
    const query = new URLSearchParams({return:'report', id:recordId, tab:location.hash.slice(1)});
    for (const key of ['from', 'origin', 'metric', 'days', 'version']) {
      if (search.has(key)) query.set(key, search.get(key));
    }
    link.href = '../account/?' + query;
    link.textContent = '前往登录';
    content.hidden = true;
    notice.hidden = false;
    notice.replaceChildren('登录后查看你的检测报告。', link);
  }

  async function load() {
    if (!/^[1-9][0-9]*$/.test(recordId) || !Number.isSafeInteger(Number(recordId))) {
      notice.textContent = '请从检测结果或「肌肤记录」打开一条报告。';
      return;
    }
    if (!api.isLoggedIn()) {
      showLogin();
      return;
    }
    try {
      record = await api.assessment(recordId);
      visuals = record.visuals || {};
      const map = visuals.acne;
      geometry = map?.version === 1 && map.face_outline?.length && map.regions && map.size ? map : null;
      if (record.image_path) {
        const url = await api.imageUrl(recordId).catch(error => {
          if (error.status === 401) throw error;
          return '';
        });
        if (url) original = { url, title: '原图', bounds: geometry ? [0, 0, ...geometry.size]
          : [0, 0, record.image_width || 1, record.image_height || 1] };
      }
      portrait = portraits.mount($('[data-portrait]'), geometry, original, { explore, lock });
      regionSelect.add(new Option('全脸', 'all'));
      textureReference.add(new Option('纹理对照区域', ''));
      for (const [key, , label] of portraits.regions) {
        if (geometry?.regions[key] || record.region_metrics?.[key]) regionSelect.add(new Option(label, key));
        if (geometry?.regions[key]) textureReference.add(new Option(label, key));
      }
      regionSelect.hidden = regionSelect.options.length === 1;
      $('.stage-tools').hidden = !geometry && !original && regionSelect.hidden;
      drawThumbs = portraits.thumbnails($('[data-detail-images]'));
      updateData = window.SkinIsland.reportData.mount(record, geometry);
      showQuality();
      showMetadata();
      showAdvice();
      showReanalysis();
      const print = $('#print-report');
      print.disabled = false;
      print.onclick = () => window.print();
      notice.hidden = true;
      content.hidden = false;
      showPage();
      window.addEventListener('hashchange', showPage);
    } catch (error) {
      if (error.status === 401) showLogin();
      else notice.textContent = api.friendly(error);
    }
  }

  regionSelect.addEventListener('change', () => lock(regionSelect.value, null, false));
  layerSelect.addEventListener('change', () => {
    rememberedLayers.set(mode, layerSelect.value);
    paint();
  });
  textureReference.addEventListener('change', paint);
  adjustment.addEventListener('input', () => refreshLayer(chosenLayer()));
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && locked && !document.fullscreenElement) {
      hovered = wholeFace;
      lock('all', null);
    }
  });
  adviceButton.addEventListener('click', generateAdvice);
  load();
})();
