/* 检测报告渲染 — web/detect/report.js
 *
 * 只负责"把后端返回的 JSON 变成可看的报告"，不碰网络、不碰 3D。
 * 依赖字段（全部来自 POST /api/assessments 的真实响应）：
 *   skin_score / quality_flag / valid_regions / failed_metrics
 *   metrics{acne_score,pore_score,redness_score,uniform_score}
 *   regions{forehead,right_cheek,left_cheek,chin} 每区含 name_cn/valid/total_score/各项 score
 *   quality_report{ok,checks{...},violations}
 *   algorithm_version / analysis_edge / frame_count / create_time / id
 */
(function () {
  'use strict';

  var METRICS = [
    { key: 'acne_score', label: '痘痘', hint: '越高越少痘' },
    { key: 'pore_score', label: '毛孔', hint: '越高越细腻' },
    { key: 'redness_score', label: '泛红', hint: '越高越稳定' },
    { key: 'uniform_score', label: '均匀度', hint: '越高越均匀' }
  ];

  var REGION_ORDER = ['forehead', 'right_cheek', 'left_cheek', 'chin'];

  var QUALITY_FLAG_TEXT = {
    ok: '质量合格',
    partial: '部分区域失效',
    low: '质量不足'
  };

  var CHECK_TEXT = {
    resolution: function (c) { return '分辨率 · 短边 ' + c.short_edge + ' px（要求 ≥' + c.min + '）'; },
    face: function (c) { return '人脸数量 · ' + c.count + ' 张'; },
    sharpness: function (c) { return '清晰度 · ' + c.value + '（要求 ≥' + c.min + '）'; },
    exposure: function (c) {
      return '曝光 · 过曝 ' + pct(c.over_ratio) + ' / 欠曝 ' + pct(c.under_ratio);
    },
    tilt: function (c) { return '头部倾斜 · ' + c.roll_deg + '°（要求 ≤' + c.max + '°）'; }
  };

  function esc(v) {
    return String(v === null || v === undefined ? '' : v)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function num(v) {
    return typeof v === 'number' && isFinite(v) ? v : null;
  }

  function fmt(v) {
    var n = num(v);
    return n === null ? '—' : n.toFixed(1);
  }

  /** 整数显示：id / 区域数 / 帧数 / 长边不该出现 "49.0" 这种。 */
  function fmtInt(v) {
    var n = num(v);
    return n === null ? '—' : String(Math.round(n));
  }

  function pct(v) {
    var n = num(v);
    return n === null ? '—' : (n * 100).toFixed(1) + '%';
  }

  function tone(score) {
    var n = num(score);
    if (n === null) return 'is-none';
    if (n >= 80) return 'is-good';
    if (n >= 60) return 'is-mid';
    return 'is-low';
  }

  function bar(score) {
    var n = num(score);
    var w = n === null ? 0 : Math.max(0, Math.min(100, n));
    return '<div class="detect-bar"><i class="' + tone(score) + '" style="width:' + w.toFixed(1) + '%"></i></div>';
  }

  function metricRows(metrics) {
    return METRICS.map(function (m) {
      var v = metrics ? metrics[m.key] : null;
      return '<div class="detect-metric">'
        + '<div class="detect-metric-row">'
        + '<b>' + esc(m.label) + '</b>'
        + '<span class="detect-metric-hint">' + esc(m.hint) + '</span>'
        + '<em class="' + tone(v) + '">' + fmt(v) + '</em>'
        + '</div>'
        + bar(v)
        + '</div>';
    }).join('');
  }

  function regionCards(regions) {
    if (!regions) return '';
    return REGION_ORDER.map(function (key) {
      var r = regions[key];
      if (!r) return '';
      if (r.valid === false) {
        return '<article class="detect-region is-invalid">'
          + '<header><b>' + esc(r.name_cn || key) + '</b><span>区域无效</span></header>'
          + '<p class="detect-region-empty">该区域像素不足或被遮挡，未参与评分。</p>'
          + '</article>';
      }
      var rows = METRICS.map(function (m) {
        var v = r[m.key];
        return '<li><span>' + esc(m.label) + '</span><em class="' + tone(v) + '">' + fmt(v) + '</em></li>';
      }).join('');
      return '<article class="detect-region">'
        + '<header><b>' + esc(r.name_cn || key) + '</b>'
        + '<span class="' + tone(r.total_score) + '">' + fmt(r.total_score) + '</span></header>'
        + '<ul>' + rows + '</ul>'
        + '</article>';
    }).join('');
  }

  function qualityPanel(q) {
    if (!q || !q.checks) return '';
    var items = Object.keys(q.checks).map(function (key) {
      var c = q.checks[key] || {};
      var text = CHECK_TEXT[key] ? CHECK_TEXT[key](c) : key;
      return '<li class="' + (c.ok ? 'is-ok' : 'is-bad') + '">'
        + '<span class="detect-check-mark">' + (c.ok ? '✓' : '!') + '</span>'
        + esc(text) + '</li>';
    }).join('');
    var warn = q.thresholds_calibrated === false
      ? '<p class="detect-note">质量阈值尚未用真实坏样本标定，目前只提示、不拦截。</p>'
      : '';
    return '<section class="detect-quality"><h4>拍摄质量</h4><ul>' + items + '</ul>' + warn + '</section>';
  }

  function flagBadges(p) {
    var out = [];
    out.push('<span class="detect-badge ' + (p.quality_flag === 'ok' ? 'is-good' : 'is-mid') + '">'
      + esc(QUALITY_FLAG_TEXT[p.quality_flag] || p.quality_flag || '质量未知') + '</span>');
    out.push('<span class="detect-badge">有效区域 ' + fmtInt(p.valid_regions) + '/4</span>');
    out.push('<span class="detect-badge">' + (p.frame_count > 1 ? fmtInt(p.frame_count) + ' 帧中位数' : '单帧') + '</span>');
    if (p.failed_metrics && p.failed_metrics.length) {
      out.push('<span class="detect-badge is-low">失败指标 ' + p.failed_metrics.length + ' 项</span>');
    }
    return out.join('');
  }

  function metaLine(p, meta) {
    var bits = [];
    bits.push('算法 ' + esc(p.algorithm_version || '—'));
    bits.push('分析长边 ' + fmtInt(p.analysis_edge) + ' px');
    bits.push('来源 ' + esc(p.source || (meta && meta.source) || '—'));
    if (p.gender) bits.push('性别 ' + (p.gender === 'male' ? '男' : '女'));
    bits.push('记录 #' + fmtInt(p.id));
    if (p.create_time) bits.push(esc(p.create_time));
    if (meta && meta.processTime) bits.push('服务端耗时 ' + esc(meta.processTime) + ' s');
    return bits.join(' · ');
  }

  /**
   * 渲染完整报告。
   * @param {HTMLElement} box 报告容器
   * @param {object} payload POST /api/assessments 的响应体
   * @param {{imageUrl?:string, processTime?:string, source?:string}} meta
   */
  function render(box, payload, meta) {
    meta = meta || {};
    var p = payload || {};
    var photo = meta.imageUrl
      ? '<figure class="detect-photo"><img src="' + esc(meta.imageUrl) + '" alt="本次检测的原图缩略"></figure>'
      : '';

    box.innerHTML = ''
      + '<div class="detect-report-title"><span>✦</span><div>'
      + '<h3>肌肤观察报告</h3>'
      + '<p>本次由本机后端完成真实检测，分数来自 CV 算法。</p>'
      + '</div><span class="clinic-report-badge">真实</span></div>'
      + '<div class="detect-head">'
      + '  <div class="detect-score ' + tone(p.skin_score) + '">'
      + '    <span class="detect-score-num">' + fmt(p.skin_score) + '</span>'
      + '    <span class="detect-score-unit">分</span>'
      + '    <span class="detect-score-label">综合肌肤评分</span>'
      + '  </div>'
      + '  <div class="detect-flags">' + flagBadges(p) + '</div>'
      + '  ' + photo
      + '</div>'
      + '<section class="detect-metrics"><h4>四项指标</h4>' + metricRows(p.metrics) + '</section>'
      + '<section class="detect-regions"><h4>四个区域</h4>'
      + '  <div class="detect-region-grid">' + regionCards(p.regions) + '</div>'
      + '</section>'
      + qualityPanel(p.quality_report)
      + '<p class="detect-meta">' + metaLine(p, meta) + '</p>'
      + '<p class="detect-disclaimer">本报告由计算机视觉算法计算，用于观察皮肤状态变化，'
      + '<b>不是医学诊断</b>，不能作为就医依据。</p>';

    return box;
  }

  window.SkinIsland = window.SkinIsland || {};
  window.SkinIsland.report = { render: render, tone: tone, fmt: fmt };
})();
