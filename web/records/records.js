(function () {
  'use strict';
  const api = window.SkinIsland.detectApi;
  const get = id => document.getElementById(id);
  const scores = [['skin_score','综合评分'], ['acne_score','痘痘'], ['pore_score','毛孔'], ['redness_score','泛红'], ['uniform_score','均匀度']];
  const selected = new Set();
  const format = n => Number.isFinite(n) ? n.toFixed(1) : '—';
  const size = 10;
  const source = new URLSearchParams(location.search).get('from');
  let page = 1, requestId = 0, points = [], deleteId;
  let diaryLoaded = false, diaryBefore = null, diaryBusy = false, saving = false, view;
  let planGeneration = 0;

  function node(tag, className, value) {
    const result = document.createElement(tag);
    if (className) result.className = className;
    if (value !== undefined) result.textContent = value;
    return result;
  }
  function reportLink(id) {
    const url = new URL(api.reportUrl(id), location.origin);
    if (source === 'clinic' || source === 'island') url.searchParams.set('from', source);
    return url;
  }
  function showLogin() {
    get('records-content').hidden = true;
    for (const dialog of document.querySelectorAll('dialog[open]')) dialog.close();
    const link = node('a', 'text-link', '登录 / 注册');
    const params = new URLSearchParams({return: view === 'history' ? 'records' : view, from: source || ''});
    const record = new URLSearchParams(location.search).get('record');
    if (view === 'plan' && record) params.set('id',record);
    link.href = '../account/?' + params;
    get('records-status').replaceChildren('登录后查看你的肌肤记录和护理计划。 ', link);
  }
  function updateSelection() {
    get('compare').disabled = selected.size !== 2;
    get('records-list').querySelectorAll('input').forEach(input => {
      input.disabled = selected.size === 2 && !input.checked;
    });
  }
  function thumbnail(record, image) {
    if (!record.image_path) return;
    api.imageUrl(record.id).then(url => { if (image.isConnected) image.src = url; })
      .catch(error => { if (error.status === 401) showLogin(); });
  }
  function renderRecord(record) {
    const row = node('article', 'record-row');
    const choice = node('input');
    choice.type = 'checkbox';
    choice.checked = selected.has(record.id);
    choice.setAttribute('aria-label', '选择 ' + record.create_time + ' 的报告');
    choice.onchange = () => { if (choice.checked) selected.add(record.id); else selected.delete(record.id); updateSelection(); };
    const link = node('a', 'record-main');
    link.href = reportLink(record.id);
    const thumb = node('span', record.image_path ? 'record-thumb' : 'record-thumb no-photo');
    const image = node('img');
    image.alt = '';
    if (record.image_path) thumb.append(image);
    const info = node('span', 'record-info');
    const time = node('time', '', record.create_time?.slice(11,16) || '时间未标注');
    if (record.create_time) time.dateTime = record.create_time.replace(' ', 'T');
    const value = node('span', 'record-score');
    value.append(node('strong', '', format(record.skin_score)));
    if (Number.isFinite(record.skin_score)) value.append(node('small', '', ' / 100'));
    info.append(time, value, node('small', '', record.quality_flag === 'ok' ? '完整报告' : '部分指标缺失'));
    link.append(thumb, info);
    const menu = node('details', 'record-menu');
    const more = node('summary', '', '⋯');
    more.setAttribute('aria-label', '记录操作');
    const remove = node('button', 'button small', '删除记录');
    remove.type = 'button';
    remove.onclick = () => {
      menu.open = false;
      deleteId = record.id;
      const dialog = get('confirm-delete');
      dialog.returnValue = '';
      dialog.showModal();
    };
    menu.append(more, remove);
    row.append(choice, link, menu);
    return {row, image};
  }
  function draw() {
    window.SkinIsland.seriesChart.render(get('trend-chart'), points, get('trend-metric').value);
  }

  const diaryList = get('diary-list');
  const diaryStatus = get('diary-status');
  const diaryEditor = get('diary-editor');
  const daysWithEntries = new Map();
  for (const feeling of SkinCare.CARE_FEELINGS) {
    const label = node('label');
    const input = node('input');
    input.type = 'checkbox'; input.name = 'feeling'; input.value = feeling;
    label.append(input,feeling);
    get('diary-feelings').append(label);
  }
  function careReport(id, view) {
    const url = new URL(api.reportUrl(id), location.origin);
    url.searchParams.set('from', 'records-' + view);
    return url;
  }
  function diaryPhoto(entry, article, info) {
    const linked = entry.image.source === 'assessment';
    const id = entry.image.assessment_id;
    const photo = node('div','diary-photo');
    article.prepend(photo);
    if (linked && !id) {
      photo.textContent = '原照片已移除';
      return;
    }
    const thumb = node('button','','正在读取照片…');
    thumb.type = 'button';
    thumb.disabled = true;
    thumb.setAttribute('aria-label','放大日记照片');
    photo.append(thumb);
    if (linked) {
      const link = node('a','text-link','查看来源报告');
      link.href = careReport(id, 'diary');
      info.append(link);
    }
    const load = linked ? api.imageUrl(id) : api.careImageUrl(entry.id);
    load.then(url => {
      if (!article.isConnected || !api.isLoggedIn()) return;
      const image = node('img');
      image.alt = linked ? '关联检测照片' : '日记照片';
      image.src = url;
      thumb.replaceChildren(image);
      thumb.disabled = false;
      thumb.onclick = () => {
        const zoom = get('diary-zoom');
        zoom.querySelector('img').src = url;
        zoom.showModal();
      };
    }).catch(error => {
      if (error.status === 401) showLogin();
      else thumb.textContent = '照片暂不可用';
    });
  }
  function diaryEntry(entry) {
    const date = SkinCare.entryDay(entry);
    if (!daysWithEntries.has(date)) {
      const group = node('section','diary-date');
      const heading = node('header');
      heading.append(node('h3','',date));
      const reports = node('a','text-link','查看当天检测');
      reports.href = './?date=' + encodeURIComponent(date);
      heading.append(reports);
      group.append(heading);
      daysWithEntries.set(date,group);
      diaryList.append(group);
    }
    const article = node('article');
    const stamp = node('time','',new Date(entry.created_at).toTimeString().slice(0,5));
    stamp.dateTime = entry.created_at;
    const info = node('div','diary-info');
    article.append(info);
    const caption = entry.image?.source === 'assessment' ? '检测照片' : '照片日记';
    info.append(stamp, node('strong','',entry.feelings.join('、') || (entry.image ? caption : '护理随笔')));
    if (entry.note) info.append(node('p','',entry.note));
    if (entry.image) diaryPhoto(entry, article, info);
    daysWithEntries.get(date).append(article);
  }
  async function loadDiary(before = null) {
    if (diaryBusy) return;
    diaryBusy = true;
    get('open-diary').disabled = true;
    get('diary-more').disabled = true;
    diaryStatus.textContent = '正在读取日记…';
    try {
      const data = await api.careOverview(20,before);
      diaryBefore = data.next_before;
      diaryLoaded = true;
      if (before === null) { diaryList.replaceChildren(); daysWithEntries.clear(); }
      for (const entry of data.entries) diaryEntry(entry);
      diaryStatus.textContent = '';
      if (!diaryList.childElementCount) {
        const empty = node('div','history-empty');
        empty.append(node('strong','','还没有护理日记'),node('p','','记录一次日常护理，以后可以按日期回看当天的检测。'));
        diaryList.append(empty);
      }
      get('diary-more').hidden = diaryBefore == null;
    } catch (error) {
      if (error.status === 401) { showLogin(); return; }
      diaryStatus.textContent = api.friendly(error);
      const retry = node('button','button small','重新读取');
      retry.onclick = () => loadDiary(before);
      diaryStatus.append(' ',retry);
    } finally { diaryBusy = false; get('open-diary').disabled = false; get('diary-more').disabled = false; }
  }
  function showPlan(params) {
    const generation = ++planGeneration;
    const active = () => generation === planGeneration && view === 'plan';
    const id = Number(params.get('record'));
    const record = Number.isSafeInteger(id) && id > 0 ? id : null;
    const body = get('plan-body');
    renderCarePlan(body, get('plan-status'), api, active, record, showLogin, careReport);
    body.querySelector('.care-add').open = true;
    body.querySelectorAll('.care-plan-layout > section,.care-add,.care-plan-history').forEach(el => el.classList.add('surface'));
    body.querySelector('.skin-save').classList.add('button','primary');
    body.querySelectorAll('select,textarea').forEach(el => el.classList.add('field'));
  }
  const views = ['history','diary','plan'];
  function route() {
    const params = new URLSearchParams(location.search);
    view = views.includes(params.get('view')) ? params.get('view') : 'history';
    for (const name of views) {
      get('show-' + name).setAttribute('aria-pressed', String(view === name));
      get(name + '-panel').hidden = view !== name;
    }
    get('time-filter').hidden = view !== 'history';
    const cottage = get('cottage-link');
    cottage.hidden = view === 'history' || (view === 'diary' && source === 'care') || (view === 'plan' && source === 'plan');
    if (!cottage.hidden) {
      const target = new URLSearchParams({care:view,from:'records'});
      if (view === 'plan' && params.has('record')) target.set('record', params.get('record'));
      cottage.href = '../island.html?' + target;
      cottage.textContent = view === 'diary' ? '在护理木屋查看日记 ↗' : '在护理木屋查看计划 ↗';
    }
    if (!api.isLoggedIn()) { showLogin(); return; }
    if (view === 'diary' && !diaryLoaded) loadDiary();
    if (view === 'plan') showPlan(params);
    if (view === 'history') load(1);
  }
  function setView(next) {
    if (view === next) return;
    const url = new URL(location.href);
    url.searchParams.delete('date');
    url.searchParams.delete('record');
    if (next !== 'history') url.searchParams.set('view',next);
    else url.searchParams.delete('view');
    history.pushState(null,'',url);
    route();
  }
  for (const name of views) get('show-' + name).onclick = () => setView(name);
  window.addEventListener('popstate', route);
  window.addEventListener('faceapp-session-change', () => { if (!api.isLoggedIn()) showLogin(); });
  get('open-diary').onclick = () => { get('diary-message').textContent = ''; diaryEditor.showModal(); };
  get('cancel-diary').onclick = () => { if (!saving) diaryEditor.close(); };
  diaryEditor.addEventListener('cancel', event => { if (saving) event.preventDefault(); });
  get('diary-more').onclick = () => loadDiary(diaryBefore);
  async function saveDiary(button, write, saved) {
    if (saving) return;
    saving = true;
    button.disabled = get('diary-form').querySelector('fieldset').disabled = true;
    const status = get('diary-message');
    status.textContent = '正在保存…';
    try { await write(); await saved(); }
    catch (error) { status.textContent = api.friendly(error); }
    finally {
      saving = false;
      button.disabled = get('diary-form').querySelector('fieldset').disabled = false;
    }
  }
  setupDiaryEditor(get('diary-form'), get('diary-message'), api, api.isLoggedIn, saveDiary, () => {
    get('diary-form').reset();
    diaryEditor.close();
    diaryLoaded = false;
    return loadDiary();
  });
  diaryEditor.querySelectorAll('.care-more').forEach(el => el.classList.add('button','small'));
  diaryEditor.querySelector('select').classList.add('field');
  async function load(next) {
    const current = ++requestId;
    const days = get('days').value;
    const note = get('history-note');
    note.textContent = '正在读取检测记录…';
    get('trend-note').textContent = '正在读取趋势…';
    get('previous').disabled = get('next').disabled = true;
    const date = new URLSearchParams(location.search).get('date');
    const [history, trend] = await Promise.allSettled([api.history(next,size,days,date), api.trend(null,days)]);
    if (current !== requestId) return;
    if (!api.isLoggedIn()) { showLogin(); return; }
    if (history.status === 'fulfilled') {
      const {items,total} = history.value;
      if (!items.length && next > 1) { load(next - 1); return; }
      page = next;
      const list = get('records-list');
      list.replaceChildren();
      const groups = new Map();
      for (const item of items) {
        const day = item.create_time?.slice(0, 10) || '日期未标注';
        if (!groups.has(day)) {
          const section = node('section', 'record-day');
          const heading = node('h3', 'record-date', day);
          const cards = node('div', 'record-day-items');
          section.append(heading, cards);
          list.append(section);
          groups.set(day, cards);
        }
        const { row, image } = renderRecord(item);
        groups.get(day).append(row);
        thumbnail(item, image);
      }
      note.textContent = date ? date + (items.length ? ' · 当天的检测报告' : ' · 当天没有检测报告。') : items.length ? '可选择两条记录进行对比。' : '';
      if (date) {
        const clear = node('a','text-link',' 查看全部日期');
        clear.href = './';
        note.append(clear);
      }
      if (!items.length) {
        const empty = node('div','history-empty');
        empty.append(node('strong','','这个时段没有检测报告'),node('p','','检测完成后，报告会保存到肌肤记录中。'));
        list.append(empty);
      }
      const pages = Math.max(1,Math.ceil(total/size));
      get('pagination').hidden = pages < 2;
      get('page-number').textContent = page + ' / ' + pages;
      get('previous').disabled = page <= 1;
      get('next').disabled = page >= pages;
    } else note.textContent = api.friendly(history.reason);
    updateSelection();
    points = trend.status === 'fulfilled' && trend.value.status === 'ok' ? trend.value.points : [];
    get('trend-note').textContent = trend.status === 'rejected' ? '暂时无法读取趋势。' :
      points.length ? '仅使用拍摄与分析条件相同的记录。' : '再积累几次相近拍摄条件下的检测，即可查看趋势。';
    draw();
  }
  function compare() {
    if (selected.size !== 2) return;
    const [first, second] = selected;
    const params = new URLSearchParams({first, second});
    if (source === 'clinic' || source === 'island') params.set('from', source);
    location.assign('../compare/?' + params);
  }
  get('confirm-delete').onclose = async event => {
    if (event.currentTarget.returnValue !== 'delete') return;
    const id = deleteId;
    try {
      await api.removeAssessment(id);
      selected.delete(id);
      const picker = diaryEditor.querySelector('[name=assessment]');
      if (picker.value === String(id)) diaryEditor.querySelector('[data-clear-photo]').click();
      Array.from(picker.options).find(option => option.value === String(id))?.remove();
      diaryLoaded = false;
      load(page);
    }
    catch (error) { get('history-note').textContent = api.friendly(error); }
  };
  get('compare').onclick = compare;
  get('days').onchange = () => { selected.clear(); load(1); };
  get('previous').onclick = () => load(page - 1);
  get('next').onclick = () => load(page + 1);
  get('trend-metric').onchange = draw;
  for (const [key,label] of scores) get('trend-metric').add(new Option(label,key));
  if (api.isLoggedIn()) get('records-content').hidden = false;
  route();
})();
