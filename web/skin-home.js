const {SKIN_TYPES, SKIN_CONCERNS, CARE_FEELINGS, careDay, entryDay, careStart, careEntriesThrough, careSummary, careDelta, careComparison, careWeek} = SkinCare;

let careSnapshot = null;
let careLoad = 0;

function updateSkinHome() {
  const set = (key, value) => {
    const node = root.querySelector('[data-skin-value="' + key + '"]');
    if (node) node.textContent = value;
  };
  const profile = careSnapshot?.profile;
  const latest = careSnapshot?.entries[0];
  const today = latest && new Date(latest.created_at).toDateString() === new Date().toDateString();
  set('type', profile?.type || '未填写');
  set('concerns', profile?.concerns.join('、') || '待选择');
  const count = careSnapshot?.reports ?? hospitalRecords.length;
  set('last', count ? '已有 ' + count + ' 次检测记录' : '暂无检测记录');
  set('diary', careSnapshot ? careSnapshot.count + ' 条' : '—');
  set('today', today ? (latest.feelings.join('、') || '已记录') : '今天还没有记录');
}

async function refreshSkinHome() {
  if (!root.querySelector('[data-skin-value]')) return;
  const api = detectApi();
  const load = ++careLoad;
  careSnapshot = null;
  updateSkinHome();
  if (!api?.isLoggedIn()) return;
  try {
    const [data, history] = await Promise.all([api.careOverview(1), api.history(1,1).catch(() => null)]);
    if (history) data.reports = history.total;
    if (load === careLoad) {
      careSnapshot = data;
      updateSkinHome();
    }
  } catch {
    // Opening either form will display the specific load error.
  }
}

function careChecks(name, options) {
  return options.map(value =>
    `<label><input type="checkbox" name="${name}" value="${value}">${value}</label>`
  ).join('');
}

