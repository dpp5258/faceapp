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
    const params = new URLSearchParams({return: 'records'});
    if (source) params.set('from', source);
    link.href = '../account/?' + params;
    get('records-status').replaceChildren('登录后查看你的肌肤记录。 ', link);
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
  window.addEventListener('faceapp-session-change', () => { if (!api.isLoggedIn()) showLogin(); });
  if (api.isLoggedIn()) {
    get('records-content').hidden = false;
    load(1);
  } else showLogin();
})();
