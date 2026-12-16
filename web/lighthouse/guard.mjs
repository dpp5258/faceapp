import { defaults, idle, sample, ignore, delays } from './state.mjs';
import { watchFaces } from './camera.mjs';
import { el, showLock, showSettings, showStatus, toast } from './view.mjs';

const api = window.SkinIsland?.detectApi;
const key = 'faceapp.guard';
const page = document.documentElement;
const account = () => api?.isLoggedIn() ? api.getUser()?.id : null;
const panel = el('panel');
const warning = el('warning');
const statusText = {
  idle: '守护中', observe: '守护中', notice: '多人入镜', warn: '多人入镜',
  ignored: '已允许多人', blur: '内容已模糊', locked: '页面已锁定'
};
const light = { idle:'#fff3ad', observe:'#ffe378', notice:'#ffcc4d', warn:'#ff863e',
  ignored:'#fff3ad', blur:'#fb5952', locked:'#fb5952' };

function fresh() {
  return { owner: account(), settings: { ...defaults }, state: idle(), enabled: false,
    elapsed: 0, events: 0, message: '' };
}
function restore() {
  try {
    const saved = JSON.parse(sessionStorage.getItem(key));
    if (saved && saved.owner === account()) return saved;
  } catch { /* Ignore an unreadable session. */ }
  return fresh();
}
let session = restore();
let controller, lastCount, started, previousLight, loading;
let leaving = false;
function persist() {
  try {
    sessionStorage.setItem(key, JSON.stringify(session));
    return true;
  } catch {
    el('message').textContent = '此浏览器无法保存锁定状态，请允许标签页存储后重试。';
    return false;
  }
}
// Only count time spent actually analysing frames. Hidden tabs and model loading
// must not advance a warning or satisfy the five-second recovery window.
function observedTime() {
  return session.elapsed + (started == null ? 0 : Math.max(0, Date.now() - started));
}
function paint() {
  const { state, enabled, message, events } = session;
  const active = started != null;
  const starting = !!controller && !active;
  const status = state.level === 'locked' ? statusText.locked :
    starting ? '正在开启' : active ? statusText[state.level] : message ? '守护已暂停' : '未开启';
  const color = active || state.level === 'locked' ? light[state.level] : null;
  if (previousLight !== color) {
    previousLight = color;
    window.dispatchEvent(new CustomEvent('lighthouse-light', { detail: color }));
  }
  const signal = !enabled ? '#8da2a5' :
    ['idle','observe','ignored'].includes(state.level) && active ? '#48ba98' : color || '#efaf49';
  showStatus(status, signal, lastCount, Math.floor(observedTime()/1000),
    events, active, starting);
}

