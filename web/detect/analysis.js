(function () {
  'use strict';

  const api = window.SkinIsland.detectApi;
  const acne = window.SkinIsland.acne;
  const raster = window.SkinIsland.reportRaster;
  const $ = selector => document.querySelector(selector);
  const notice = $('[data-report-status]');
  const content = $('[data-report-content]');
  const adviceStatus = $('[data-advice-status]');
  const adviceText = $('[data-advice-text]');
  const adviceButton = $('[data-advice-generate]');
  // 建议文本的展示上限。新记录正常 900~1200 字符；上限只用来兜住历史上
  // 失控到 12~26 万字符的 legacy_bad 记录，不参与生成侧的任何判断。
  const MAX_ADVICE_CHARS = 1500;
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

  /** 分数档位只用来给数字上色（<60 偏低 / 60–79 中等），不做任何"好/坏"判定。 */
  function scoreLevel(value) {
    if (value < 60) return 'low';
    if (value < 80) return 'mid';
    return '';
  }

  /**
   * 顶部分数摘要。
   *
   * 综合分与四项分数此前只出现在「皮肤趋势」的折线图上 —— 报告页反而只有点位图
   * 和热力图，进来先找不到"这次多少分"。这里把 `GET /api/assessments/{id}`
   * 已经返回的字段直接渲染出来，不额外发请求。
   */
  function showScores() {
    const box = $('[data-report-score]');
    if (!box) return;
    if (!validNumber(record.skin_score)) {      // 老记录只有 beauty_score，不硬凑一个分数出来
      box.hidden = true;
      return;
    }
    const set = (key, value) => {
      const node = box.querySelector('[data-score="' + key + '"]');
      if (!node) return;
      if (validNumber(value)) {
        node.textContent = value.toFixed(1);
        const level = scoreLevel(value);
        if (level) node.dataset.level = level;
        else node.removeAttribute('data-level');
      } else {
        node.textContent = '—';
        node.removeAttribute('data-level');
      }
    };
    set('skin', record.skin_score);
    set('acne', record.acne_score);
    set('pore', record.pore_score);
    set('redness', record.redness_score);
    set('uniform', record.uniform_score);

    // 口径信息 + 区域不全的说明（partial / low_quality 两种情况必须说出来）
    const bits = [];
    if (record.algorithm_version) bits.push('算法 ' + record.algorithm_version);
    if (validNumber(record.analysis_edge)) bits.push('分析长边 ' + record.analysis_edge);
    if (record.frame_count) bits.push(record.frame_count + ' 帧');
    if (record.capture_source) bits.push(record.capture_source);
    const warning = box.querySelector('[data-score="warning"]');
    if (record.quality_flag === 'partial') {
      warning.textContent = '部分区域没取得数据，综合分只按有效区域计算，这条记录不进趋势。';
    } else if (record.quality_flag === 'low_quality') {
      warning.textContent = '有区域整块没算出来，这次结果参考价值有限。';
    }
    warning.hidden = !warning.textContent;
    box.querySelector('[data-score="note"]').textContent = bits.join(' · ');
    box.querySelector('[data-score-details]').hidden = !bits.length;
    box.hidden = false;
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
        sidebar: $('[data-raster-controls="' + kind + '"]'),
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

  // 「重新生成」的两段式确认状态。覆盖是不可撤销的（旧文本直接被替换掉），
  // 一次生成还要消耗模型额度，所以不让「点一下就没了」。
  let confirming = false;
  let confirmTimer = 0;

  /**
   * 把 `ai_error` 归成一句话。
   *
   * 后端带回来的是**原始 HTTP 错误体**（实测长这样：
   * `LLM 接口返回 401: {"error":{"message":"Authentication Fails, ..."}}`），
   * 直接塞进状态栏就是糊一屏 JSON。给用户看的只需要"哪一类原因"。
   */
  function adviceErrorReason(raw) {
    const text = String(raw || '');
    if (!text) return '';
    if (/超时|timeout/i.test(text)) return '在线模型响应超时';
    if (/\b(401|403)\b|invalid|authentication|api[ _-]?key/i.test(text)) return '在线模型鉴权失败';
    if (/\b429\b|rate.?limit|too many/i.test(text)) return '在线模型请求过于频繁';
    if (/\b5\d\d\b|unavailable|overload/i.test(text)) return '在线模型服务暂时不可用';
    return '在线模型暂时不可用';
  }

  function resetConfirm() {
    if (confirmTimer) clearTimeout(confirmTimer);
    confirmTimer = 0;
    confirming = false;
  }

  function showAdvice() {
    const detail = (record.suggestion || '').trim();
    const fallback = record.data_status === 'ai_failed';
    // ⚠️ 旧版 AI 输出曾经失控到 12~26 万字符（data_status='legacy_bad'，实测最长
    //    260,033 字符），而「我的记录」列表**不过滤** legacy_bad —— 这类记录点进来
    //    会把整页糊成一堵字墙。所以这里按展示上限截断，并明确告诉用户为什么。
    //    2026-12 起提示词已收紧 + 落库前 3000 字符兜底，新记录不会再出现这种长度。
    const legacy = record.data_status === 'legacy_bad';
    const plain = detail.replace(/^#{1,6}[ \t]+/gm, '');
    const tooLong = plain.length > MAX_ADVICE_CHARS;
    const body = tooLong ? plain.slice(0, MAX_ADVICE_CHARS) : plain;
    // 建议是 Markdown（`- 要点` / `**加粗**`），库里就是原样存的；
    // 交给 mdtext 渲染成真正的列表与加粗，别把 `**` 当符号显示给用户。
    const md = window.SkinIsland && window.SkinIsland.mdtext;
    if (md) {
      md.render(adviceText, body);
      if (tooLong) {
        const more = document.createElement('p');
        more.className = 'md-line md-cut';
        more.textContent = '…（原文 ' + plain.length + ' 字符，已截断）';
        adviceText.appendChild(more);
      }
    } else {
      adviceText.textContent = tooLong
        ? body + '\n…（原文 ' + plain.length + ' 字符，已截断）'
        : body;
    }
    adviceText.hidden = !detail;
    const planLink = $('[data-advice-plan]');
    planLink.hidden = !detail || legacy || tooLong || Boolean(record.is_demo);
    planLink.href = '/web/?care=plan&record=' + encodeURIComponent(record.id);
    adviceStatus.textContent = detail
      ? (fallback ? '基础护理建议 · 可让柯基医生重看一次'
        : legacy || tooLong ? '这条旧记录的建议文本异常冗长（历史版本 AI 输出失控），仅显示开头，建议重新生成。'
          : '柯基医生已看过这次检测')
      : '让柯基医生看看这次的检测结果。';
    // 按钮**一直给**：以前只在 fallback / legacy / 超长时才出现「重新生成」，
    // 于是一条正常的建议如果不满意就完全没路可走（只能删记录重传）。
    adviceButton.hidden = false;
    adviceButton.textContent = detail ? '重新生成建议' : '请柯基医生看看';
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
      adviceStatus.textContent = '柯基医生正在看这次检测…（已接收 ' + raw.length + ' 字符）';
      return;
    }
    const clipped = body.length > MAX_ADVICE_CHARS ? body.slice(0, MAX_ADVICE_CHARS) : body;
    // 预览走纯文本：流到一半时 `**` 还没配对，直接渲染会先闪出星号再消失
    const md = window.SkinIsland && window.SkinIsland.mdtext;
    adviceText.textContent = md ? md.toPlain(clipped) : clipped;
    adviceText.hidden = false;
    adviceStatus.textContent = '正在生成…（' + clipped.length + ' 字符）';
  }

  async function generateAdvice(options) {
    const overwrite = Boolean(options && options.overwrite);
    resetConfirm();
    adviceButton.disabled = true;
    adviceStatus.textContent = overwrite
      ? '柯基医生正在重看这次检测…' : '柯基医生正在看这次检测…';
    adviceText.hidden = true;
    adviceText.textContent = '';
    let raw = '';
    try {
      const result = await api.generateAdvice(record.id, {
        // force 必须显式带：不带的话后端幂等回放旧文本（cached: true），
        // 「重新生成」就成了空动作。
        force: overwrite,
        onMeta(meta) {
          // 没配 Key 时后端会走规则模式，提前把话说清楚，别让人等完再猜
          if (meta.ai_enabled === false) {
            adviceStatus.textContent = overwrite
              ? '未配置在线模型，正在重新生成基础护理建议…'
              : '未配置在线模型，正在生成基础护理建议…';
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
      record.suggestion = result.detail;
      record.data_status = result.data_status;
      if (result.skin_type) record.skin_type = result.skin_type;
      showAdvice();
      if (result.kept_previous) {
        // 后端在「这次降级成规则模式」时救回了原来那条好建议：文本没被换掉，
        // 但必须说清楚这次没成功，否则用户以为点了个寂寞。
        const reason = adviceErrorReason(result.ai_error);
        adviceStatus.textContent = '重新生成失败，已保留原有建议。'
          + (reason ? '（' + reason + '）' : '');
      } else if (result.source === 'ai') {
        adviceStatus.textContent = overwrite ? '柯基医生建议已更新。' : '柯基医生建议已保存。';
      } else {
        adviceStatus.textContent = '在线模型本次未返回内容，已给出基础护理建议。';
      }
    } catch (error) {
      // 失败时把界面还原成"库里真实的状态"，不要留下半截预览冒充已保存
      showAdvice();
      adviceStatus.textContent = api.friendly(error);
      adviceButton.textContent = '重试生成';
    } finally {
      adviceButton.disabled = false;
    }
  }

  /**
   * 按钮点击 → 分两步的「重新生成」。
   *
   * 库里已经有一条**正常**建议时，第一次点击只是提醒「会覆盖、会花钱」，
   * 再点一次才真的发请求；`ai_failed` / `legacy_bad` / 超长的记录不啰嗦 ——
   * 那些文本本来就是要换掉的。8 秒不动手就自动退回普通状态，不留一个
   * 「确认中」的按钮挂在那儿。
   */
  function onAdviceClick() {
    const detail = (record.suggestion || '').trim();
    const good = Boolean(detail) && record.data_status === 'ok';
    if (good && !confirming) {
      confirming = true;
      adviceButton.textContent = '再点一次：覆盖已保存的建议';
      adviceStatus.textContent = '重新生成会覆盖已保存的建议，并重新调用一次在线模型。';
      confirmTimer = setTimeout(() => {
        resetConfirm();
        if (!adviceButton.disabled) showAdvice();
      }, 8000);
      return;
    }
    generateAdvice({ overwrite: Boolean(detail) });
  }

  async function load() {
    const params = new URLSearchParams(location.search);
    const id = params.get('record') || '';
    if (!/^[1-9][0-9]*$/.test(id) || !Number.isSafeInteger(Number(id))) {
      notice.textContent = '请从检测结果或「我的记录」打开一条报告。';
      return;
    }
    $('[data-advice-chat]').href='/web/?clinic=rest&record='+id;
    if(params.get('from')==='trend'){
      const state=new URLSearchParams({clinic:'trend'});
      for(const key of ['metric','days','version'])if(params.has(key))state.set(key,params.get(key));
      const back=$('.report-back');
      back.href='/web/?'+state;
      back.textContent='← 返回变化趋势';
    }
    if (params.get('from') === 'records') {
      const back = $('.report-back');
      back.href = '/web/?clinic=records&record=' + encodeURIComponent(id);
      back.textContent = '← 返回检测记录';
    }
    if (params.get('from') === 'care' || params.get('from') === 'plan') {
      const back = $('.report-back');
      const fromPlan = params.get('from') === 'plan';
      back.href = '/web/?care=' + (fromPlan ? 'plan' : 'profile');
      back.textContent = fromPlan ? '← 返回本周护理计划' : '← 返回肌肤档案';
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
      showScores();
      showAdvice();
      showLegacyScores();
      acneView = acne.render($('[data-acne-detail]'), geometry, original, selectRegion);
      selectRegion('all');
      showPage();
      notice.hidden = true;
      content.hidden = false;
      if(location.hash==='#advice-title')$('[data-advice-chat]').closest('section').scrollIntoView();
      window.addEventListener('hashchange', showPage);
    } catch (error) {
      notice.textContent = api.friendly(error);
    }
  }

  adviceButton.addEventListener('click', onAdviceClick);
  load();
})();
