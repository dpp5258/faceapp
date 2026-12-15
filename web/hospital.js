// 医院 = 真实皮肤检测入口。分数由本机后端（FastAPI + MediaPipe）计算，照片会离开浏览器。
// 接口层在 detect/api.js，报告渲染在 detect/report.js —— 本文件只负责交互流程。
let hospitalPhoto = null;      // 本地预览用的 blob URL
let hospitalFile = null;       // 真正要上传的 File 对象
let hospitalTimer = null;
let hospitalRun = 0;
let hospitalRecords = [];      // 服务端返回的历史记录（首页也读它的 length）
// 令牌失效时把面板切回登录态的函数（在 openHospital 里赋值）。
// 为什么需要它：令牌只存后端内存，**服务一重启就全部失效**；api.js 收到 401 只会
// 静默清掉 sessionStorage，不会重画界面 —— 结果就是面板一直显示"已登录：xxx"、
// 开始按钮禁用、错误提示写着"登录已过期"，但**登录框不回来**，用户无处可登录。
let refreshAuthUI = null;

function stopHospitalScan() {
  clearInterval(hospitalTimer);
  hospitalTimer = null;
  hospitalRun++;
}
districtDialog.addEventListener('close', stopHospitalScan);

function detectApi() {
  return window.SkinIsland && window.SkinIsland.detectApi;
}
function detectReport() {
  return window.SkinIsland && window.SkinIsland.report;
}

