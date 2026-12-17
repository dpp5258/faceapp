import { delays } from './state.mjs';

export const professional = document.body.hasAttribute('data-page');
const title = professional ? '隐私保护' : '隐私守护灯塔';
const settingsRows = [
  ['multiple', '多人防窥'], ['away', '离席保护'],
  ['blur', '模糊敏感内容'], ['lock', '自动锁定页面']
];

document.body.insertAdjacentHTML('beforeend', `
  <button type="button" id="guard-badge" hidden aria-label="打开灯塔守护面板"></button>
  <div id="guard-toast" role="status" popover="manual"></div>
  <dialog id="guard-panel" class="guard-dialog" aria-labelledby="guard-title">
    <header class="guard-coast">
      <button type="button" aria-label="关闭面板" id="guard-close">×</button>
      <h2 id="guard-title">${title}</h2>
      <span id="guard-status"></span>
    </header>
    <section class="guard-body">
      <div class="guard-meter">
        <span>当前入镜 <b id="guard-count">—</b></span>
        <span>${professional ? '保护时长' : '本次守护'} <b id="guard-time">00:00:00</b></span>
        <span>本次提醒 <b id="guard-events">0 次</b></span>
      </div>
      <fieldset id="guard-settings">
        <div class="guard-mode"><strong>防护灵敏度</strong>
          <div>${['宽松','标准','严格'].map((label,i) =>
            `<button type="button" data-mode="${Object.keys(delays)[i]}">${label}</button>`).join('')}</div>
        </div>
        ${settingsRows.map(([key,label]) =>
          `<label>${label}<small id="guard-${key}-hint"></small>
            <input type="checkbox" role="switch" name="${key}" aria-label="${label}">
          </label>`).join('')}
      </fieldset>
      <p class="guard-note">仅在本标签页可见时通过摄像头统计入镜人数，画面在本机处理，不录制、不上传。保护范围仅限本站页面。登录后记录保护事件类型和时间。</p>
      <p class="guard-note">检测拍照、面部游戏或动画捕捉使用摄像头时暂停保护，释放后自动恢复。</p>
      <p class="guard-note" id="guard-owner"></p>
      <p class="guard-error" id="guard-message" role="status"></p>
      <div class="guard-actions">
        <button type="button" id="guard-now">立即锁定</button>
        <button type="button" id="guard-toggle" class="guard-primary">开启守护</button>
      </div>
    </section>
  </dialog>
  <dialog class="guard-dialog" id="guard-warning" aria-labelledby="guard-warn-title">
    <section class="guard-body">
      <h2 id="guard-warn-title">检测到多人持续入镜</h2>
      <p id="guard-elapsed"></p>
      <div class="guard-actions">
        <button id="guard-allow">允许本次多人使用</button>
        <button id="guard-ignore">忽略 1 分钟</button>
        <button class="guard-primary" id="guard-protect">立即锁定</button>
      </div>
    </section>
  </dialog>
  <dialog class="guard-dialog" id="guard-lock" aria-labelledby="guard-lock-title">
    <header class="guard-coast"><h2 id="guard-lock-title">页面已锁定</h2><span id="guard-reason"></span></header>
    <form class="guard-body" id="guard-unlock">
      <label id="guard-password-label">输入当前账号密码解除保护
        <input id="guard-password" type="password" maxlength="64" autocomplete="off" required>
      </label>
      <p id="guard-unlock-error" class="guard-error" role="alert"></p>
      <div class="guard-actions">
        <button type="button" id="guard-logout">退出登录</button>
        <button class="guard-primary" type="submit">解除保护</button>
      </div>
    </form>
  </dialog>`);