function openCareCottage(initialTab = 'home', sourceRecord = null) {
  const api = detectApi();
  stopHospitalScan();
  districtDialog.classList.remove('hospital-mode', 'in-clinic');
  districtDialog.classList.add('skin-form-mode');
  districtDialog.setAttribute('aria-label', CARE_COTTAGE_NAME);
  districtDialog.querySelector('.district-close').textContent = '×';
  const content = districtDialog.querySelector('.district-content');
  content.innerHTML = `<section class="care-cottage">
    ${cottageHeader()}
    <nav class="care-tabs" aria-label="肌肤护理功能">
      ${[['home','木屋日常'],['profile','肌肤档案'],['diary','护理日记'],['plan','本周护理计划']]
        .map(([id, title]) => `<button type="button" data-care-tab="${id}">${careIcon(id)}${title}</button>`).join('')}
      <a data-pro-care></a>
    </nav>
    <p class="care-status" data-care-status role="status"></p>
    <div data-care-body></div>
  </section>`;
  if (!districtDialog.open) districtDialog.showModal();

  const shell = content.firstElementChild;
  const body = shell.querySelector('[data-care-body]');
  const status = shell.querySelector('[data-care-status]');
  const tabs = [...shell.querySelectorAll('[data-care-tab]')];
  const isOpen = () => shell.isConnected && districtDialog.open;
  let renderVersion = 0;

  async function choose(tab, feedback = '', compose = false) {
    districtDialog.scrollTop = 0;
    shell.querySelector('[data-welcome]').textContent = cottageGreeting(api);
    const expired = () => { if (active()) choose(tab, '登录已过期，请重新登录。', compose); };
    const link = shell.querySelector('[data-pro-care]');
    const origin = new URLSearchParams(location.search).get('from');
    const returning = (origin === 'records' && ['diary','plan'].includes(initialTab)) ||
      (origin === 'account' && initialTab === 'profile');
    const view = returning ? initialTab : tab;
    link.hidden = view === 'home';
    const target = new URLSearchParams({view});
    if (!returning) target.set('from', {profile:'cottage-profile',diary:'care',plan:'plan'}[view] || 'island');
    if (view === 'plan' && sourceRecord) target.set('record',sourceRecord);
    link.href = (view === 'profile' ? './account/?' : './records/?') + target;
    link.textContent = returning ? '← 返回专业版' : '专业版查看 ↗';
    const version = ++renderVersion;
    const active = () => isOpen() && version === renderVersion;
    for (const button of tabs) button.setAttribute('aria-pressed', String(button.dataset.careTab === tab));
    body.replaceChildren();
    status.textContent = '';

    if (!api?.isLoggedIn()) {
      status.textContent = feedback;
      body.innerHTML = `<div class="care-welcome"><section>
        <h3>把每天的护理写进手账</h3>
        <p>在这里回看检测变化，收好照片，安排一周的护理。</p>
        <ul><li>${careIcon('profile')}从医院同步你的检测报告</li>
        <li>${careIcon('diary')}记录今天的感受和照片</li>
        <li>${careIcon('plan')}把报告中的建议加入计划</li></ul>
        </section><form class="care-login"><h3>用小岛医院账号登录</h3>
        <label class="skin-field">用户名<input name="username" required autocomplete="username"></label>
        <label class="skin-field">密码<input name="password" type="password" required autocomplete="current-password"></label>
        <button class="skin-save" type="submit">登录</button>
      </form></div>`;
      const form = body.querySelector('form');
      form.addEventListener('submit', async event => {
        event.preventDefault();
        const button = form.querySelector('button');
        button.disabled = true;
        status.textContent = '正在登录…';
        try {
          await api.login(form.elements.username.value.trim(), form.elements.password.value);
          if (active()) choose(tab, '', compose);
        } catch (error) {
          if (active()) status.textContent = api.friendly(error);
        } finally {
          button.disabled = false;
        }
      });
      return;
    }

    if (tab === 'plan') {
      renderCarePlan(body, status, api, active, sourceRecord, expired);
      return;
    }

    status.textContent = '正在读取账号数据…';
    let data;
    try {
      data = await api.careOverview(tab === 'home' ? 3 : 50);
      if (tab === 'profile') await careEntriesThrough(data, api, active, careStart(30));
    } catch (error) {
      if (!active()) return;
      if (!api.isLoggedIn()) expired();
      else {
        status.textContent = api.friendly(error);
        const retry = document.createElement('button');
        retry.type = 'button';
        retry.textContent = '重新读取';
        retry.addEventListener('click', () => choose(tab, '', compose));
        body.append(retry);
      }
      return;
    }
    if (!active()) return;
    status.textContent = feedback;

    async function save(button, write, afterSave) {
      button.disabled = true;
      status.textContent = '正在保存…';
      try {
        await write();
        if (active()) {
          refreshSkinHome();
          afterSave();
        }
      } catch (error) {
        if (!active()) return;
        status.textContent = api.isLoggedIn() ? api.friendly(error) : '登录已过期，请重新登录。';
        if (!api.isLoggedIn()) {
          const login = document.createElement('button');
          login.type = 'button';
          login.textContent = '重新登录';
          login.addEventListener('click', () => choose(tab));
          status.append(' ', login);
        }
      } finally {
        button.disabled = false;
      }
    }

    if (tab === 'home') {
      renderCareHome(body, data, api, active, choose, expired);
      return;
    }

    if (tab === 'profile') {
      body.innerHTML = `<div class="care-identity"><span aria-hidden="true"></span><div><h3></h3><small></small><small data-care-first></small></div>
        <button type="button" class="care-more">编辑自述</button></div>
      <div class="care-archive">
        <div><section data-care-latest aria-label="最近一次检测"></section>
          <section class="care-observation"><h3>近 30 天的日记</h3><p></p></section></div>
        <section data-care-trend aria-label="可比较的检测趋势"></section>
        <section class="care-timeline">
          <h3>检测时间线</h3><div data-care-timeline></div>
          <button class="care-more" data-more-reports type="button" hidden>查看更早的检测</button>
        </section>
      </div>
      <details class="care-profile-extra"><summary>我的补充</summary><form>
        <p class="skin-form-description">自述肤质和关注方向来自你的填写。</p>
        <label class="skin-field">自述肤质<select name="type">${SKIN_TYPES.map(type => `<option>${type}</option>`).join('')}</select></label>
        <fieldset class="skin-form-checks"><legend>关注方向</legend>${careChecks('concern', SKIN_CONCERNS)}</fieldset>
        <button class="skin-save" type="submit">保存档案</button>
      </form></details>`;
      const identity = body.querySelector('.care-identity');
      const username = api.getUser()?.username || '岛民';
      identity.querySelector('span').textContent = Array.from(username)[0];
      identity.querySelector('h3').textContent = username + '的肌肤档案';
      const describe = profile => {
        identity.querySelector('small').textContent = '自述肤质 · ' + profile.type +
          '　关注 · ' + (profile.concerns.join('、') || '未选择') + '　累计日记 ' + data.count + ' 篇';
      };
      describe(data.profile);
      const details = body.querySelector('.care-profile-extra');
      identity.after(details);
      identity.querySelector('button').onclick = () => {
        details.open = !details.open;
        if (details.open) details.querySelector('select').focus();
      };
      body.querySelector('.care-observation p').textContent = careSummary(data.entries);
      renderCareArchive(body, api, active, expired);
      const form = body.querySelector('form');
      form.elements.type.value = data.profile.type;
      for (const input of form.querySelectorAll('[name="concern"]')) input.checked = data.profile.concerns.includes(input.value);
      form.addEventListener('submit', event => {
        event.preventDefault();
        const concerns = [...form.querySelectorAll('[name="concern"]:checked')].map(input => input.value);
        const profile = {type: form.elements.type.value, concerns};
        save(form.querySelector('[type=submit]'), () => api.saveSkinProfile(profile),
          () => {
            describe(profile);
            details.open = false;
            status.textContent = '档案已保存。';
          });
      });
      return;
    }

    renderDiary(body, status, data, api, active, save, () => choose('diary', '日记已保存。'), compose);
  }

  tabs.forEach(button => button.addEventListener('click', () => button.getAttribute('aria-pressed') !== 'true' && choose(button.dataset.careTab)));
  choose(initialTab);
}

