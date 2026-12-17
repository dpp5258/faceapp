// Account data comes from the same signed-in endpoints as the windmill.
function setupMember(api, submit, message) {
  const get = id => document.getElementById(id);
  const date = value => new Date(value).toLocaleString('zh-CN', {hour12:false});
  const options = get('portrait-options');
  for (const [key, name] of Object.entries(SkinIdentity.avatars)) {
    const label = document.createElement('label');
    const input = document.createElement('input');
    input.type = 'radio';
    input.name = 'avatar';
    input.value = key;
    label.innerHTML = SkinIdentity.avatar(key);
    label.prepend(input);
    label.append(name);
    options.append(label);
  }

  let generation = 0, logRequest = 0, group = 'login';
  let card;
  const devices = get('session-list');
  const revoke = get('logout-others');
  const list = get('activity-list');
  const more = get('activity-more');
  const status = get('activity-status');

  function renderHeader() {
    const name = api.getUser()?.username || '我的账号';
    get('member-name').textContent = card?.nickname || name;
    get('member-subtitle').textContent = card ? '登录名 ' + name + '　·　' + new Date(card.create_time).toLocaleDateString('zh-CN') + ' 加入' : '';
    const portrait = get('account-avatar');
    if (card) portrait.innerHTML = SkinIdentity.avatar(card.avatar);
    else portrait.textContent = Array.from(name)[0].toUpperCase();
    get('nickname').placeholder = name;
  }

  function reset() {
    generation++;
    logRequest++;
    card = null;
    group = 'login';
    devices.replaceChildren();
    list.replaceChildren();
    get('member-stats').hidden = true;
    get('member-name').textContent = get('member-subtitle').textContent = '';
    get('account-avatar').replaceChildren();
    get('card-form').querySelector('fieldset').disabled = true;
    get('name-form').querySelector('fieldset').disabled = true;
    revoke.disabled = true;
    for (const form of document.querySelectorAll('#member form')) form.reset();
    for (const detail of document.querySelectorAll('#member details')) detail.open = false;
    for (const line of document.querySelectorAll('#member .message')) line.textContent = '';
  }

  function row(parent, label, info) {
    const line = document.createElement('div');
    line.className = 'account-row';
    const title = document.createElement('span');
    const detail = document.createElement('small');
    title.textContent = label;
    detail.textContent = info;
    line.append(title, detail);
    parent.append(line);
  }

  function sessions(items) {
    devices.replaceChildren();
    for (const item of items) {
      row(devices, item.device + (item.current ? ' · 当前会话' : ''), date(item.since));
    }
    if (!items.length) devices.textContent = '暂时没有登录设备信息。';
    revoke.disabled = !items.some(item => !item.current);
  }

  async function load() {
    const ticket = ++generation;
    devices.textContent = '正在读取会话…';
    message('office-status','');
    revoke.disabled = true;
    try {
      const data = await api.office();
      if (ticket !== generation || data.user.id !== api.getUser()?.id) return;
      card = data.user;
      get('phone').value = card.phone || '';
      get('name-form').querySelector('fieldset').disabled = false;
      renderHeader();
      get('nickname').value = card.nickname;
      get('signature').value = card.signature;
      get('card-form').elements.avatar.value = card.avatar;
      get('card-form').querySelector('fieldset').disabled = false;
      for (const key of ['reports','entries','days']) get('stat-' + key).textContent = data.stats[key];
      get('member-stats').hidden = false;
      sessions(data.devices);
    } catch (error) {
      if (ticket !== generation) return;
      devices.textContent = '暂时无法读取会话。';
      const retry = document.createElement('button');
      retry.className = 'button small';
      retry.textContent = '重新读取';
      retry.onclick = load;
      get('office-status').replaceChildren('暂时无法读取身份卡与会话。 ',retry);
    }
  }

  get('card-form').onsubmit = event => {
    event.preventDefault();
    const form = event.currentTarget;
    const data = {nickname:get('nickname').value.trim(), signature:get('signature').value.trim(),
      avatar:form.elements.avatar.value};
    const ticket = generation;
    submit(form,'card-message',async () => {
      await api.office('/card','PUT',data);
      if (generation !== ticket) return;
      Object.assign(card, data);
      renderHeader();
      message('card-message','已同步到岛民身份卡。',true);
    });
  };

  revoke.onclick = async () => {
    if (!confirm('退出当前会话以外的所有登录？其他设备和独立会话需要重新登录。')) return;
    const ticket = generation;
    revoke.disabled = true;
    try {
      const result = await api.office('/logout-others','POST');
      if (ticket !== generation) return;
      message('session-message','已退出 ' + result.count + ' 个其他会话。',true);
      await refreshSessions();
    } catch (error) {
      if (ticket !== generation) return;
      message('session-message',api.friendly(error));
      revoke.disabled = false;
    }
  };

  async function refreshSessions() {
    const ticket = generation;
    revoke.disabled = true;
    try {
      const data = await api.office();
      if (ticket === generation) sessions(data.devices);
    } catch (error) {
      if (ticket === generation) devices.textContent = '无法更新列表，请刷新后查看。';
    }
  }

  async function activity(next, offset = 0) {
    group = next;
    const request = ++logRequest;
    for (const button of document.querySelectorAll('[data-log]')) {
      button.setAttribute('aria-pressed', String(button.dataset.log === group));
    }
    if (!offset) {
      list.replaceChildren();
      const url = new URL(location.href);
      url.searchParams.set('group',group);
      history.replaceState(history.state,'',url);
      const office = new URL(get('office-link').href);
      office.searchParams.set('group',group);
      get('office-link').href = office;
    }
    status.textContent = '正在读取活动…';
    more.hidden = true;
    try {
      const data = await api.office('/activities?' + new URLSearchParams({group, offset}));
      if (request !== logRequest) return;
      for (const item of data.items) {
        row(list, item.label, [item.device, date(item.time)].filter(Boolean).join(' · '));
      }
      status.textContent = list.children.length ? '' : '还没有这类活动。';
      more.hidden = !data.more;
      more.textContent = '更早的活动';
      more.onclick = () => activity(group,offset + data.items.length);
    } catch (error) {
      if (request !== logRequest) return;
      status.textContent = api.friendly(error);
      more.textContent = '重新读取';
      more.hidden = false;
      more.onclick = () => activity(group,offset);
    }
  }
  for (const button of document.querySelectorAll('[data-log]')) button.onclick = () => activity(button.dataset.log);

  function select(view) {
    const link = get('office-link');
    if (view === 'profile') {
      link.textContent = '在护理木屋查看档案 ↗';
      link.href = '../island.html?care=profile&from=account';
    } else {
      const section = SkinIdentity.section(view);
      link.href = '../island.html?' + new URLSearchParams({office:'1', section, from:'account'});
      link.textContent = ({security:'在风车查看账号安全', activity:'在风车查看活动纪事',
        privacy:'在风车管理照片和账号'})[view] || '在风车查看身份卡';
      link.textContent += ' ↗';
    }
    const params = new URLSearchParams(location.search);
    const matchingOffice = params.get('from') === 'office' && params.get('section') === SkinIdentity.section(view);
    link.hidden = view === 'profile' ? params.get('from') === 'cottage-profile' : matchingOffice;
    if (view === 'activity') activity(SkinIdentity.logGroup(params.get('group')));
  }
  function contactUpdated(user) {
    card.phone = user.phone || '';
    get('new-username').value = user.username;
    get('phone').value = card.phone;
    renderHeader();
  }
  return {load, reset, renderHeader, select, refreshSessions, contactUpdated,
    get phone() { return card?.phone || ''; }};

}
