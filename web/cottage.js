// Included alongside skin-home.js by enhance.py. The window follows the island's data-climate.
function careIcon(name) {
  const paths = {
    home: 'M2 11 12 3l10 8M5 9v12h14V9m-10 12v-7h6v7M16 6V3h3v5',
    profile: 'M4 20V6a2 2 0 0 1 2-2h14v16H6a2 2 0 0 1 0-4h14M8 4v12m4-8h5m-5 4h3',
    diary: 'M14 5H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-9M9 15l1-4 9-9 3 3-9 9-4 1Zm8-11 3 3',
    plan: 'M4 5h16v16H4zM8 3v4m8-4v4M4 10h16m-11 5 2 2 4-4',
    leaf: 'M4 20 15 9M6 18C0 4 16 6 21 3c-1 6-1 21-15 15Z',
    move: 'M3 12a9 9 0 1 0 18 0 9 9 0 1 0-18 0M8 9h1m6 0h1m-8 5q4 5 8 0',
    photo: 'M3 4h18v16H3zM3 16l5-5 4 4 4-3 5 5M14 8h1',
    chart: 'M3 3v18h18M6 15l5-6 4 3 6-8',
  };
  return `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[name]}"/></svg>`;
}

function careFeeling(label) {
  const faces = {
    '无明显不适': ['#bddfb7','M7 14q5 6 10 0'],
    '干燥': ['#f3cd8f','M8 16q4-4 8 0M11 2l-2 3 3 1-2 2'],
    '紧绷': ['#decfee','M8 16h8M5 7l3 1m8 0 3-1'],
    '出油': ['#aadbd6','M8 15q4 2 7 0M17 6l2-4 2 4a2 2 0 0 1-4 0'],
    '泛红': ['#ffbaa9','M9 15h6M4 13h3m10 0h3'],
  };
  const [fill,mouth] = faces[label] || faces['无明显不适'];
  return `<svg width="23" height="23" viewBox="0 0 24 24" aria-hidden="true">
    <circle cx="12" cy="12" r="11" fill="${fill}"/>
    <path d="M8 10v1m8-1v1${mouth}" fill="none" stroke="#464b40" stroke-width="1.6" stroke-linecap="round"/></svg>`;
}

function cottageHeader() {
  const date = new Intl.DateTimeFormat('zh-CN', {month:'long', day:'numeric', weekday:'long'}).format(new Date()).replace('星期',' · 星期');
  return `<header class="cabin-window"><!-- cabin panorama -->
    <div><span>${careIcon('leaf')} ${date}</span><h2>${CARE_COTTAGE_NAME}</h2><p data-welcome></p></div>
    </header>`;
}

function cottageGreeting(api) {
  if (!api?.isLoggedIn()) return '推开窗，留一点时间给自己。';
  const hour = new Date().getHours();
  const hello = hour < 6 ? '夜深了' : hour < 12 ? '上午好' : hour < 18 ? '下午好' : '晚上好';
  return hello + '，' + (api.getUser()?.username || '岛民') + '。';
}

function careDay(date) {
  return [date.getFullYear(), date.getMonth() + 1, date.getDate()].map(v => String(v).padStart(2,'0')).join('-');
}

function careStart(days) {
  const start = new Date();
  start.setDate(start.getDate() - days + 1);
  return careDay(start);
}

function entryDay(entry) {
  return careDay(new Date(entry.created_at));
}

// Diary pagination is by id, newest first. Fetch through the whole boundary day.
async function careEntriesThrough(data, api, active, firstDay) {
  while (active() && data.next_before != null && entryDay(data.entries.at(-1)) >= firstDay) {
    const page = await api.careOverview(50, data.next_before);
    if (!active()) return;
    data.entries.push(...page.entries);
    data.next_before = page.next_before;
  }
}

function careSummary(entries) {
  const start = careStart(30);
  const recent = entries.filter(entry => entryDay(entry) >= start);
  if (!recent.length) return '最近还没有记录。写下今天的感受，慢慢积累自己的观察。';
  const counts = new Map();
  for (const entry of recent) {
    for (const feeling of entry.feelings) counts.set(feeling, (counts.get(feeling) || 0) + 1);
  }
  const top = [...counts].sort((a,b) => b[1] - a[1]).slice(0, 3);
  const days = new Set(recent.map(entryDay)).size;
  return `你在 ${days} 天里写下了 ${recent.length} 篇日记。` +
    (top.length ? '你记录的感受有' + top.map(([label,n]) => `「${label}」${n} 次`).join('、') + '。' : '');
}