function renderCareArchive(body, api, active, onExpired) {
  const metrics = [['skin_score', '综合分'], ['acne_score', '痘痘'], ['pore_score', '毛孔'],
    ['redness_score', '泛红'], ['uniform_score', '均匀度']];
  const reportApi = { ...api, reportUrl: id => api.summaryUrl(id, 'care') };
  const latest = body.querySelector('[data-care-latest]');
  const timeline = body.querySelector('[data-care-timeline]');
  const more = body.querySelector('[data-more-reports]');
  let page = 0;

  latest.innerHTML = '<h3>最近一次检测</h3><p>正在读取检测记录…</p>';
  window.SkinIsland.trend.render(body.querySelector('[data-care-trend]'), reportApi, onExpired, {cottage:true});

  async function firstRecord(result) {
    let first = result.items.at(-1);
    if (result.total > result.items.length) {
      try {
        first = (await api.history(result.total, 1)).items[0];
      } catch (error) {
        if (active() && !api.isLoggedIn()) onExpired();
        return;
      }
    }
    if (first && active()) body.querySelector('[data-care-first]').textContent = '　首次检测 · ' + first.create_time.slice(0,10);
  }

  function reportLink(record, label) {
    const link = document.createElement('a');
    link.href = reportApi.reportUrl(record.id);
    link.textContent = label;
    return link;
  }

  async function load() {
    more.disabled = true;
    try {
      const result = await api.history(page + 1, 10);
      if (!active()) return;
      if (page === 0) {
        const record = result.items[0];
        const line = latest.querySelector('p');
        line.textContent = record ? record.create_time : '完成一次皮肤检测后，报告会显示在这里。';
        if (record) {
          firstRecord(result);
          const scores = document.createElement('dl');
          scores.className = 'care-latest-scores';
          for (const [key, label] of metrics) {
            const cell = document.createElement('div');
            const term = document.createElement('dt');
            const score = document.createElement('dd');
            term.textContent = label;
            score.textContent = Number.isFinite(record[key]) ? record[key].toFixed(1) : '—';
            cell.append(term, score);
            scores.append(cell);
          }
          const delta = document.createElement('span');
          delta.className = 'care-delta';
          latest.append(scores, delta, reportLink(record, '打开最近的报告'));
          careComparison(api, record, delta, active, onExpired);
        }
      }
      for (const record of result.items) {
        const entry = document.createElement('p');
        const score = Number.isFinite(record.skin_score) ? ' · 综合分 ' + record.skin_score.toFixed(1) : '';
        entry.append(reportLink(record, record.create_time + score));
        timeline.append(entry);
      }
      if (!result.total) timeline.textContent = '暂无检测记录。';
      page = result.page;
      more.hidden = page * result.size >= result.total;
      more.textContent = '查看更早的检测';
    } catch (error) {
      if (!active()) return;
      if (!api.isLoggedIn()) onExpired();
      else {
        if (page === 0) latest.querySelector('p').textContent = api.friendly(error);
        more.hidden = false;
        more.textContent = '重新读取检测记录';
      }
    } finally {
      more.disabled = false;
    }
  }
  more.addEventListener('click', load);
  load();
}

