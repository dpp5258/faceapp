// Foreground features own the camera until their individual release callbacks run.
// Only ownership changes cross tabs. No images, account data or guard settings do.
const FaceCamera = (() => {
  'use strict';
  const channel = typeof BroadcastChannel === 'function' ? new BroadcastChannel('faceapp.camera.priority') : null;
  const id = Math.random().toString(36).slice(2);
  const local = new Map();
  const remote = new Set();
  const notify = () => window.dispatchEvent(new Event('faceapp-camera-change'));
  const publish = () => channel?.postMessage({id, busy:local.size > 0});
  const query = () => channel?.postMessage({query:true});
  if (channel) {
    channel.onmessage = ({data}) => {
      if (data?.query) { if (local.size) publish(); return; }
      if (!data?.id || typeof data.busy !== 'boolean') return;
      const before = remote.size;
      if (data.busy) remote.add(data.id);
      else remote.delete(data.id);
      if (before !== remote.size) notify();
    };
    query();
  }
  let leaving = false;
  window.addEventListener('pagehide', () => {
    leaving = true;
    if (local.size) { local.clear(); publish(); }
  });
  window.addEventListener('pageshow', event => {
    if (!event.persisted) return;
    leaving = false;
    remote.clear();
    query();
    notify();
  });
  return {
    get local() { return local.values().next().value || ''; },
    get remote() { return remote.size > 0; },
    get leaving() { return leaving; },
    claim(label) {
      if (leaving || document.documentElement.dataset.guard || document.getElementById('guard-warning')?.open) {
        throw new Error('请先解除页面保护。');
      }
      const token = Symbol();
      local.set(token,label);
      notify(); // synchronously abort the low-priority stream before getUserMedia
      publish();
      return () => {
        if (!local.delete(token)) return;
        publish();
        notify();
      };
    }
  };
})();
