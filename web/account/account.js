(function () {
  'use strict';
  const api = window.SkinIsland.detectApi;
  const get = (id) => document.getElementById(id);
  let mode = 'login';
  let busy = false;
  const params = new URLSearchParams(location.search);
  const destination = params.get('return');
  const reportId = params.get('id');
  const settingButtons = Array.from(document.querySelectorAll('[data-setting]'));
  let loadedSkinFor;
  for (const concern of ['干燥紧绷','出油','泛红','痘痘印记','毛孔纹理']) {
    const label = document.createElement('label');
    const input = document.createElement('input');
    input.type = 'checkbox'; input.value = concern;
    label.append(input,concern);
    get('profile-concerns').append(label);
  }

  async function openSetting(requested) {
    const view = ['account','profile','security','privacy'].includes(requested) ? requested : 'account';
    for (const button of settingButtons) button.setAttribute('aria-pressed', String(button.dataset.setting === view));
    for (const panel of document.querySelectorAll('[data-setting-panel]')) panel.hidden = panel.dataset.settingPanel !== view;
    const user = api.getUser()?.id;
    if (view !== 'profile' || !user || loadedSkinFor === user) return;
    const form = get('skin-profile');
    form.querySelector('fieldset').disabled = true;
    message('profile-message','正在读取肌肤档案…',true);
    try {
      const {profile} = await api.care(1,1);
      if (api.getUser()?.id !== user) return;
      get('skin-type').value = profile.skin_type;
      get('profile-concerns').querySelectorAll('input').forEach(input => input.checked = profile.concerns.includes(input.value));
      loadedSkinFor = user;
      message('profile-message','',true);
    } catch (error) {
      if (error.status === 401) showAuth('login','登录已过期，请重新登录。');
      else message('profile-message',api.friendly(error));
    } finally { form.querySelector('fieldset').disabled = false; }
  }
  for (const button of settingButtons) button.onclick = () => {
    const url = new URL(location.href);
    url.searchParams.set('view',button.dataset.setting);
    history.pushState(null,'',url);
    openSetting(button.dataset.setting);
  };
  window.addEventListener('popstate', () => openSetting(new URLSearchParams(location.search).get('view')));

  function message(id, text, ok = false) {
    get(id).textContent = text;
    get(id).dataset.ok = String(ok);
  }

  function showMember(note = '') {
    document.body.classList.remove('account-signed-out');
    window.dispatchEvent(new Event('account-changed'));
    get('loading').hidden = true;
    get('auth').hidden = true;
    get('member').hidden = false;
    get('member-name').textContent = (api.getUser() || {}).username || '我的账号';
    get('account-avatar').textContent = Array.from(get('member-name').textContent)[0].toUpperCase();
    get('new-username').value = (api.getUser() || {}).username || '';
    get('password-username').value = (api.getUser() || {}).username || '';
    message('member-message', note, true);
    openSetting(new URLSearchParams(location.search).get('view'));
  }

  function showAuth(next = 'login', note = '') {
    document.body.classList.add('account-signed-out');
    loadedSkinFor = undefined;
    mode = next;
    window.dispatchEvent(new Event('account-changed'));
    get('loading').hidden = true;
    get('member').hidden = true;
    get('auth').hidden = false;
    const registering = mode === 'register';
    get('auth-form').reset();
    get('login-tab').setAttribute('aria-pressed', String(!registering));
    get('register-tab').setAttribute('aria-pressed', String(registering));
    get('auth-title').textContent = registering ? '创建账号' : '登录 SkinScope';
    get('auth-description').textContent = registering ? '注册后自动登录，开始积累你的检测记录。' : '使用已注册的用户名和密码登录。';
    get('username').maxLength = registering ? 6 : 32;
    get('username-hint').textContent = registering ? '用户名 1–6 个字符；密码 6–20 位。' : '请输入你的账号名。';
    get('password').minLength = registering ? 6 : 1;
    get('password').maxLength = registering ? 20 : 64;
    get('password').autocomplete = registering ? 'new-password' : 'current-password';
    get('confirm-field').hidden = !registering;
    get('confirm').required = registering;
    get('auth-submit').textContent = registering ? '注册并登录' : '登录';
    get('switch-mode').textContent = registering ? '已有账号？返回登录' : '没有账号？注册一个';
    message('auth-message', note);
  }

  async function submit(form, messageId, action) {
    if (busy) return;
    busy = true;
    form.querySelector('fieldset').disabled = true;
    ['login-tab', 'register-tab', 'switch-mode', 'logout'].forEach(id => get(id).disabled = true);
    message(messageId, '正在处理…', true);
    try { await action(); }
    catch (err) {
      if (!api.isLoggedIn() && messageId !== 'auth-message') showAuth('login', api.friendly(err));
      else message(messageId, api.friendly(err));
    } finally {
      busy = false;
      form.querySelector('fieldset').disabled = false;
      ['login-tab', 'register-tab', 'switch-mode', 'logout'].forEach(id => get(id).disabled = false);
    }
  }

  get('login-tab').onclick = () => showAuth('login');
  get('register-tab').onclick = () => showAuth('register');
  get('switch-mode').onclick = () => showAuth(mode === 'login' ? 'register' : 'login');
  get('auth-form').onsubmit = (event) => {
    event.preventDefault();
    const username = get('username').value.trim();
    const password = get('password').value;
    if (!username) { message('auth-message', '请输入用户名。'); return; }
    if (mode === 'register' && password !== get('confirm').value) {
      message('auth-message', '两次输入的密码不一致。'); return;
    }
    submit(event.currentTarget, 'auth-message', async () => {
      const registering = mode === 'register';
      await api[registering ? 'register' : 'login'](username, password);
      get('auth-form').reset();
      // 返回地址只接受固定页面，避免账号入口被用作任意跳转。
      const source = params.get('from');
      const from = source === 'clinic' || source === 'island' ? '?from=' + source : '';
      if (destination === 'detect' || destination === 'records') {
        location.assign('../' + destination + '/' + from);
      } else if (destination === 'diary' || destination === 'profile') {
        location.assign((destination === 'diary' ? '../records/?view=' : '../account/?view=') + destination);
      } else if (destination === 'report' && /^\d+$/.test(reportId || '')) {
        const tab = params.get('tab');
        const hash = ['overview', 'acne', 'redness', 'texture', 'quality', 'care'].includes(tab) ? '#' + tab : '';
        location.assign('../report/?id=' + reportId + (from ? '&' + from.slice(1) : '') + hash);
      } else showMember(registering ? 'SkinScope 账号已创建。' : '登录成功。');
    });
  };
  get('skin-profile').onsubmit = event => {
    event.preventDefault();
    const form = event.currentTarget;
    submit(form,'profile-message',async () => {
      const concerns = Array.from(get('profile-concerns').querySelectorAll(':checked'), input => input.value);
      await api.saveSkin({skin_type:get('skin-type').value,concerns});
      message('profile-message','已保存肌肤档案。',true);
    });
  };
  get('name-form').onsubmit = (event) => {
    event.preventDefault();
    const username = get('new-username').value.trim();
    if (username.length < 2 || username.length > 20) { message('name-message', '新用户名需要 2–20 个字符。'); return; }
    submit(event.currentTarget, 'name-message', async () => {
      await api.updateUsername(username);
      showMember();
      message('name-message', '用户名已保存。下次请用新用户名登录。', true);
    });
  };
  get('password-form').onsubmit = (event) => {
    event.preventDefault();
    if (get('new-password').value !== get('new-confirm').value) {
      message('password-message', '两次输入的新密码不一致。'); return;
    }
    submit(event.currentTarget, 'password-message', async () => {
      const result = await api.changePassword(get('old-password').value, get('new-password').value);
      get('password-form').reset();
      message('password-message', result.message, true);
    });
  };
  get('logout').onclick = async () => {
    if (busy) return;
    get('logout').disabled = true;
    await api.logout();
    get('password-form').reset();
    get('name-form').reset();
    get('logout').disabled = false;
    showAuth('login', '已退出登录。检测记录仍保存在账号中。');
  };
  get('export-data').onclick = async (event) => {
    const button = event.currentTarget;
    button.disabled = true;
    message('export-message', '正在导出…', true);
    try {
      const data = await api.exportData();
      const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], {type:'application/json'}));
      const download = document.createElement('a');
      download.href = url;
      download.download = 'skin-isle-data.json';
      download.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      message('export-message', '个人数据已导出。照片文件不包含在此导出中。', true);
    } catch (error) {
      if (error.status === 401) showAuth('login', '登录已过期，请重新登录。');
      else message('export-message', api.friendly(error));
    } finally { button.disabled = false; }
  };
  if (api.isLoggedIn()) {
    api.profile().then(() => showMember()).catch(err => {
      if (!api.isLoggedIn()) showAuth('login', '登录已过期，请重新登录。');
      else { showMember(); message('member-message', api.friendly(err)); }
    });
  } else showAuth();
})();