export const el = key => document.getElementById('guard-' + key);
const panel = el('panel');
const badge = el('badge');
const nav = document.querySelector('.nav-bottom');
let shield;
if (professional && nav) {
  shield = document.createElement('button');
  shield.type = 'button';
  shield.className = 'nav-link nav-privacy';
  shield.setAttribute('aria-haspopup','dialog');
  shield.innerHTML = `<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
    <path d="M12 2.5 4 6v5c0 5 3.4 8.2 8 10.5 4.6-2.3 8-5.5 8-10.5V6Z"/><path d="m8.7 11.7 2.3 2.2 4.6-4.8"/></svg>
    <span>隐私保护<small></small></span>`;
  nav.prepend(shield);
  shield.onclick = () => panel.showModal();
  el('title').prepend(shield.querySelector('svg').cloneNode(true));
}
badge.onclick = () => panel.showModal();
el('close').onclick = () => panel.close();
el('lock').oncancel = event => event.preventDefault();
el('warning').oncancel = event => event.preventDefault();

// Native modals make the underlying page inert. Put the control inside the active dialog.
const district = document.querySelector('.district-dialog');
if (district) {
  const placeBadge = () => {
    const target = district.open ? district.querySelector('.clinic-header') || district : document.body;
    if (badge.parentElement !== target) target.prepend(badge);
  };
  new MutationObserver(placeBadge).observe(district, { attributes: true, attributeFilter: ['open'] });
  placeBadge();
}

export function showSettings(settings, signedIn) {
  const t = delays[settings.sensitivity];
  for (const button of panel.querySelectorAll('[data-mode]')) {
    button.setAttribute('aria-pressed', String(button.dataset.mode === settings.sensitivity));
  }
  for (const [key] of settingsRows) panel.querySelector('[name="' + key + '"]').checked = settings[key];
  const hints = (all, away) => [
    settings.multiple && '多人 ' + all + ' 秒', settings.away && '离席 ' + away + ' 秒'
  ].filter(Boolean).join(' · ');
  el('multiple-hint').textContent = t.notice + ' 秒轻提示，' + t.warn + ' 秒弹窗';
  el('away-hint').textContent = '持续未检测到人脸时生效';
  el('blur-hint').textContent = hints(t.blur, t.awayBlur);
  el('lock-hint').textContent = hints(t.lock, t.awayLock);
  el('owner').textContent = signedIn ? '设置随账号保存。锁定后需输入账号密码。' :
    '访客模式下只需点击解除保护。登录后可用账号密码解锁。';
}

export function toast(text, duration = 5500) {
  const node = el('toast');
  clearTimeout(node.timer);
  node.textContent = text;
  if (!text) {
    node.hidePopover?.();
    node.removeAttribute('data-visible');
    return;
  }
  if (node.showPopover) node.showPopover();
  else node.dataset.visible = '';
  node.timer = setTimeout(() => toast(''), duration);
}

export function showLock(reason, signedIn) {
  toast('');
  panel.close();
  el('warning').close();
  el('reason').textContent = reason;
  el('password-label').hidden = el('password').disabled = el('logout').hidden = !signedIn;
  el('password').value = '';
  el('unlock-error').textContent = '';
  el('lock').showModal();
}

export function showStatus(status, color, count, seconds, events, active, starting, enabled, busy) {
  if (badge.textContent !== status) badge.textContent = el('status').textContent = status;
  badge.hidden = !!shield || status === '未开启';
  if (shield && (shield.dataset.state !== status || shield.dataset.color !== color)) {
    shield.dataset.state = status;
    shield.dataset.color = color;
    shield.title = '隐私保护 · ' + status;
    shield.setAttribute('aria-label',shield.title);
    shield.querySelector('small').textContent = status;
    shield.style.setProperty('--signal',color);
  }
  badge.style.setProperty('--signal', color);
  el('status').style.setProperty('--signal', color);
  el('count').textContent = count == null ? '—' : (count >= 4 ? '4+' : count) + ' 人';
  el('time').textContent = [Math.floor(seconds/3600), Math.floor(seconds/60)%60, seconds%60]
    .map(n => String(n).padStart(2,'0')).join(':');
  el('events').textContent = events + ' 次';
  el('toggle').disabled = el('settings').disabled || (busy && !enabled);
  el('toggle').textContent = busy && !enabled ? '摄像头使用中' : starting ? '取消开启' : enabled ? '暂停守护' :
    status === '未开启' ? '开启守护' : '恢复守护';
  el('now').hidden = !active;
  if (professional) el('toggle').textContent = el('toggle').textContent.replace('守护','保护');
}