// Only compare the latest assessment when it belongs to the backend's comparable series.
function careDelta(record, points) {
  if (points.length < 2 || points.at(-1).id !== record.id ||
      !Number.isFinite(record.skin_score) || !Number.isFinite(points.at(-2).skin_score)) return '暂时没有可对比的同条件记录';
  const previous = points.at(-2);
  const diff = Number((record.skin_score - previous.skin_score).toFixed(1));
  const date = previous.create_time.slice(5,10).replace('-', '/');
  return `较 ${date} 同条件检测` + (diff ? ` ${diff > 0 ? '+' : ''}${diff.toFixed(1)} 分` : '持平');
}

async function careComparison(api, record, target, active, expired) {
  try {
    const report = await api.trend();
    if (active()) target.textContent = careDelta(record, report.points);
  } catch (error) {
    if (!active()) return;
    if (!api.isLoggedIn()) expired();
    else target.textContent = api.friendly(error);
  }
}

function careMemory(entry, api, active, compact = false) {
  const item = document.createElement('article');
  const exercise = /^面部操（.+） · \d+ 个动作/.test(entry.note);
  item.className = 'care-memory' + (exercise ? ' care-movement' : '');
  const portrait = entry.feelings[0] && !entry.image && !exercise
    ? careFeeling(entry.feelings[0]) : careIcon(exercise ? 'move' : entry.image ? 'photo' : 'leaf');
  item.innerHTML = `<div class="care-print">${portrait}</div>
    <div><time></time><strong></strong><p></p></div>`;
  const date = item.querySelector('time');
  date.dateTime = entry.created_at;
  date.textContent = new Intl.DateTimeFormat('zh-CN', {dateStyle:'medium',timeStyle:'short'}).format(new Date(entry.created_at));
  item.querySelector('strong').textContent = entry.feelings.join(' · ') || (exercise ? '面部操跟练' : entry.image ? '照片日记' : '护理随笔');
  item.querySelector('p').textContent = entry.note;
  if (entry.image) {
    const id = entry.image.assessment_id;
    const linked = entry.image.source === 'assessment';
    const print = item.firstElementChild;
    if (linked && !id) {
      print.textContent = '原照片已移除';
    } else {
      const image = new Image();
      image.alt = linked ? '关联检测照片' : '日记照片';
      const load = linked ? api.imageUrl(id) : api.careImageUrl(entry.id);
      load.then(url => {
        if (!active() || !item.isConnected) return;
        image.src = url;
        print.replaceChildren(image);
        print.classList.add('has-photo');
        if (!compact) {
          const zoom = document.createElement('button');
          zoom.type = 'button';
          zoom.setAttribute('aria-label','放大或收起照片');
          zoom.onclick = () => item.classList.toggle('is-enlarged');
          zoom.append(image);
          print.append(zoom);
        }
      }).catch(() => { print.textContent = '图片暂不可用'; });
      if (linked && !compact) {
        const link = document.createElement('a');
        link.href = api.reportUrl(id, 'care');
        link.textContent = '打开原报告';
        item.lastElementChild.append(link);
      }
    }
  }
  return item;
}