function release() {
  controller?.abort();
  controller = null;
  lastCount = null;
  session.elapsed = observedTime();
  started = null;
}
function pause(message) {
  release();
  session.enabled = false;
  session.message = message;
  session.state = idle();
  delete page.dataset.guard;
  warning.close();
  toast('');
  el('message').textContent = message;
  persist();
  paint();
}
function lock(text) {
  if (session.state.level !== 'locked') api?.officeEvent?.('guard_locked');
  release();
  session.state = { ...idle(), level:'locked', text };
  page.dataset.guard = 'locked';
  persist();
  showLock(text, session.owner != null);
  paint();
}
function failure(message) {
  if (started != null || session.state.level === 'blur' || page.dataset.guard === 'covered') {
    session.enabled = false;
    session.message = message;
    lock('守护已中断，已遮住当前页面');
  } else {
    pause(message);
    if (!panel.open) panel.showModal();
  }
}
function frame(count) {
  const previous = session.state;
  const first = started == null;
  if (first) started = Date.now();
  const now = observedTime();
  lastCount = count;
  const state = session.state = sample(previous, count, now, session.settings);
  const away = state.reason === 'away';
  const changed = first || previous.level !== state.level || previous.reason !== state.reason;
  if (state.level === 'locked') {
    if (previous.level !== 'locked') api?.officeEvent?.('guard_locked');
    if (away && previous.level !== 'blur') session.events++;
    return lock(away ? '持续未检测到人脸' : '检测到多人持续入镜');
  }
  if (changed) {
    if (state.level !== 'warn') warning.close();
    if (state.level !== 'notice') toast('');
    const newLevel = state.level !== previous.level || state.reason !== previous.reason;
    if (newLevel && ['notice','warn','blur'].includes(state.level)) {
      api?.officeEvent?.(away ? 'guard_away' : 'guard_' + state.level);
    }
    if (newLevel && (state.level === 'notice' || (state.level === 'blur' && away))) session.events++;
    if (newLevel && state.level === 'notice') toast('灯塔提醒 · 检测到多人入镜，请留意个人隐私。');
    if (state.level === 'warn' && !warning.open) {
      panel.close();
      warning.showModal();
    }
    if (state.level === 'blur') {
      page.dataset.guard = 'blur';
      toast((away ? '未检测到人脸' : '多人入镜') + '，已模糊敏感内容。');
    } else delete page.dataset.guard;
    persist();
  }
  if (warning.open) {
    const seconds = Math.floor((now - state.since) / 1000);
    const t = delays[session.settings.sensitivity];
    const next = session.settings.blur ? t.blur : session.settings.lock ? t.lock : null;
    el('elapsed').textContent = '已持续 ' + seconds + ' 秒。' + (next ?
      Math.max(0, next - seconds) + ' 秒后将' + (session.settings.blur ? '模糊敏感内容。' : '锁定页面。') :
      '你可以立即锁定页面。');
  }
  paint();
}
function start() {
  if (controller || document.hidden || leaving || session.state.level === 'locked') return;
  session.message = el('message').textContent = '';
  session.enabled = true;
  if (!persist()) {
    session.enabled = false;
    return;
  }
  controller = new AbortController();
  const { signal } = controller;
  paint();
  watchFaces(signal, frame, failure).catch(error => {
    if (signal.aborted) return;
    const messages = {
      NotAllowedError: '没有摄像头权限，请在浏览器中允许访问后重试。',
      NotFoundError: '没有找到摄像头，请连接设备后重试。',
      NotReadableError: '无法读取摄像头，请关闭占用它的应用后重试。'
    };
    failure(messages[error.name] || (!window.isSecureContext ? error.message :
      '摄像头或检测模型加载失败，请检查本机服务后重试。'));
  });
}

function resume() {
  showSettings(session.settings, session.owner != null);
  el('message').textContent = session.message;
  if (session.state.level === 'locked') return lock(session.state.text);
  if (session.enabled) {
    page.dataset.guard = 'covered';
    start();
  } else {
    delete page.dataset.guard;
    paint();
  }
}
function allow(wholeVisit) {
  session.state = ignore(session.state, observedTime(), wholeVisit);
  warning.close();
  persist();
  paint();
}
el('ignore').onclick = () => allow(false);
el('allow').onclick = () => allow(true);
el('protect').onclick = el('now').onclick = () => lock('已手动开启隐私保护');
el('toggle').onclick = () => {
  if (controller) pause('守护已暂停，摄像头已释放。');
  else start();
};
el('unlock').onsubmit = async event => {
  event.preventDefault();
  const submit = event.submitter || el('unlock').querySelector('[type="submit"]');
  if (submit.disabled) return;
  submit.disabled = true;
  const locked = session;
  try {
    if (session.owner != null) {
      const result = await api.unlockLighthouse(el('password').value);
      if (!result.ok || session !== locked || account() !== locked.owner) return;
    }
    api?.officeEvent?.('guard_unlock');
    session.state = idle();
    el('lock').close();
    persist();
    resume();
    if (session.message) toast(session.message);
  } catch (error) {
    el('unlock-error').textContent = api.friendly(error);
    el('password').focus();
  } finally {
    el('password').value = '';
    submit.disabled = false;
  }
};
function exitToIsland() {
  leaving = true;
  release();
  sessionStorage.removeItem(key);
  location.replace('/web/');
}
el('logout').onclick = () => {
  leaving = true;
  api.logout();
  exitToIsland();
};

