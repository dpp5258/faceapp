const SKIN_TYPES = ['未填写', '不确定', '干性', '油性', '混合性', '中性'];
const SKIN_CONCERNS = ['干燥紧绷', '出油', '泛红', '痘痘印记', '毛孔纹理'];
const CARE_FEELINGS = ['无明显不适', '干燥', '紧绷', '出油', '泛红'];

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

function careWeek() {
  const monday = new Date();
  monday.setDate(monday.getDate() - (monday.getDay() + 6) % 7);
  return { key: careDay(monday), label: careWeekLabel(monday) };
}

function careWeekLabel(monday, showYear = false) {
  const sunday = new Date(monday);
  sunday.setDate(sunday.getDate() + 6);
  const format = new Intl.DateTimeFormat('zh-CN', { month: 'long', day: 'numeric' });
  const year = showYear ? monday.getFullYear() + '年' : '';
  const endYear = sunday.getFullYear() !== monday.getFullYear() ? sunday.getFullYear() + '年' : '';
  return year + format.format(monday) + ' 至 ' + endYear + format.format(sunday);
}

function renderCarePlan(body, status, api, active, sourceRecord, onExpired) {
  const week = careWeek();
  body.innerHTML = `<div class="care-plan">
    <div data-plan-current>
    <header class="care-plan-heading"><h3>本周护理计划</h3><p data-plan-period></p>
      <button type="button" class="care-more" data-plan-history>查看往周</button>
    </header>
    <div class="care-plan-layout">
      <section><h4 data-plan-count>本周事项</h4><progress aria-label="本周护理进度" max="1" value="0"></progress>
        <div data-plan-items></div></section>
      <details class="care-add" ${sourceRecord ? 'open' : ''}><summary>＋ 添加护理事项</summary>
      <form class="care-plan-create">
        <label class="skin-field" data-plan-source hidden>从本次报告选一条建议
          <select name="suggestion"><option value="">自己填写</option></select>
        </label>
        <p class="skin-form-description" data-plan-source-note hidden></p>
        <label class="skin-field">护理事项<textarea name="task" rows="3" maxlength="200" required
          placeholder="例如：晚间护理后记录脸颊的感受"></textarea></label>
        <button type="submit" class="skin-save" disabled>添加到本周</button>
      </form></details>
    </div>
    </div>
    <section class="care-plan-history" data-plan-past hidden>
      <header class="care-plan-heading"><h3>往周护理计划</h3>
        <button type="button" class="care-more" data-plan-back>返回本周</button>
      </header>
      <label class="skin-field" data-plan-week-field hidden>选择一周<select data-plan-past-week></select></label>
      <div data-plan-history-items></div>
    </section>
  </div>`;
  body.querySelector('[data-plan-period]').textContent = week.label;
  const form = body.querySelector('.care-plan-create');
  const taskInput = form.elements.task;
  const suggestion = form.elements.suggestion;
  const submit = form.querySelector('button');
  const list = body.querySelector('[data-plan-items]');
  const count = body.querySelector('[data-plan-count]');
  const tasks = new Map();
  let retry = null;

  function reportError(error) {
    if (!active()) return;
    if (!api.isLoggedIn()) onExpired();
    else status.textContent = api.friendly(error);
  }

  function updateCount() {
    const done = [...tasks.values()].filter(task => task.completed).length;
    count.textContent = tasks.size ? '本周事项 · ' + done + '/' + tasks.size + ' 已完成' : '本周事项';
    const progress = body.querySelector('progress');
    progress.hidden = !tasks.size;
    progress.max = tasks.size || 1;
    progress.value = done;
    if (!tasks.size) list.textContent = '这周还没有护理事项。';
  }

  function addRow(task) {
    if (tasks.has(task.id)) return;
    if (!tasks.size) list.replaceChildren();
    tasks.set(task.id, task);
    const editor = document.createElement('form');
    editor.className = 'care-plan-item';
    editor.innerHTML = `<fieldset>
      <label class="care-plan-check"><input type="checkbox" name="completed"><span></span></label>
      <details><summary></summary><label class="skin-field">执行备注<input name="note" maxlength="300" placeholder="例如：已完成，感觉还好"></label>
      <button class="care-more" type="submit">保存备注</button></details>
    </fieldset>`;
    const completed = editor.elements.completed;
    const note = editor.elements.note;
    completed.checked = task.completed;
    const summary = editor.querySelector('summary');
    note.value = task.note;
    summary.textContent = task.note || '添加备注';
    editor.querySelector('.care-plan-check span').textContent = task.text;
    editor.classList.toggle('is-completed', task.completed);
    if (task.assessment_id) {
      const sourceLink = document.createElement('a');
      sourceLink.textContent = '查看来源报告';
      sourceLink.href = api.reportUrl(task.assessment_id, 'plan');
      editor.append(sourceLink);
    }
    list.append(editor);

    async function persist() {
      const fields = editor.querySelector('fieldset');
      fields.disabled = true;
      try {
        const updated = await api.updateCareTask(task.id, {completed: completed.checked, note: note.value.trim()});
        if (!active()) return;
        tasks.set(task.id, updated);
        summary.textContent = updated.note || '添加备注';
        editor.querySelector('details').open = false;
        editor.classList.toggle('is-completed', updated.completed);
        status.textContent = '护理事项已更新。';
        updateCount();
      } catch (error) {
        completed.checked = tasks.get(task.id).completed;
        reportError(error);
      } finally {
        fields.disabled = false;
      }
    }
    completed.addEventListener('change', persist);
    editor.addEventListener('submit', event => {
      event.preventDefault();
      persist();
    });
  }

  setupPlanHistory(body, status, api, active, week.key, reportError, task => {
    addRow(task);
    updateCount();
  });

  status.textContent = '正在读取本周计划…';
  api.weeklyCarePlan(week.key).then(plan => {
    if (!active()) return;
    plan.items.forEach(addRow);
    updateCount();
    submit.disabled = false;
    status.textContent = '';
  }).catch(reportError);

  if (sourceRecord) {
    const hint = body.querySelector('[data-plan-source-note]');
    hint.hidden = false;
    hint.textContent = '正在读取报告建议…';
    api.assessment(sourceRecord).then(report => {
      if (!active()) return;
      const lines = (report.suggestion || '').slice(0, 3000).split(/\r?\n/)
        .map(line => line.trim()).filter(line => line && !line.startsWith('#'))
        .map(line => line.replace(/^(?:[-*•]\s+|\d+[.)、]\s*)/, '').replace(/\*\*/g, '').trim());
      const options = [...new Set(lines.filter(Boolean))].slice(0, 8);
      for (const [index, text] of options.entries()) {
        const shortened = text.slice(0, 200);
        const item = new Option(shortened, String(index + 1));
        item.dataset.task = shortened;
        suggestion.add(item);
      }
      body.querySelector('[data-plan-source]').hidden = !options.length;
      hint.textContent = options.length ? '选中的建议会填入下方，可以先改成你愿意执行的事项。' : '这条报告暂无可选建议，可以自己填写事项。';
    }).catch(error => {
      if (active()) hint.textContent = api.friendly(error);
    });
    suggestion.addEventListener('change', () => {
      if (suggestion.value) taskInput.value = suggestion.selectedOptions[0].dataset.task;
    });
  }

  form.addEventListener('submit', async event => {
    event.preventDefault();
    const text = taskInput.value.trim();
    if (!text) {
      status.textContent = '请先填写护理事项。';
      return;
    }
    const assessmentId = suggestion.value ? sourceRecord : null;
    const key = JSON.stringify([text, assessmentId]);
    if (retry?.key !== key) retry = {key, id: api.uuid()};
    submit.disabled = true;
    try {
      const task = await api.addCareTask({week_start: week.key, text, request_id: retry.id, assessment_id: assessmentId});
      if (!active()) return;
      addRow(task);
      updateCount();
      form.reset();
      form.closest('details').open = false;
      retry = null;
      status.textContent = '已添加到本周护理计划。';
    } catch (error) {
      reportError(error);
    } finally {
      submit.disabled = false;
    }
  });
}

