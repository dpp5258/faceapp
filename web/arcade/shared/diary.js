// Only the explicit save action sends the text of one finished camera round.
export function offerDiary(container, rates, seconds, difficulty) {
  const api = window.SkinIsland?.detectApi;
  if (!api) return;
  const count = rates.filter(r => r >= 1).length;
  const duration = seconds < 60 ? `${seconds} 秒` : `${Math.floor(seconds / 60)} 分 ${seconds % 60} 秒`;
  const note = `面部操（${difficulty}） · ${rates.length} 个动作中有 ${count} 个保持到位，用时 ${duration}。`;
  const entry = { note, request_id: api.uuid() };
  container.hidden = false;
  container.innerHTML = `<p></p>
    <form hidden>
      <input aria-label="用户名" name="username" autocomplete="username" placeholder="用户名" required>
      <input aria-label="密码" name="password" autocomplete="current-password" type="password" placeholder="密码" required>
      <button class="btn" type="submit">登录</button>
    </form>
    <button class="btn" type="button"></button>
    <span role="status"></span>`;
  container.querySelector('p').textContent = note;
  const form = container.querySelector('form');
  const save = container.querySelector('[type="button"]');
  const status = container.querySelector('[role=status]');
  function showAccount() {
    save.textContent = api.isLoggedIn() ? '写入护理日记' : '登录后记录到护理日记';
    form.hidden = true;
    save.hidden = false;
  }
  showAccount();
  form.onsubmit = async event => {
    event.preventDefault();
    const button = form.querySelector('button');
    button.disabled = true;
    try {
      await api.login(form.elements.username.value.trim(), form.elements.password.value);
      showAccount();
      status.textContent = '已登录，确认后保存。';
    } catch (error) {
      status.textContent = api.friendly(error);
    } finally {
      form.elements.password.value = '';
      button.disabled = false;
    }
  };
  save.onclick = async () => {
    if (!api.isLoggedIn()) {
      save.hidden = true;
      form.hidden = false;
      form.elements.username.focus();
      return;
    }
    save.disabled = true;
    status.textContent = '保存中…';
    try {
      await api.addCottageEntry(entry);
      save.hidden = true;
      status.innerHTML = '已保存 · <a href="../../island.html?care=diary">查看护理日记 →</a>';
    } catch (error) {
      save.disabled = false;
      showAccount();
      status.textContent = api.friendly(error);
    }
  };
}
