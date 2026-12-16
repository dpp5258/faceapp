(function () {
  'use strict';

  const base = '/web/';
  const islandPath = 'island.html?v=20261216-dpp';
  const api = window.SkinIsland && window.SkinIsland.detectApi;
  const page = document.body.dataset.page;
  const current = ['report', 'compare'].includes(page) ? 'records' : page;
  const source = new URLSearchParams(location.search).get('from');
  const state = new URLSearchParams(location.search);
  const clinicTrend = new URLSearchParams({clinic:'trend'});
  for (const key of ['metric', 'days', 'version']) {
    if (state.has(key)) clinicTrend.set(key, state.get(key));
  }
  const scene = {
    clinic: islandPath + '&scene=clinic', island: islandPath,
    care: islandPath + '&care=diary', plan: islandPath + '&care=plan',
    'clinic-records': islandPath + '&clinic=records', 'clinic-trend': islandPath + '&' + clinicTrend
  }[source] || '';
  const navigation = [
    { page: 'home', path: '', label: '首页', icon: '<path d="m3 10 9-7 9 7v10a1 1 0 0 1-1 1h-6v-6H10v6H4a1 1 0 0 1-1-1z"/>' },
    { page: 'detect', path: 'detect/', label: '皮肤检测', icon: '<path d="M12 3v18M3 12h18"/><circle cx="12" cy="12" r="8.5"/>' },
    { page: 'records', path: 'records/', label: '肌肤记录', icon: '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v16H6.5A2.5 2.5 0 0 0 4 21z"/><path d="M4 5.5v13A2.5 2.5 0 0 1 6.5 16H20M8 7h8M8 10h8"/>' },
    { page: 'island', path: islandPath, label: '探索小岛', icon: '<path d="M4 18.5 8 11l3 4 3-7 6 10.5z"/><path d="M5 21h14"/><circle cx="18" cy="6" r="2"/>' },
  ];

  function icon(path) {
    return '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round">' + path + '</svg>';
  }
  const logo = base + 'assets/brand/skinscope-monochrome.svg';
  const mark = '<img class="brand-symbol" src="' + logo + '" width="34" height="34" alt="">';
  if (!document.querySelector('link[rel="icon"]')) {
    const favicon = document.createElement('link');
    favicon.rel = 'icon';
    favicon.href = logo;
    document.head.append(favicon);
  }
  const header = document.querySelector('[data-platform-header]');
  if (header) {
    const links = navigation.map(({page, path, label, icon:shape}) =>
      '<a class="nav-link" href="' + base + path + '"' + (page === current ? ' aria-current="page"' : '') + ' aria-label="' + label + '">' + icon(shape) + '<span>' + label + '</span></a>'
    ).join('');
    header.className = 'site-header';
    header.innerHTML = '<div class="header-inner"><a class="wordmark" href="' + base + '" aria-label="SkinScope 首页">' + mark + '<span class="wordmark-label">SkinScope</span></a>'
      + '<nav class="site-nav" aria-label="主导航">' + links + '</nav>'
      + '<div class="nav-bottom"><button type="button" class="nav-toggle">' + icon('<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M9 5v14"/>') + '<span></span></button>'
      + '<skin-theme-toggle></skin-theme-toggle>'
      + '<a class="nav-account" href="' + base + 'account/"' + (current === 'account' ? ' aria-current="page"' : '') + '>' + icon('<circle cx="12" cy="8" r="3.5"/><path d="M4.5 20a7.5 7.5 0 0 1 15 0"/>') + '<span class="nav-account-label"></span></a></div></div>';
    const account = header.querySelector('.nav-account-label');
    const sync = () => {
      account.textContent = api && api.isLoggedIn() ? '个人中心' : '登录 / 注册';
      account.parentElement.setAttribute('aria-label', account.textContent);
    };
    sync();
    window.addEventListener('account-changed', sync);
    const compact = matchMedia('(max-width: 1050px)');
    const toggle = header.querySelector('.nav-toggle');
    let choice;
    try { choice = localStorage.getItem('skin-isle-navigation'); } catch (_) {}
    function updateSidebar() {
      const collapsed = choice === null || choice === undefined ? compact.matches : choice === 'collapsed';
      document.body.classList.toggle('nav-collapsed', collapsed);
      document.body.classList.toggle('nav-expanded', !collapsed);
      toggle.setAttribute('aria-expanded', String(!collapsed));
      const label = collapsed ? '展开导航' : '收起导航';
      toggle.setAttribute('aria-label', label);
      toggle.querySelector('span').textContent = label;
    }
    toggle.onclick = () => {
      choice = document.body.classList.contains('nav-collapsed') ? 'expanded' : 'collapsed';
      try { localStorage.setItem('skin-isle-navigation', choice); } catch (_) {}
      updateSidebar();
    };
    compact.addEventListener('change', updateSidebar);
    updateSidebar();
  }

  if (scene) {
    const link = document.createElement('a');
    link.className = 'text-link scene-return no-print';
    link.href = base + scene;
    link.textContent = ({clinic:'← 返回小岛医院', island:'← 返回小岛', care:'← 返回护理日记', plan:'← 返回护理计划','clinic-records':'← 返回小岛医院记录','clinic-trend':'← 返回小岛医院趋势'})[source];
    document.querySelector('main')?.prepend(link);
  }

  const footer = document.querySelector('[data-platform-footer]');
  if (footer) {
    footer.className = 'site-footer';
    footer.innerHTML = '<div class="footer-inner frame"><span class="footer-brand">SkinScope</span><p>结果用于观察与记录皮肤状态，不构成医学诊断。</p></div>';
  }

  window.addEventListener('pageshow', event => { if (event.persisted) location.reload(); });
})();