function setupPlanHistory(body, status, api, active, currentWeek, reportError, onCopied) {
  const current = body.querySelector('[data-plan-current]');
  const past = body.querySelector('[data-plan-past]');
  const show = body.querySelector('[data-plan-history]');
  const back = body.querySelector('[data-plan-back]');
  const weekSelect = body.querySelector('[data-plan-past-week]');
  const field = body.querySelector('[data-plan-week-field]');
  const list = body.querySelector('[data-plan-history-items]');
  const copied = new Set();
  let generation = 0;

  function render(entries) {
    list.replaceChildren();
    if (!entries.length) list.textContent = '这一周没有护理事项。';
    for (const task of entries) {
      const item = document.createElement('article');
      item.className = 'care-history-item';
      const title = document.createElement('h4');
      title.textContent = task.text;
      const detail = document.createElement('p');
      detail.textContent = (task.completed ? '已完成' : '未完成') + (task.note ? ' · ' + task.note : '');
      const actions = document.createElement('div');
      actions.className = 'care-history-actions';
      if (task.assessment_id) {
        const report = document.createElement('a');
        report.textContent = '查看来源报告';
        report.href = api.reportUrl(task.assessment_id, 'plan');
        actions.append(report);
      }
      const copy = document.createElement('button');
      copy.type = 'button';
      copy.className = 'care-more';
      copy.disabled = copied.has(task.id);
      copy.textContent = copy.disabled ? '已复制到本周' : '复制到本周';
      copy.addEventListener('click', async () => {
        copy.disabled = true;
        try {
          const result = await api.copyCareTask(task.id, currentWeek);
          if (!active()) return;
          copied.add(task.id);
          onCopied(result.task);
          copy.textContent = '已复制到本周';
          status.textContent = result.created ? '已复制到本周，往周的记录和备注已保留。' : '这项已在本周计划里。';
        } catch (error) {
          copy.disabled = false;
          reportError(error);
        }
      });
      actions.append(copy);
      item.append(title, detail, actions);
      list.append(item);
    }
  }

  async function loadWeek() {
    const request = ++generation;
    list.textContent = '正在读取往周计划…';
    status.textContent = '';
    try {
      const result = await api.weeklyCarePlan(weekSelect.value);
      if (active() && request === generation) render(result.items);
    } catch (error) {
      if (active() && request === generation) {
        list.textContent = '';
        reportError(error);
      }
    }
  }

  show.addEventListener('click', async () => {
    const request = ++generation;
    current.hidden = true;
    past.hidden = false;
    back.focus();
    field.hidden = true;
    status.textContent = '';
    list.textContent = '正在读取往周计划…';
    try {
      const result = await api.pastCareWeeks(currentWeek);
      if (!active() || request !== generation) return;
      if (!result.weeks.length) {
        list.textContent = '还没有往周的护理计划。';
        return;
      }
      weekSelect.replaceChildren(...result.weeks.map(week => new Option(careWeekLabel(new Date(week + 'T00:00:00'), true), week)));
      field.hidden = false;
      loadWeek();
    } catch (error) {
      if (active() && request === generation) {
        list.textContent = '';
        reportError(error);
      }
    }
  });
  back.addEventListener('click', () => {
    generation++;
    past.hidden = true;
    current.hidden = false;
    status.textContent = '';
    show.focus();
  });
  weekSelect.addEventListener('change', loadWeek);
}