function renderCareHome(body, data, api, active, choose, expired) {
  const week = careWeek();
  const today = data.entries.length && entryDay(data.entries[0]) === careDay(new Date());
  body.innerHTML = `<div class="care-daily">
    <section class="care-checklist">
      <header class="care-row"><h3>${careIcon('plan')}本周护理</h3><button data-go="plan">查看计划 ›</button></header>
      <div data-week-preview>正在读取计划…</div>
    </section>
    <section class="care-recent">
      <header class="care-row"><h3>${careIcon('chart')}肌肤近况</h3><button data-go="profile">完整档案 ›</button></header>
      <div data-recent>正在读取检测…</div>
    </section>
    </div>
    <section class="care-memories"><header class="care-row"><h3>${careIcon('diary')}护理手账</h3>
      <button data-go="diary">全部日记 ›</button></header>
      <div class="care-strips"></div>
      <div class="care-today"><span>${today ? '今天已留下记录' : '今天的肌肤感觉怎么样？'}</span>
      <button class="skin-save" data-compose>${careIcon('diary')}${today ? '再记一篇' : '写今天的日记'}</button></div>
    </section>`;
  body.querySelectorAll('[data-go]').forEach(button => button.onclick = () => choose(button.dataset.go));
  body.querySelector('[data-compose]').onclick = () => choose('diary', '', true);
  const strip = body.querySelector('.care-strips');
  strip.append(...data.entries.map(entry => careMemory(entry, api, active, true)));
  if (!data.entries.length) strip.hidden = true;
  function failed(container, error) {
    if (!active()) return;
    if (!api.isLoggedIn()) expired();
    else container.textContent = api.friendly(error);
  }

  const preview = body.querySelector('[data-week-preview]');
  api.weeklyCarePlan(week.key).then(({items}) => {
    if (!active()) return;
    const pending = items.filter(item => !item.completed);
    const done = items.length - pending.length;
    preview.innerHTML = `<div class="care-week-label"><span>${week.label}</span>
      <strong>${items.length ? done + ' / ' + items.length + ' 已完成' : '待制定'}</strong></div>
      <progress ${items.length ? '' : 'hidden'} value="${done}" max="${items.length || 1}" aria-label="本周护理进度"></progress>`;
    if (!pending.length) {
      const msg = document.createElement('p');
      msg.textContent = done ? '本周的护理事项都完成了。' : '从一件小事开始，比如记录今晚的护理感受。';
      preview.append(msg);
      if (!items.length) {
        const add = document.createElement('button');
        add.className = 'care-more';
        add.textContent = '＋ 制定本周计划';
        add.onclick = () => {
          choose('plan');
          const addForm = body.querySelector('.care-add');
          if (addForm) {
            addForm.open = true;
            addForm.querySelector('[name=task]').focus();
          }
        };
        preview.append(add);
      }
    }
    for (const task of pending.slice(0, 2)) {
      const label = document.createElement('label');
      label.className = 'care-plan-check';
      label.innerHTML = '<input type="checkbox"><span></span>';
      label.lastElementChild.textContent = task.text;
      const check = label.firstElementChild;
      check.onchange = async () => {
        check.disabled = true;
        try {
          await api.updateCareTask(task.id, {completed:true,note:task.note});
          if (active()) choose('home');
        } catch (error) {
          check.checked = false;
          check.disabled = false;
          if (active()) failed(body.parentElement.querySelector('[data-care-status]'), error);
        }
      };
      preview.append(label);
    }
  }).catch(error => failed(preview,error));

  const recent = body.querySelector('[data-recent]');
  api.history(1, 1).then(async result => {
    if (!active()) return;
    const record = result.items[0];
    if (!record) {
      recent.innerHTML = '<p>还没有检测报告。去小岛医院完成首次检测，就能在这里回看分数和变化。</p>';
      return;
    }
    recent.innerHTML = `<div><small></small><div class="care-number"></div><span class="care-delta"></span></div>
      <div class="care-spark"></div>`;
    recent.querySelector('small').textContent = '综合分 · ' + record.create_time.slice(0,10);
    recent.querySelector('.care-number').textContent = Number.isFinite(record.skin_score) ? record.skin_score.toFixed(1) : '—';
    const delta = recent.querySelector('.care-delta');
    let report;
    try {
      report = await api.trend();
    } catch (error) {
      failed(delta, error);
      return;
    }
    if (!active()) return;
    const points = report.points;
    delta.textContent = careDelta(record, points);
    if (report.status === 'ok' && points.at(-1).id === record.id) {
      const last = points.slice(-7);
      const values = last.map((p,i) => [6 + i * 160/(last.length-1), 94 - p.skin_score * .88]);
      const plot = recent.querySelector('.care-spark');
      plot.innerHTML = `<svg viewBox="0 0 172 100" aria-hidden="true">
        <path d="M4 6H168M4 50H168M4 94H168" stroke="#cbd9cc" stroke-dasharray="4 4"/>
        <polyline stroke="#38806b" stroke-width="3" fill="none" points="${values.map(pair => pair.join(',')).join(' ')}"/>
        ${values.map(([x,y]) => `<circle cx="${x}" cy="${y}" r="4" fill="#38806b" stroke="white"/>`).join('')}</svg>
        <small>最近 ${last.length} 次可比检测</small>`;
    }
  }).catch(error => failed(recent,error));
}

