(function () {
  'use strict';

  const key = 'skinscope-theme';
  const root = document.documentElement;
  const read = () => {
    try { return localStorage.getItem(key); } catch (error) { return null; }
  };

  function sync(control) {
    const light = root.dataset.theme === 'light';
    const button = control.querySelector('button');
    if (!button) return;
    button.setAttribute('aria-pressed', String(light));
    button.title = light ? '切换到深色模式' : '切换到浅色模式';
  }

  function apply(theme) {
    const light = theme !== 'dark';
    root.dataset.theme = light ? 'light' : 'dark';
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', light ? '#dedede' : '#101010');
    document.querySelectorAll('skin-theme-toggle').forEach(sync);
  }

  apply(read());
  window.addEventListener('storage', event => {
    if (event.key === key || event.key === null) apply(read());
  });
  window.addEventListener('pageshow', event => {
    if (event.persisted) apply(read());
  });

  customElements.define('skin-theme-toggle', class extends HTMLElement {
    connectedCallback() {
      if (!this.firstElementChild) {
        this.innerHTML = `<button class="theme-toggle" type="button" aria-label="浅色模式">
          <span class="theme-label">浅色模式</span>
          <span class="theme-switch" aria-hidden="true">
            <span class="theme-moon"><svg viewBox="0 0 20 20"><path d="M16.9 12.5a7 7 0 0 1-9.4-9.4 7 7 0 1 0 9.4 9.4Z"/></svg></span>
            <span class="theme-sun"><svg viewBox="0 0 20 20"><circle cx="10" cy="10" r="3.1"/><path d="M10 1.8v2m0 12.4v2M1.8 10h2m12.4 0h2M4.2 4.2l1.4 1.4m8.8 8.8 1.4 1.4m0-11.6-1.4 1.4m-8.8 8.8-1.4 1.4"/></svg></span>
          </span>
        </button>`;
        this.querySelector('button').addEventListener('click', () => {
          const next = root.dataset.theme === 'light' ? 'dark' : 'light';
          try { localStorage.setItem(key, next); } catch (error) { /* The current page can still switch. */ }
          apply(next);
        });
      }
      sync(this);
    }
  });
})();
