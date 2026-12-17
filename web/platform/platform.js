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
  const scenes = {
    profile:'account/?view=profile', 'records-plan':'records/?view=plan', 'records-diary':'records/?view=diary',
    clinic: islandPath + '&scene=clinic', island: islandPath,
    care: islandPath + '&care=diary', plan: islandPath + '&care=plan',
    'clinic-records': islandPath + '&clinic=records', 'clinic-trend': islandPath + '&' + clinicTrend
  };
  if (page === 'account') {
    const section = state.get('section');
    const allowed = ['card','security','log','sound','display','data','system'];
    scenes.office = islandPath + '&office=1&section=' + (allowed.includes(section) ? section : 'card');
    if (section === 'log' && ['login','action','guard'].includes(state.get('group'))) {
      scenes.office += '&group=' + state.get('group');
    }
    scenes['cottage-profile'] = islandPath + '&care=profile';
  }
  if (page === 'report' && source === 'compare' &&
      ['first','second'].every(key => /^[1-9]\d*$/.test(state.get(key)))) {
    const pair = new URLSearchParams({first:state.get('first'),second:state.get('second')});
    if (['clinic-records','clinic','island'].includes(state.get('origin'))) pair.set('from',state.get('origin'));
    scenes.compare = 'compare/?' + pair;
  }
  if (page === 'report' && source === 'summary' && /^[1-9][0-9]*$/.test(state.get('id'))) {
    const back = new URLSearchParams({record: state.get('id')});
    if (state.has('origin')) back.set('from', state.get('origin'));
    for (const key of ['metric', 'days', 'version']) {
      if (state.has(key)) back.set(key, state.get(key));
    }
    scenes.summary = 'analysis.html?' + back;
  }
  const scene = Object.hasOwn(scenes, source) ? scenes[source] : '';
  const navigation = [
    { page: 'home', path: '', label: '首页', icon: '<path d="m3 10 9-7 9 7v10a1 1 0 0 1-1 1h-6v-6H10v6H4a1 1 0 0 1-1-1z"/>' },
    { page: 'detect', path: 'detect/', label: '皮肤检测', icon: '<path d="M12 3v18M3 12h18"/><circle cx="12" cy="12" r="8.5"/>' },
    { page: 'records', path: 'records/', label: '肌肤记录', icon: '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v16H6.5A2.5 2.5 0 0 0 4 21z"/><path d="M4 5.5v13A2.5 2.5 0 0 1 6.5 16H20M8 7h8M8 10h8"/>' },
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
    const switchMode = '<a class="nav-link island-switch" data-switch-mode="island" href="' + base + 'island.html" aria-label="进入小岛模式" title="进入小岛模式">'
      + '<img src="' + base + 'assets/brand/island.svg" alt=""><span>小岛模式 ↗</span></a>';
    header.className = 'site-header';
    header.innerHTML = '<div class="header-inner"><a class="wordmark" href="' + base + '" aria-label="SkinScope 首页">' + mark + '<span class="wordmark-label">SkinScope</span></a>'
      + '<nav class="site-nav" aria-label="主导航">' + links + '</nav>' + switchMode
      + '<div class="nav-bottom"><button type="button" class="nav-toggle">' + icon('<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M9 5v14"/>') + '<span></span></button>'
      + '<skin-theme-toggle></skin-theme-toggle>'
      + '<a class="nav-account" href="' + base + 'account/"' + (current === 'account' ? ' aria-current="page"' : '') + '>' + icon('<circle cx="12" cy="8" r="3.5"/><path d="M4.5 20a7.5 7.5 0 0 1 15 0"/>') + '<span class="nav-account-label"></span></a></div></div>';
    const account = header.querySelector('.nav-account-label');
    const sync = () => {
      account.textContent = api && api.isLoggedIn() ? '个人中心' : '登录 / 注册';
      account.parentElement.setAttribute('aria-label', account.textContent);
    };
    // The login entry in the sidebar should return to the same workspace as its in-page link.
    account.parentElement.addEventListener('click', () => {
      if (api.isLoggedIn()) return;
      account.parentElement.href = base + 'account/';
      const localLogin = document.querySelector('#records-status a, #compare-status a, [data-report-status] a');
      if (localLogin) account.parentElement.href = localLogin.href;
      else if (page === 'detect') {
        const params = new URLSearchParams({return:'detect'});
        if (['clinic','island'].includes(source)) params.set('from',source);
        account.parentElement.href = base + 'account/?' + params;
      }
    });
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

  if (page === 'report' && !scene && /^[1-9][0-9]*$/.test(state.get('id'))) {
    const brief = document.createElement('a');
    brief.className = 'text-link no-print';
    brief.href = api.summaryUrl(state.get('id'), 'professional');
    brief.textContent = '简明报告';
    document.querySelector('.report-header-meta').prepend(brief);
  }

  if (scene) {
    const link = document.createElement('a');
    link.className = 'text-link scene-return no-print';
    link.href = base + scene;
    link.textContent = ({office:'← 返回风车事务所','cottage-profile':'← 返回护理木屋',compare:'← 返回影像对比',profile:'← 返回肌肤档案','records-plan':'← 返回护理计划','records-diary':'← 返回护理日记',summary:'← 返回简明报告',clinic:'← 返回小岛医院', island:'← 返回小岛', care:'← 返回护理日记', plan:'← 返回护理计划','clinic-records':'← 返回小岛医院记录','clinic-trend':'← 返回小岛医院趋势'})[source];
    document.querySelector('main')?.prepend(link);
  }

  const footer = document.querySelector('[data-platform-footer]');
  if (footer) {
    footer.className = 'site-footer';
    footer.innerHTML = '<div class="footer-inner frame"><span class="footer-brand">SkinScope</span><p>结果用于观察与记录皮肤状态，不构成医学诊断。</p></div>';
  }

})();