async function syncSettings(values) {
  const current = session;
  if (loading || current.owner == null) return;
  const controls = el('settings');
  loading = current;
  controls.disabled = el('toggle').disabled = true;
  try {
    const received = values ? await api.saveLighthouseSettings(values) : await api.lighthouseSettings();
    if (current !== session) return;
    current.settings = received;
    persist();
  } catch (error) {
    if (current === session) el('message').textContent = '设置同步失败。' + api.friendly(error);
  } finally {
    if (loading === current) {
      loading = null;
      controls.disabled = el('toggle').disabled = false;
      showSettings(session.settings, session.owner != null);
    }
  }
}
function change(values) {
  const next = { ...session.settings, ...values };
  if ((!next.multiple && !next.away) || (next.away && !next.blur && !next.lock)) {
    el('message').textContent = '至少保留一种检测方式。开启离席保护时，需保留模糊或锁定。';
    showSettings(session.settings, session.owner != null);
    return;
  }
  el('message').textContent = '';
  if (session.owner != null) syncSettings(next);
  else {
    session.settings = next;
    persist();
    showSettings(next, false);
  }
}
for (const button of panel.querySelectorAll('[data-mode]')) {
  button.onclick = () => change({ sensitivity: button.dataset.mode });
}
el('settings').onchange = event => change({ [event.target.name]: event.target.checked });
new MutationObserver(() => {
  if (panel.open && !session.enabled) syncSettings();
}).observe(panel, {attributes:true, attributeFilter:['open']});

window.addEventListener('faceapp-session-change', () => {
  if (leaving || account() === session.owner) return;
  if (session.state.level === 'locked') return exitToIsland();
  if (session.owner == null && account() != null && session.enabled) {
    // A guest can sign in inside the clinic without losing the active guard.
    session.owner = account();
    persist();
    showSettings(session.settings, true);
    syncSettings();
    return;
  }
  release();
  warning.close();
  toast('');
  session = fresh();
  persist();
  resume();
  if (panel.open) syncSettings();
});

function yieldCamera() {
  if (session.enabled && session.state.level !== 'locked') {
    if (session.state.level === 'blur' || session.state.level === 'warn') {
      session.enabled = false;
      session.message = '摄像头已让给其他功能，守护已暂停。';
      lock('摄像头已暂停，已遮住当前页面');
      return;
    }
    pause('摄像头已让给其他功能。使用完毕后，点击「恢复守护」继续。');
  }
}
window.addEventListener('lighthouse-yield', yieldCamera);
if ('BroadcastChannel' in window) {
  const priority = new BroadcastChannel('faceapp.camera.priority');
  priority.onmessage = yieldCamera;
}
document.addEventListener('visibilitychange', () => {
  if (!session.enabled || leaving || session.state.level === 'locked') return;
  if (document.hidden) {
    page.dataset.guard = 'covered';
    release();
    persist();
  } else start();
});
window.addEventListener('pagehide', () => {
  if (leaving) return;
  leaving = true;
  if (session.enabled && session.state.level !== 'locked') page.dataset.guard = 'covered';
  release();
  if (session.enabled || session.message) persist();
});
window.addEventListener('pageshow', event => {
  if (!event.persisted) return;
  leaving = false;
  const saved = restore();
  if (saved.enabled || session.enabled || saved.message || session.message ||
      saved.state.level === 'locked' || session.state.level === 'locked') {
    // Never restore a stale report or a pre-lock island from the back-forward cache.
    page.dataset.guard = 'covered';
    location.reload();
  }
});
resume();
if (session.message && !session.enabled) toast(session.message);
