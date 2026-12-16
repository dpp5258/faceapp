(function () {
  'use strict';
  const get = id => document.getElementById(id);
  const view = new URLSearchParams(location.search).get('view') === 'profile' ? 'profile' : 'diary';
  document.body.dataset.page = view;
  const api = window.SkinIsland.detectApi;
  const status = get('care-status');
  const list = get('care-list');
  let page = 1;
  if (view === 'profile') {
    get('care-title').textContent = '肌肤档案';
    get('care-description').textContent = '保留你的自述肤质和日常关注方向。';
    document.title = '肌肤档案 · 肌肤小岛';
  }
  function options(id, items) {
    for (const option of items) {
      const label = document.createElement('label');
      const input = document.createElement('input');
      input.type = 'checkbox';
      input.value = option;
      label.append(input, option);
      get(id).append(label);
    }
  }
  options('concerns', ['干燥紧绷','出油','泛红','痘痘印记','毛孔纹理']);
  options('feelings', ['无明显不适','干燥','紧绷','出油','泛红']);
  const selected = id => Array.from(get(id).querySelectorAll(':checked'), item => item.value);
  function showLogin() {
    const link = document.createElement('a');
    link.className = 'text-link';
    link.href = '../account/?return=' + view;
    link.textContent = '登录 / 注册';
    status.replaceChildren('登录后可在账号中保存和查看内容。 ', link);
  }
  function entry(item) {
    const article = document.createElement('article');
    const date = document.createElement('time');
    date.textContent = item.created_at;
    article.append(date);
    if (item.feelings.length) {
      const feeling = document.createElement('p');
      feeling.textContent = item.feelings.join('、');
      article.append(feeling);
    }
    if (item.note) {
      const note = document.createElement('p');
      note.textContent = item.note;
      article.append(note);
    }
    return article;
  }
  async function load(next, append = false) {
    const more = get('care-more');
    more.disabled = true;
    try {
      const data = await api.care(next);
      page = next;
      if (!append) {
        get('skin-type').value = data.profile.skin_type;
        get('concerns').querySelectorAll('input').forEach(item => item.checked = data.profile.concerns.includes(item.value));
        list.replaceChildren();
      }
      list.append(...data.entries.map(entry));
      if (!list.childElementCount) {
        const empty = document.createElement('p');
        empty.textContent = '还没有护理日记。';
        list.append(empty);
      }
      more.hidden = !data.has_more;
      get(view + '-panel').hidden = false;
      status.textContent = '';
    } catch (error) {
      if (error.status === 401) { get(view + '-panel').hidden = true; showLogin(); }
      else status.textContent = api.friendly(error);
    } finally { more.disabled = false; }
  }
  async function save(event, action) {
    event.preventDefault();
    const fields = event.currentTarget.querySelector('fieldset');
    fields.disabled = true;
    status.textContent = '正在保存…';
    try { await action(); status.textContent = '已保存。'; }
    catch (error) {
      if (error.status === 401) { get(view + '-panel').hidden = true; showLogin(); }
      else status.textContent = api.friendly(error);
    } finally { fields.disabled = false; }
  }
  get('care-more').onclick = () => load(page + 1, true);
  get('profile-form').onsubmit = event => save(event, () => api.saveSkin({skin_type:get('skin-type').value, concerns:selected('concerns')}));
  get('diary-form').onsubmit = event => save(event, async () => {
    const note = get('care-note').value.trim();
    const feelings = selected('feelings');
    if (!note && !feelings.length) throw new Error('请填写备注或选择一种感受。');
    const item = await api.addCareEntry({note, feelings});
    if (!list.querySelector('article')) list.replaceChildren();
    list.prepend(entry(item));
    get('diary-form').reset();
    if (page === 1 && list.children.length > 20) {
      list.lastElementChild.remove();
      get('care-more').hidden = false;
    } else if (page > 1) await load(1);
  });
  if (api.isLoggedIn()) { status.textContent = '正在加载…'; load(1); } else showLogin();
})();