function setupCareCalendar(body, data, api, active, status) {
  const calendar = body.querySelector('[data-calendar]');
  const list = body.querySelector('[data-care-entries]');
  const more = body.querySelector('[data-diary-more]');
  const heading = body.querySelector('[data-diary-heading]');
  let month = new Date();
  month.setDate(1);
  let selected = '';
  let limit = 6;
  calendar.innerHTML = `<header class="care-row"><button type="button" aria-label="上个月">‹</button>
    <h3></h3><button type="button" aria-label="下个月">›</button></header>
    <div class="care-days"></div><p></p><button class="care-more" type="button" data-reset>回到本月</button>`;
  const [prev,next,reset] = calendar.querySelectorAll('button');
  const grid = calendar.querySelector('.care-days');
  const now = careDay(new Date());

  function render() {
    const prefix = careDay(month).slice(0,7);
    const entries = data.entries.filter(entry => entryDay(entry).startsWith(prefix));
    const days = new Set(entries.map(entryDay));
    calendar.querySelector('h3').textContent = month.toLocaleDateString('zh-CN',{year:'numeric',month:'long'});
    calendar.querySelector('p').textContent = `本月记录 ${days.size} 天，共 ${entries.length} 篇`;
    grid.replaceChildren();
    for (const day of '一二三四五六日') {
      const tag = document.createElement('small');
      tag.textContent = day;
      grid.append(tag);
    }
    const offset = (month.getDay() + 6) % 7;
    for (let i=0; i<offset; i++) grid.append(document.createElement('span'));
    const last = new Date(month.getFullYear(),month.getMonth()+1,0).getDate();
    for (let i=1; i<=last; i++) {
      const date = prefix + '-' + String(i).padStart(2,'0');
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = i;
      button.classList.toggle('has-entry',days.has(date));
      button.setAttribute('aria-label', date + (days.has(date) ? ' 有日记' : ''));
      button.setAttribute('aria-pressed', String(selected === date));
      if (now === date) button.setAttribute('aria-current', 'date');
      button.disabled = date > now;
      button.onclick = () => {
        selected = selected === date ? '' : date;
        limit = 6;
        render();
        grid.querySelectorAll('button')[i-1].focus({preventScroll:true});
      };
      grid.append(button);
    }
    heading.textContent = selected ? selected.slice(5).replace('-', ' 月 ') + ' 日' : '本月日记';
    const visible = selected ? entries.filter(entry => entryDay(entry) === selected) : entries;
    list.replaceChildren(...visible.slice(0,limit).map(entry => careMemory(entry, api, active)));
    if (!visible.length) list.textContent = selected ? '这一天没有留下日记。' : '这个月还没有日记。';
    more.hidden = visible.length <= limit;
    next.disabled = prefix === now.slice(0,7);
    reset.hidden = next.disabled && !selected;
  }
  async function show(target) {
    prev.disabled = next.disabled = reset.disabled = true;
    try {
      await careEntriesThrough(data, api, active, careDay(target));
      if (!active()) return;
      month = target;
      selected = '';
      limit = 6;
      render();
    } catch (error) {
      if (!active()) return;
      status.textContent = api.friendly(error);
      next.disabled = careDay(month).slice(0,7) === now.slice(0,7);
      reset.hidden = false;
    } finally {
      prev.disabled = reset.disabled = false;
    }
  }
  prev.onclick = () => show(new Date(month.getFullYear(),month.getMonth()-1,1));
  next.onclick = () => show(new Date(month.getFullYear(),month.getMonth()+1,1));
  reset.onclick = () => show(new Date(now.slice(0,7) + '-01T00:00:00'));
  more.onclick = () => { limit += 6; render(); };
  show(month);
}