function renderCareArchive(body, api, active, onExpired) {
  const metrics = [['skin_score', '综合分'], ['acne_score', '痘痘'], ['pore_score', '毛孔'],
    ['redness_score', '泛红'], ['uniform_score', '均匀度']];
  const reportApi = { ...api, reportUrl: id => api.reportUrl(id, 'care') };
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
      <label class="skin-field">护理备注<textarea name="note" rows="3" maxlength="300" placeholder="例如，晚间护理后，两颊感觉怎么样？"></textarea></label>
      <fieldset class="care-photo-picker">
        <legend>日记图片</legend>
        <div class="care-photo-tools"><button type="button" class="care-more" data-local-photo>${careIcon('photo')}从电脑选择</button>
          <input type="file" name="photo" accept="image/jpeg,image/png" hidden>
          <button class="care-more" data-pick-record type="button">${careIcon('profile')}从检测记录选图</button></div>
        <p class="skin-session-note">每条日记可加一张图。本地图片支持 JPG、PNG，最大 8 MB。</p>
        <label class="skin-field" data-record-select hidden>检测照片<select name="assessment"><option value="">选择一条记录</option></select></label>
        <img class="care-diary-photo" data-photo-preview alt="选中的日记图片" hidden>
        <button class="care-more" data-clear-photo type="button" hidden>取消图片</button>
      </fieldset>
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
  let draft = null;
  const photo = form.elements.photo;
  form.querySelector('[data-local-photo]').onclick = () => photo.click();
  const assessment = form.elements.assessment;
  const preview = form.querySelector('[data-photo-preview]');
  const picker = form.querySelector('[data-pick-record]');
  const clear = form.querySelector('[data-clear-photo]');
  let reportPage = 0;
  let selection = 0;

  function resetPreview() {
    preview.hidden = true;
    preview.removeAttribute('src');
    clear.hidden = !photo.files.length && !assessment.value;
    return ++selection;
  }

  picker.addEventListener('click', async () => {
    picker.disabled = true;
    try {
      const records = await api.history(reportPage + 1, 20);
      if (!active()) return;
      for (const record of records.items.filter(item => item.image_path)) {
        assessment.add(new Option(record.create_time + ' · 记录 #' + record.id, record.id));
      }
      reportPage = records.page;
      const hasMore = reportPage * records.size < records.total;
      picker.textContent = '查看更多检测照片';
      picker.hidden = !hasMore;
      form.querySelector('[data-record-select]').hidden = assessment.options.length < 2;
      if (assessment.options.length < 2 && !hasMore) status.textContent = '你的检测记录中暂无照片。';
    } catch (error) {
      if (active()) status.textContent = api.friendly(error);
    } finally {
      picker.disabled = false;
    }
  });
  photo.addEventListener('change', () => {
    if (!photo.files.length) return;
    assessment.value = '';
    const current = resetPreview();
    const file = photo.files[0];
    if (file.size > 8 * 1024 * 1024) {
      photo.value = '';
      resetPreview();
      status.textContent = '请选择 8 MB 以内的图片。';
      return;
    }
    status.textContent = '';
    const reader = new FileReader();
    reader.onload = () => {
      if (!active() || current !== selection) return;
      preview.src = reader.result;
      preview.hidden = false;
    };
    reader.readAsDataURL(file);
  });
  assessment.addEventListener('change', async () => {
    photo.value = '';
    const current = resetPreview();
    if (!assessment.value) return;
    try {
      const image = await api.imageUrl(assessment.value);
      if (!active() || current !== selection) return;
      preview.src = image;
      preview.hidden = false;
      status.textContent = '';
    } catch {
      if (!active() || current !== selection) return;
      assessment.value = '';
      resetPreview();
      status.textContent = '这条检测记录的照片不可用，请换一张。';
    }
  });
  clear.addEventListener('click', () => {
    photo.value = '';
    assessment.value = '';
    resetPreview();
  });

  form.addEventListener('submit', event => {
    event.preventDefault();
    const feelings = [...form.querySelectorAll('[name="feeling"]:checked')].map(input => input.value);
    const note = form.elements.note.value.trim();
    const file = photo.files[0];
    const assessmentId = assessment.value ? Number(assessment.value) : null;
    if (!feelings.length && !note && !file && !assessmentId) {
      status.textContent = '请选择感受、填写备注或添加图片。';
      return;
    }
    const key = JSON.stringify([feelings, note, selection]);
    if (draft?.key !== key) draft = {key, requestId: api.uuid()};
    save(form.querySelector('[type=submit]'),
      () => api.addCottageEntry({feelings, note, assessment_id: assessmentId, request_id: draft.requestId}, file), saved);
  });
}

function setupSkinHome() {
  const shortcuts = [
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