function renderDiary(body, status, data, api, active, save, saved, compose) {
  body.innerHTML = `<div class="care-diary-layout">
    <aside data-calendar></aside>
    <div><header class="care-row"><h3 data-diary-heading>护理手账</h3>
      <button type="button" class="skin-save" data-write>${careIcon('diary')}写今天的日记</button></header>
    <form hidden>
      <fieldset class="skin-form-checks care-feelings"><legend>今天的感受</legend>
        ${CARE_FEELINGS.map(value => `<label><input type="checkbox" name="feeling" value="${value}">${careFeeling(value)}${value}</label>`).join('')}
      </fieldset>
      <label class="skin-field">护理备注<textarea name="note" rows="3" maxlength="500" placeholder="例如，晚间护理后，两颊感觉怎么样？"></textarea></label>
      <div data-photo-controls></div>
      <button class="skin-save" type="submit">保存日记</button>
    </form>
    <section class="skin-diary-list" aria-label="历史日记">
      <div data-care-entries></div>
      <button class="care-more" data-diary-more type="button" hidden>查看更多</button>
    </section></div>
  </div>`;
  const form = body.querySelector('form');
  const write = body.querySelector('[data-write]');
  const setOpen = open => {
    form.hidden = !open;
    write.setAttribute('aria-expanded', String(open));
    write.innerHTML = open ? '收起编辑' : careIcon('diary') + '写今天的日记';
    if (open) form.elements.note.focus({preventScroll:true});
  };
  write.onclick = () => setOpen(form.hidden);
  setOpen(compose);
  setupCareCalendar(body, data, api, active, status);
  setupDiaryEditor(form, status, api, active, save, saved, careIcon);
}

function setupSkinHome() {
  function bindPanel(selector, label, key) {
    const toggle = root.querySelector(selector);
    const panel = root.querySelector('#' + toggle.getAttribute('aria-controls'));
    function expand(open) {
      panel.hidden = !open;
      const action = (open ? '收起' : '展开') + label;
      toggle.title = action;
      toggle.setAttribute('aria-label', action);
      toggle.setAttribute('aria-expanded', String(open));
      if (selector === '.summary-toggle') toggle.textContent = open ? '−' : '+';
    }
    let open = true;
    try { open = localStorage.getItem(key) !== 'collapsed'; } catch {}
    expand(open);
    toggle.onclick = () => {
      expand(panel.hidden);
      try { localStorage.setItem(key, panel.hidden ? 'collapsed' : 'expanded'); } catch {}
    };
  }
  bindPanel('.summary-toggle', '肌肤状态', 'faceapp.summary');
  bindPanel('.shortcuts-toggle', '快捷栏', 'faceapp.shortcuts');
  const shortcuts = [
    ['scan', () => { openClinicInterior(); openHospital(); }],
    ['profile', () => openCareCottage('profile')],
    ['diary', () => openCareCottage('diary')],
    ['observe', openClinicInterior],
    ['records', () => {
      openClinicInterior();
      openHospital({initialTab: 'records'});
      districtDialog.querySelector('.district-close').textContent = '返回诊室';
    }],
  ];
  for (const [action, handler] of shortcuts) {
    for (const button of root.querySelectorAll('[data-skin-action="' + action + '"]')) {
      button.onclick = () => {
        lastDistrictButton = button;
        handler();
      };
    }
  }
  root.addEventListener('skin-record-updated', refreshSkinHome);
  window.addEventListener('faceapp-session-change', () => {
    hospitalRecords = [];
    refreshSkinHome();
  });
  districtDialog.addEventListener('close', () => districtDialog.classList.remove('skin-form-mode'));
  refreshSkinHome();
  const params = new URLSearchParams(location.search);
  const legacy = params.get('feature') || params.get('open');
  if (legacy === 'detect' || legacy === 'records') {
    location.replace('./' + legacy + '/?from=island');
    return;
  }
  const entry = params.get('care');
  if (entry === 'home' || entry === 'profile' || entry === 'plan' || entry === 'diary') {
    lastDistrictButton = root.querySelector('.district-marker.care');
    const id = Number(params.get('record'));
    openCareCottage(entry, entry === 'plan' && Number.isSafeInteger(id) && id > 0 ? id : null);
  }
}
