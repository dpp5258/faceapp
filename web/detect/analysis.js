(function () {
  'use strict';

  const api = window.SkinIsland.detectApi;
  const acne = window.SkinIsland.acne;
  const raster = window.SkinIsland.reportRaster;
  const $ = selector => document.querySelector(selector);
  const notice = $('[data-report-status]');
  const content = $('[data-report-content]');
  const regionNames = new Map(acne.regions);
  const tabs = Array.from(document.querySelectorAll('[data-report-tab]'));
  const panels = Array.from(document.querySelectorAll('[data-panel]'));
  const legacyScoreFields = [
    ['skin_score', '原版综合肌肤分'], ['acne_score', '痘痘'],
    ['pore_score', '毛孔'], ['redness_score', '泛红'], ['uniform_score', '均匀度']
  ];
  const reportPictures = {
    redness: {
      kind: 'redness', title: '泛红图',
      alternate: { kind: 'redness_overlay', mode: 'overlay', label: '仅泛红', transparent: true }
    },
    texture: { kind: 'texture', title: '纹理增强图', regional: true },
    quality: {
      kind: 'brightness', title: '五区亮度差异图',
      alternate: { kind: 'brightness_full', mode: 'full', label: '全脸亮度差异图' }
    }
  };
  const issueNames = { blurry: '偏糊', overexposed: '过曝', underexposed: '欠曝' };

  let record;
  let geometry;
  let quality;
  let faceQuality;
  let visuals;
  let original;
  let faceMap;
  let acneView;
  let region = 'all';
  const regionButtons = new Map();
  const pictures = new Map();
  const loadingPictures = new Set();

  function validNumber(value) {
    return typeof value === 'number' && Number.isFinite(value);
  }

  function summary(metric) {
    const name = regionNames.get(region);
    if (visuals[metric]) {
      if (metric === 'redness') return '查看全脸连续泛红图';
      return region === 'all' || geometry.regions[region]
        ? name + ' · 查看灰度纹理' : name + ' · 未取得有效图像';
    }
    return metric === 'redness' ? '这条记录暂无泛红图' : '这条记录暂无纹理图';
  }

  function acneSummary() {
    const name = regionNames.get(region);
    const areas = geometry && geometry.regions;
    if (!areas) return '本次记录暂无点位';
    const entries = region === 'all' ? Object.values(areas) : [areas[region]].filter(Boolean);
    if (!entries.length) return name + ' · 暂无点位数据';
    const count = entries.reduce((total, area) => total + area.spots.length, 0);
    return name + ' · ' + count + ' 处疑似痘痘点位';
  }

  function qualitySummary() {
    if (faceQuality) {
      const issues = faceQuality.issues.map(issue => issueNames[issue] || issue);
      return faceQuality.score + ' / 100 · ' + (issues.length ? issues.join('、') : '未提示明显异常');
    }
    if (!quality || !quality.checks) return '本次记录暂无照片质量数据';
    const flags = new Set((quality.violations || []).map(item => item.code));
    const messages = [];
    if (flags.has('IMAGE_BLURRY')) messages.push('可能偏糊');
    if (flags.has('OVEREXPOSED')) messages.push('可能过曝');
    if (flags.has('UNDEREXPOSED')) messages.push('可能偏暗');
    return messages.length ? messages.join('、') : '现有全图检查未提示模糊或曝光异常';
  }

  function showQualityChecks() {
    const box = $('[data-quality-detail]');
    if (!faceQuality && (!quality || !quality.checks)) {
      box.textContent = qualitySummary();
      return;
    }
    const intro = document.createElement('p');
    intro.className = 'report-reading';
    intro.textContent = (faceQuality ? '面部质量参考分 · ' : '现有全图检查 · ') + qualitySummary();
    const list = document.createElement('dl');
    list.className = 'report-quality-list';
    const { sharpness, exposure } = faceQuality || quality.checks;
    const formatRatio = value => validNumber(value) ? (value * 100).toFixed(1) + '%' : '暂无';
    const rows = [
      ['清晰度', faceQuality ? sharpness.score + ' / 100'
        : sharpness && validNumber(sharpness.value) ? String(sharpness.value) : '暂无'],
      ['接近过曝的像素', formatRatio(exposure && exposure.over_ratio)],
      ['接近欠曝的像素', formatRatio(exposure && exposure.under_ratio)]
    ];
    if (faceQuality) rows.splice(1, 0, ['曝光', exposure.score + ' / 100']);
    for (const [label, value] of rows) {
      const term = document.createElement('dt');
      const detail = document.createElement('dd');
      term.textContent = label;
      detail.textContent = value;
      list.append(term, detail);
    }
    box.replaceChildren(intro, list);
  }

  function showLegacyScores() {
    if (geometry || faceQuality || visuals.redness || visuals.texture) return;
    const values = legacyScoreFields.filter(([key]) => validNumber(record[key]));
    if (!values.length) return;
    const details = $('[data-legacy-scores]');
    const list = details.querySelector('dl');
    for (const [key, name] of values) {
      const label = document.createElement('dt');
      const value = document.createElement('dd');
      label.textContent = name;
      value.textContent = record[key].toFixed(1) + ' / 100';
      list.append(label, value);
    }
    details.hidden = false;
  }

  function selectRegion(key) {
    region = key;
    if (faceMap) faceMap.select(key);
    for (const [name, button] of regionButtons) {
      button.setAttribute('aria-pressed', String(name === key));
    }
    $('[data-selected-area]').textContent = regionNames.get(key);
    $('[data-region-status]').textContent = !faceMap ? '这条记录没有分区图。'
      : key !== 'all' && !geometry.regions[key] ? '这次照片未取得该分区的数据。' : '';
    $('[data-summary="acne"]').textContent = acneSummary();
    $('[data-summary="quality"]').textContent = qualitySummary();
    for (const metric of ['redness', 'texture']) {
      const text = summary(metric);
      $('[data-summary="' + metric + '"]').textContent = text;
      $('[data-detail-reading="' + metric + '"]').textContent = text;
    }
  }

  function showPage() {
    const key = location.hash.slice(1);
    const chosen = tabs.some(tab => tab.dataset.reportTab === key) ? key : 'overview';
    for (const tab of tabs) {
      if (tab.dataset.reportTab === chosen) tab.setAttribute('aria-current', 'page');
      else tab.removeAttribute('aria-current');
    }
    for (const panel of panels) panel.hidden = panel.dataset.panel !== chosen;
    if (chosen === 'acne' && acneView) acneView.select(region);
    if (reportPictures[chosen]) showPicture(reportPictures[chosen]);
  }

  async function showPicture(options) {
    const { kind, title, regional, alternate } = options;
    const existing = pictures.get(kind);
    if (existing) {
      if (regional) existing.select(region);
      return;
    }
    const box = $('[data-raster="' + kind + '"]');
    const useAlternate = !visuals[kind] && alternate && !alternate.transparent && visuals[alternate.kind];
    const primaryKind = useAlternate ? alternate.kind : kind;
    const primaryTitle = useAlternate ? alternate.label : title;
    const asset = visuals[primaryKind];
    if (!asset || !geometry) {
      box.textContent = '这条记录暂无' + title + '。重新上传照片后可生成。';
      return;
    }
    if (loadingPictures.has(kind)) return;
    loadingPictures.add(kind);
    box.textContent = '正在读取' + title + '…';
    try {
      const [picture, alternatePicture] = await Promise.all([
        api.imageUrl(record.id, primaryKind),
        alternate && !useAlternate ? api.imageUrl(record.id, alternate.kind).catch(() => '') : '',
      ]);
      const view = raster.render(box, {
        geometry, asset, picture, original, title: primaryTitle, regional, onSelect: selectRegion,
        alternate: alternatePicture ? { ...alternate, picture: alternatePicture } : null
      });
      pictures.set(kind, view);
      view.select(regional ? region : 'all');
      const legend = $('[data-legend="' + kind + '"]');
      if (legend) legend.hidden = false;
    } catch (error) {
      box.textContent = api.friendly(error);
    } finally {
      loadingPictures.delete(kind);
    }
  }

  async function load() {
    const id = new URLSearchParams(location.search).get('record') || '';
    if (!/^[1-9][0-9]*$/.test(id) || !Number.isSafeInteger(Number(id))) {
      notice.textContent = '请从检测结果或「我的记录」打开一条报告。';
      return;
    }
    if (!api.isLoggedIn()) {
      notice.textContent = '请回到皮肤检测台登录后，再打开报告。';
      return;
    }
    try {
      record = await api.assessment(id);
      visuals = record.visuals || {};
      geometry = visuals.acne;
      quality = visuals.capture_quality;
      faceQuality = visuals.photo_quality;
      original = record.image_path ? await api.imageUrl(id).catch(() => '') : '';
      const meta = $('[data-record-meta]');
      meta.textContent = ['记录 #' + record.id, record.create_time].filter(Boolean).join(' · ');
      meta.hidden = false;
      faceMap = acne.renderMap($('[data-face-map]'), geometry, original, selectRegion);
      const controls = $('[data-region-controls]');
      if (faceMap) {
        for (const [key, label] of acne.regions) {
          const button = document.createElement('button');
          button.type = 'button';
          button.dataset.region = key;
          button.textContent = label;
          button.addEventListener('click', () => selectRegion(key));
          regionButtons.set(key, button);
          controls.append(button);
        }
      } else {
        controls.hidden = true;
      }
      showQualityChecks();
      showLegacyScores();
      acneView = acne.render($('[data-acne-detail]'), geometry, original, selectRegion);
      selectRegion('all');
      showPage();
      notice.hidden = true;
      content.hidden = false;
      window.addEventListener('hashchange', showPage);
    } catch (error) {
      notice.textContent = api.friendly(error);
    }
  }

  load();
})();