function openHospital({ initialTab, focusRecord } = {}) {
  stopHospitalScan();
  districtDialog.classList.add('hospital-mode');
  districtDialog.setAttribute('aria-label', '小岛医院皮肤观察室');
  districtDialog.classList.toggle('in-clinic', root.dataset.insideClinic === 'true');

  const content = districtDialog.querySelector('.district-content');
  content.innerHTML = `
    <header class="clinic-header"><div class="clinic-wordmark"><span>✚</span><div>小岛医院<small>ISLAND CLINIC</small></div></div><span class="clinic-demo">真实检测</span></header>
    <nav class="clinic-nav" aria-label="医院服务"><button type="button" class="is-current" data-clinic-tab="observe">皮肤观察室</button><button type="button" data-clinic-tab="records">我的记录 <span class="record-count">${hospitalRecords.length}</span></button><button type="button" data-clinic-tab="trend">皮肤趋势</button></nav>
    <div class="clinic-observe">
      <section class="clinic-welcome"><div><div class="clinic-kicker">欢迎来到小岛医院</div><h2>从一次皮肤观察开始</h2><p>选一张清晰正脸照，查看痘痘、泛红、脸部纹理和照片质量。</p></div><div class="clinic-building" aria-hidden="true"><div class="clinic-cloud"></div><div class="clinic-mini"><b>✚</b><i></i><i></i><i></i><i></i><em></em></div><div class="clinic-tree"></div></div></section>
      <ol class="clinic-steps" aria-label="观察步骤"><li class="active">1 选择照片</li><li>2 上传分析</li><li>3 查看报告</li></ol>
      <div class="clinic-workspace">
        <section class="clinic-photo-panel"><div class="clinic-section-label">你的照片</div><div class="clinic-photo" aria-label="皮肤照片预览"><div class="clinic-placeholder"><div class="clinic-face"></div><span>在这里放入一张照片</span></div><img class="clinic-preview" alt="所选皮肤照片的本地预览" hidden><div class="clinic-scan-line" hidden></div></div><label class="clinic-file-button">选择皮肤照片<input class="clinic-file" type="file" accept="image/jpeg,image/png,image/webp" aria-label="选择皮肤照片"></label><!-- 格式/大小那句提示删了：accept 已经限制类型，超限时下面的 clinic-error 会明确报错「请选择 8 MB 以内的 JPG、PNG 或 WebP 图片。」，常驻提示是重复信息。⚠️ 这个模板字符串里不能写反引号，会把模板截断 --><p class="clinic-error" role="alert" hidden></p></section>
        <section class="clinic-controls">
          <div class="clinic-section-label">连接与账号 <span class="detect-server"></span></div>
          <div class="detect-login"></div>
          <!-- 原来这里有个「性别（写入记录，用于后续统计）」下拉框，2026-12-15 删除。
               原因：本版本评分**不按性别差异化**（analyzer.analyze_skin 的注释写了，男女理想
               基准在口径改造后已失配），而且 gender 从来没落过库（assessments 无该列、
               INSERT 也没有它）——留着就是个假的承诺。等采集到分性别样本、由
               scripts/calibrate.py 分别标定锚点后再接回来。 -->
          <!-- 这一段「查看面部观察报告 + 分析完成后可按分区查看…」删了：
               检测完成后按钮下方直接出现报告卡片与「打开分析报告」入口，
               同一件事在这块说明里又说一遍，等于把「看报告」写了两处。 -->
          <button type="button" class="clinic-primary clinic-start" disabled>开始检测</button>
          <div class="clinic-progress" hidden><progress max="100" aria-label="分析进度"></progress><span role="status">正在准备…</span></div>
        </section>
      </div>
      <section class="clinic-report" hidden aria-live="polite"></section>
    </div>
    <section class="clinic-records" hidden></section>
    <section class="clinic-trend" hidden></section>
    <footer class="clinic-footer">照片会上传至服务端分析，删除检测记录时会一并清理原图。结果仅供日常观察参考。</footer>`;

  const file = content.querySelector('.clinic-file');
  const start = content.querySelector('.clinic-start');
  const error = content.querySelector('.clinic-error');
  const preview = content.querySelector('.clinic-preview');
  const placeholder = content.querySelector('.clinic-placeholder');
  const progressPanel = content.querySelector('.clinic-progress');
  const progressBar = progressPanel.querySelector('progress');
  const statusEl = progressPanel.querySelector('[role=status]');
  const scanLine = content.querySelector('.clinic-scan-line');
  const reportEl = content.querySelector('.clinic-report');
  const steps = content.querySelectorAll('.clinic-steps li');
  const api = detectApi();

  content.querySelector('.detect-server').textContent = api && api.getBase()
    ? api.getBase().replace(/^https?:\/\//, '')
    : '未连接';

  function syncStart() {
    if (!api) { start.disabled = true; return; }
    start.disabled = !(api.isLoggedIn() && !!hospitalFile);
  }

  function showError(msg) {
    error.textContent = msg;
    error.hidden = !msg;
  }

  // ── 登录区：未登录显示表单，已登录显示账号 ──
  // note 非空时作为提示显示（用于"登录已过期，请重新登录"这类被动登出场景）
  function renderLogin(note) {
    const box = content.querySelector('.detect-login');
    if (!api) {
      box.innerHTML = '<p class="detect-login-status is-bad">接口脚本未加载，请重新构建网页。</p>';
      return;
    }
    if (api.isLoggedIn()) {
      const u = api.getUser() || {};
      box.innerHTML = ''
        + '<div class="detect-account"><b>' + (u.username || '已登录') + '</b>'
        + '<span>已连接后端</span>'
        + '<button type="button" class="detect-logout">退出</button></div>';
      box.querySelector('.detect-logout').onclick = function () {
        api.logout().then(function () {
          renderLogin();
          syncStart();
          hospitalRecords = [];
          content.querySelector('.record-count').textContent = '0';
        });
      };
      return;
    }
    box.innerHTML = ''
      + '<div class="detect-login-head"><b>先登录</b><span>检测与记录都需要账号</span></div>'
      + '<div class="detect-login-row">'
      + '  <label class="detect-field">用户名<input class="detect-username" autocomplete="username" aria-label="用户名"></label>'
      + '  <label class="detect-field">密码<input class="detect-password" type="password" autocomplete="current-password" aria-label="密码"></label>'
      + '</div>'
      + '<div class="detect-login-row"><button type="button" class="detect-login-button">登录</button></div>'
      + '<p class="detect-login-status" role="status"></p>';

    const status = box.querySelector('.detect-login-status');
    const btn = box.querySelector('.detect-login-button');
    const userInput = box.querySelector('.detect-username');
    const passInput = box.querySelector('.detect-password');

    // 被动登出（401）时把原因直接写在登录框里，用户才知道发生了什么
    if (note) {
      status.textContent = note;
      status.className = 'detect-login-status is-bad';
    } else {
      status.textContent = '演示账号 demo / demo123456（若不存在就用自己注册的账号）';
    }

    function submit() {
      const username = userInput.value.trim();
      const password = passInput.value;
      if (!username || !password) {
        status.textContent = '请填写用户名和密码。';
        status.className = 'detect-login-status is-bad';
        return;
      }
      btn.disabled = true;
      status.textContent = '正在登录…';
      status.className = 'detect-login-status';
      api.login(username, password).then(function (data) {
        passInput.value = '';
        renderLogin();
        syncStart();
        loadRecords(content, { silent: true });
        status.textContent = '';
        return data;
      }).catch(function (err) {
        status.textContent = api.friendly(err);
        status.className = 'detect-login-status is-bad';
      }).then(function () {
        btn.disabled = false;
      });
    }

    btn.onclick = submit;
    passInput.onkeydown = function (e) { if (e.key === 'Enter') submit(); };
    userInput.onkeydown = function (e) { if (e.key === 'Enter') passInput.focus(); };
  }

  // ── 选照片 ──
  if (hospitalPhoto) {
    preview.src = hospitalPhoto;
    preview.hidden = false;
    placeholder.hidden = true;
  }
  file.onchange = function () {
    stopHospitalScan();
    progressPanel.hidden = true;
    scanLine.hidden = true;
    start.textContent = '开始检测';
    const selected = file.files && file.files[0];
    if (!selected) { syncStart(); return; }
    showError('');
    const okType = ['image/jpeg', 'image/png', 'image/webp'].indexOf(selected.type) !== -1;
    if (!okType || selected.size > 8 * 1024 * 1024) {
      showError('请选择 8 MB 以内的 JPG、PNG 或 WebP 图片。');
      file.value = '';
      hospitalFile = null;
      syncStart();
      return;
    }
    const url = URL.createObjectURL(selected);
    const image = new Image();
    image.onload = function () {
      if (hospitalPhoto) URL.revokeObjectURL(hospitalPhoto);
      hospitalPhoto = url;
      hospitalFile = selected;
      preview.src = url;
      preview.hidden = false;
      placeholder.hidden = true;
      reportEl.hidden = true;
      syncStart();
    };
    image.onerror = function () {
      URL.revokeObjectURL(url);
      hospitalFile = null;
      showError('图片无法读取，请换一张照片。');
      file.value = '';
      syncStart();
    };
    image.src = url;
  };

  // ── 标签切换 ──
  const tabs = content.querySelectorAll('[data-clinic-tab]');
  tabs.forEach(function (tab) {
    tab.onclick = function () {
      stopHospitalScan();
      progressPanel.hidden = true;
      scanLine.hidden = true;
      start.textContent = '开始检测';
      syncStart();
      tabs.forEach(function (t) { t.classList.toggle('is-current', t === tab); });
      const active = tab.dataset.clinicTab;
      const trendPanel = content.querySelector('.clinic-trend');
      content.querySelector('.clinic-observe').hidden = active !== 'observe';
      content.querySelector('.clinic-records').hidden = active !== 'records';
      trendPanel.hidden = active !== 'trend';
      if (active === 'records') {
        loadRecords(content, { focusRecord });
        focusRecord = undefined;
      }
      if (active === 'trend') {
        window.SkinIsland.trend.render(trendPanel, api, function () {
          if (refreshAuthUI) refreshAuthUI('登录已过期，请重新登录。');
        });
      }
    };
  });

  // ── 真实检测：无进度百分比可拿，所以用不确定态 + 计时 ──
  function detect() {
    if (!api || !api.isLoggedIn()) {
      showError('请先登录再开始检测。');
      return;
    }
    if (!hospitalFile) {
      showError('请先选择一张照片。');
      return;
    }
    showError('');
    stopHospitalScan();
    const run = hospitalRun;

    steps.forEach(function (s, i) { s.classList.toggle('active', i === 1); });
    start.disabled = true;
    start.textContent = '正在分析…';
    progressPanel.hidden = false;
    progressBar.removeAttribute('value');          // 不确定态：真实进度拿不到就不假装
    scanLine.hidden = false;
    reportEl.hidden = true;

    const started = performance.now();
    const tick = function () {
      const sec = ((performance.now() - started) / 1000).toFixed(1);
      statusEl.textContent = '正在上传并分析…已用 ' + sec + ' 秒';
    };
    tick();
    hospitalTimer = setInterval(tick, 200);

    const source = window.matchMedia('(pointer:coarse)').matches ? 'mobile' : 'pc';

    // 不再传 gender：本版本评分不分性别，后端保留该字段只为兼容旧客户端
    api.assess(hospitalFile, { source: source }).then(function (res) {
      if (run !== hospitalRun) return;              // 弹窗已关，丢弃结果
      return api.imageUrl(res.data.id).catch(function () { return ''; }).then(function (imgUrl) {
        if (run !== hospitalRun) return;
        detectReport().render(reportEl, res.data, { imageUrl: imgUrl || hospitalPhoto });
        reportEl.hidden = false;
        steps.forEach(function (s) { s.classList.add('active'); });
        statusEl.textContent = '分析完成';
        scanLine.hidden = true;
        loadRecords(content, { silent: true });
        reportEl.scrollIntoView({
          behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth',
          block: 'nearest'
        });
      });
    }).catch(function (err) {
      if (run !== hospitalRun) return;
      // 401 之后 api.js 已清掉会话，这里必须把登录框还回来
      if (api && !api.isLoggedIn() && refreshAuthUI) {
        refreshAuthUI('登录已过期，请重新登录后再检测。');
      }
      showError(api.friendly(err));
      statusEl.textContent = '分析失败';
      scanLine.hidden = true;
      steps.forEach(function (s, i) { s.classList.toggle('active', i === 0); });
    }).then(function () {
      if (run !== hospitalRun) return;
      clearInterval(hospitalTimer);
      hospitalTimer = null;
      progressPanel.hidden = true;
      // 已登出时不要写成"重新检测"——那时按钮是禁用的，文案会误导
      start.textContent = (api && api.isLoggedIn()) ? '重新检测' : '开始检测';
      syncStart();
    });
  }

  // 令牌失效（后端重启 / 过期 / 改了密码）时唯一的出口：把面板切回登录态。
  // 不做这件事的话，界面会一直停在"已登录"的假象里，用户点检测只会看到
  // "登录已过期"却找不到登录框 —— 这就是"登录了却无法分析"的真实原因。
  refreshAuthUI = function (note) {
    renderLogin(note);
    start.textContent = '开始检测';
    syncStart();
  };

  start.onclick = detect;
  renderLogin();
  syncStart();
  // 已登录但令牌可能已失效：立刻打一次历史列表验证，401 会触发 refreshAuthUI
  districtDialog.querySelector('.district-close').textContent = '返回小岛';
  if (!districtDialog.open) districtDialog.showModal();
  if (initialTab === 'records') {
    content.querySelector('[data-clinic-tab="records"]').click();
  } else if (api && api.isLoggedIn()) {
    loadRecords(content, { silent: true });
  }
}

/**
 * 我的记录：从后端拉真实历史（GET /api/assessments）。
 * 首页的"已有 N 次"读的就是这里更新过的 hospitalRecords。
 */
function loadRecords(content, opts) {
  opts = opts || {};
  const api = detectApi();
  const region = content.querySelector('.clinic-records');
  if (!region || !api || !api.isLoggedIn()) {
    if (region && !opts.silent) {
      region.replaceChildren();
      const p = document.createElement('p');
      p.className = 'detect-empty';
      p.textContent = '登录后可以查看你的检测记录。';
      region.appendChild(p);
    }
    return Promise.resolve();
  }
  return api.history(1, 20).then(function (page) {
    hospitalRecords = page.items || [];
    content.querySelector('.record-count').textContent = String(page.total || 0);
    if (!content.querySelector('.clinic-records').hidden || !opts.silent) {
      renderClinicRecords(content);
      if (opts.focusRecord && !region.hidden) {
        const link = Array.from(region.querySelectorAll('[data-report-record]'))
          .find(item => item.dataset.reportRecord === opts.focusRecord);
        if (link) {
          link.focus({ preventScroll: true });
          link.scrollIntoView({ block: 'nearest' });
        }
      }
    }
    // 首页的计数也跟着更新（交给 skin-home.js 的 updateSkinHome 统一处理）
    root.dispatchEvent(new CustomEvent('skin-record-updated'));
    return page;
  }).catch(function (err) {
    // 打开面板时的那次校验如果 401，说明存着的令牌已失效 → 立刻切回登录态
    if (api && !api.isLoggedIn() && refreshAuthUI) {
      refreshAuthUI('登录已过期，请重新登录。');
    }
    if (!opts.silent) {
      region.replaceChildren();
      const p = document.createElement('p');
      p.className = 'detect-empty';
      p.textContent = api.friendly(err);
      region.appendChild(p);
    }
  });
}

function renderClinicRecords(content) {
  const api = detectApi();
  const region = content.querySelector('.clinic-records');
  region.replaceChildren();

  const title = document.createElement('h2');
  title.textContent = '我的检测记录';
  region.appendChild(title);

  if (!hospitalRecords.length) {
    const empty = document.createElement('p');
    empty.className = 'detect-empty';
    empty.textContent = '还没有记录，先去皮肤观察室做一次检测吧。';
    region.appendChild(empty);
    return;
  }

  hospitalRecords.forEach(function (record, index) {
    const row = document.createElement('div');
    row.className = 'detect-record-row';

    const body = document.createElement('div');
    body.className = 'detect-record-body';
    const label = document.createElement('b');
    label.textContent = '记录 #' + record.id;
    const detail = document.createElement('p');
    const bits = [];
    if (record.create_time) bits.push(record.create_time);
    if (record.algorithm_version) bits.push(record.algorithm_version);
    if (record.frame_count) bits.push(record.frame_count + ' 帧');
    if (record.capture_source) bits.push(record.capture_source);
    detail.textContent = bits.join(' · ');
    body.append(label, detail);
    row.appendChild(body);

    if (api && record.image_path && index < 10) {
      const thumb = document.createElement('div');
      thumb.className = 'detect-record-thumb';
      const img = document.createElement('img');
      img.alt = '记录 #' + record.id + ' 的原图缩略';
      img.loading = 'lazy';
      thumb.appendChild(img);
      row.appendChild(thumb);
      api.imageUrl(record.id).then(function (url) { img.src = url; }).catch(function () {
        thumb.remove();
      });
    }

    const report = document.createElement('a');
    report.className = 'detect-report-open';
    report.href = api.reportUrl(record.id, true);
    report.dataset.reportRecord = String(record.id);
    report.textContent = '打开分析报告';
    body.appendChild(report);
    region.appendChild(row);
  });

  const note = document.createElement('p');
  note.className = 'clinic-file-tip';
  note.textContent = '报告和原图保存在服务端。删除记录时会一并清理原图。';
  region.appendChild(note);
}
