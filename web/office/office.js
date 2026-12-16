(() => {
  const labels={card:'岛民身份卡',security:'账号安全',log:'活动纪事',sound:'留声机',display:'小岛环境',data:'数据管理',system:'系统信息'};
  const icons={
    system:'M3 4h18v12H3zM8 20h8m-4-4v4M8 9q4-4 8 0m-6 2q2-2 4 0m-2 2h.01',
    card:'M2 5h20v14H2zM6 15q2-4 5 0m3-6h5m-5 4h4M9 9h.1',
    security:'M12 2 4 5v6q0 7 8 11 8-4 8-11V5zM8 11l3 3 5-6',
    log:'M4 20V5q0-2 2-2h14v15H6a2 2 0 0 0 0 4h14M8 3v15m4-10h4m-4 4h4',
    sound:'M9 18V5l12-2v13M9 9l12-2M9 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0m12-2a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
    display:'M3 6h8m5 0h5M3 12h3m5 0h10M3 18h11m5 0h2M11 4h5v4h-5zM6 10h5v4H6zM14 16h5v4h-5z',
    data:'M3 4h18v5H3zM5 9v12h14V9m-9 4h4'
  };
  const icon=id=>`<svg viewBox="0 0 24 24" width="21" height="21" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="${icons[id]}"/></svg>`;
  const avatars={raccoon:'浣熊',fox:'狐狸',bear:'小熊',rabbit:'白兔'};
  const avatar=id=>{
    const fur={raccoon:'#99806a',fox:'#e77a41',bear:'#ae6a3d',rabbit:'#fff9eb'}[id];
    return `<svg viewBox="-55 -66 110 116" aria-hidden="true">
      <g fill="${fur}">${[-1,1].map(s=>`<g transform="scale(${s} 1)">
        ${id==='fox'?'<path d="M8-26 42-54 39-3"/>':id==='rabbit'?'<ellipse cx="19" cy="-34" rx="13" ry="32"/><ellipse cx="19" cy="-38" rx="6" ry="21" fill="#fab0a2"/>':'<circle cx="31" cy="-26" r="17"/><circle cx="31" cy="-26" r="10" fill="#674437"/>'}
      </g>`).join('')}<ellipse cy="1" rx="46" ry="39"/></g>
      <path fill="#fff2d7" d="M-44 9Q-24 4 0 12Q24 4 44 9Q37 42 0 41T-44 9"/>
      ${id==='raccoon'?'<path fill="#463c3c" d="M-46 9Q-22-30 0 1Q22-30 46 9Q23 20 0 9Q-23 20-46 9"/>':''}
      <g fill="#222b32"><circle cx="-18" cy="-1" r="5"/><circle cx="18" cy="-1" r="5"/><ellipse cy="11" rx="7" ry="5"/></g>
      <path stroke="white" stroke-width="3" stroke-linecap="round" d="M-19-3h.1M17-3h.1"/>
      <path d="M-9 20q9 10 18 0" fill="none" stroke="#623729" stroke-width="3" stroke-linecap="round"/>
      <path fill="#c5583a" d="M-16 35 0 41 16 35V49L0 43-16 49Z"/></svg>`;
  };
  const date=value=>value?new Date(value).toLocaleDateString('zh-CN'):'—';
  const time=value=>value?new Date(value).toLocaleString('zh-CN',{hour12:false}):'—';
  const escape=value=>String(value??'').replace(/[&<>"']/g,key=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[key]));
  const field=(name,title,attrs='')=>`<label>${title}<input name="${name}" ${attrs}></label>`;
  const pwd=(name,title,isNew=false)=>field(name,title,`type="password" required maxlength="${isNew?20:64}" minlength="${isNew?6:1}" autocomplete="${isNew?'new-password':'current-password'}"`);
  const submit=label=>`<button class="mill-main" type="submit">${label}</button>`;
  const btn=(action,label,extra='')=>`<button type="button" data-do="${action}" ${extra}>${label}</button>`;
  const stats=values=>`<div class="mill-stats">${values.map(([label,value])=>`<div><b>${value}</b>${label}</div>`).join('')}</div>`;

  window.openWindmill=function(dialog, weather, harbor) {
    const api=window.SkinIsland.detectApi;
    const prefs=window.IsleSettings;
    const shell=dialog.querySelector('.district-content');
    dialog.classList.remove('skin-form-mode','hospital-mode','in-clinic');
    dialog.classList.add('mill-mode');
    dialog.setAttribute('aria-label','风车事务所');
    dialog.querySelector('.district-close').textContent='×';
    const ids=Object.keys(labels);
    shell.innerHTML=`<header class="mill-top">
      <svg viewBox="0 0 50 50" width="44" height="44" aria-hidden="true">
      <path d="M18 21h14l5 25H13Z" fill="#f9e8ba"/><path d="M22 46V35h6v11" fill="#663f2e"/>
      <g fill="#b55c32">${[0,90,180,270].map(n=>`<path transform="rotate(${n} 25 21)" d="M25 21 9 11 15 4 26 19Z"/>`).join('')}</g>
      <circle cx="25" cy="21" r="4" fill="#ffd983"/></svg>
      <h2>风车事务所</h2><span>肌肤小岛</span></header>
      <div class="mill-workspace"><section class="mill-room" aria-label="风车内部">
      <div class="mill-guide">小浣熊值班中<span>点击屋内物件，办理岛民事务</span></div></section>
      <section class="mill-paper"><header></header><p role="status"></p><div class="mill-page"></div></section></div>
      <nav aria-label="事务所服务">${ids.map(id=>btn(id,icon(id)+labels[id])).join('')}</nav>`;
    const q=s=>shell.querySelector(s);
    const page=q('.mill-page'),status=q('[role=status]'),paper=q('.mill-paper');
    let version=0,selected='card';
    dialog.showModal();
    const dispose=window.windmillRoom(q('.mill-room'),select,labels);
    const refresh=()=>{if(dialog.open)select(selected)};
    dialog.addEventListener('close',()=>{
      version++;
      dispose();
      dialog.classList.remove('mill-mode');
      shell.replaceChildren();
      window.removeEventListener('faceapp-session-change',refresh);
    },{once:true});
    window.addEventListener('faceapp-session-change',refresh);
    q('nav').onclick=e=>{
      const id=e.target.closest('button')?.dataset.do;
      if(id)select(id);
    };
    select('card');

    async function select(id, message='') {
      selected=id;
      const gen=++version;
      const active=()=>gen===version&&dialog.open;
      for(const el of shell.querySelectorAll('[data-spot],nav button')){
        el.setAttribute('aria-pressed',String((el.dataset.spot||el.dataset.do)===id));
      }
      paper.scrollTop=0;
      q('.mill-paper header').innerHTML=icon(id)+labels[id];
      status.textContent=message;
      page.oninput=null;
      page.replaceChildren();
      function fail(error) {
        if(active()){
          status.textContent=api.friendly(error);
          paper.scrollTop=0;
        }
      }
      function click(name,fn) {
        const el=page.querySelector(`[data-do="${name}"]`);
        el.onclick=async()=>{
          el.disabled=true;
          try { await fn(el); } catch(err){fail(err)} finally {el.disabled=false}
        };
      }
      function form(name,fn) {
        const form=page.querySelector('form.'+name);
        form.onsubmit=async e=>{
          e.preventDefault();
          const values=Object.fromEntries(new FormData(form));
          const button=form.querySelector('[type=submit]');
          button.disabled=true;
          try {await fn(values)} catch(err){fail(err)} finally {button.disabled=false}
        };
      }
      function done(message) { if(active()) select(id,message); }
      if(id==='sound'||id==='display'){
        renderPreferences(page,id,prefs,weather,done);
        return;
      }
      if(id==='system'){
        page.innerHTML=`<h3>设备连接</h3><p>在小岛通信站查看局域网地址、复制链接或用手机扫码打开小岛。</p>
          <a class="mill-connect" href="/connect">设备连接 ↗</a>
          <h3>服务状态</h3><p data-health>正在检查服务…</p><small data-version></small>`;
        try{
          const response=await fetch('/api/ping',{cache:'no-store',signal:AbortSignal.timeout(4000)});
          const info=await response.json();
          if(!active())return;
          q('[data-health]').textContent=info.ok?'服务在线':'服务未响应';
          q('[data-version]').textContent='检测算法版本 '+info.algorithm_version;
        }catch{if(active())q('[data-health]').textContent='服务未响应'}
        return;
      }
      if(!api.isLoggedIn()){
        page.innerHTML=`<div class="mill-pass guest"><div>${avatar('raccoon')}</div>
          <div><b>欢迎来到风车事务所</b><p>登录后领取你的岛民身份卡</p></div></div>
          <form class="signin">${field('username','登录名','autocomplete="username" required maxlength="32"')}
          ${pwd('password','密码')}${submit('登录小岛')}</form>
          <small>与小岛医院共用账号。留声机和小岛环境无需登录。</small>`;
        form('signin',v=>api.login(v.username.trim(),v.password));
        return;
      }
      page.textContent='正在打开档案…';
      try {
        if(id==='log'){
          page.innerHTML=`<div class="mill-filters">${btn('login','登录日志')}${btn('action','操作日志')}${btn('guard','灯塔守护')}</div>
            <div class="mill-list"></div>${btn('more','更早的活动','hidden')}`;
          let request=0,group;
          const list=q('.mill-list'),more=q('[data-do=more]');
          async function load(type,offset=0){
            group=type;
            const current=++request;
            if(!offset) list.replaceChildren();
            more.hidden=true;
            status.textContent='';
            page.querySelectorAll('.mill-filters button').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.do===type)));
            try {
              const result=await api.office(`/activities?group=${type}&offset=${offset}`);
              if(!active()||current!==request)return;
              if(!result.items.length&&!offset)list.innerHTML='<p>还没有这类记录。</p>';
              let last=list.lastElementChild?.dataset.day;
              for(const item of result.items){
                const day=date(item.time);
                if(day!==last)list.insertAdjacentHTML('beforeend',`<h4>${day}</h4>`);
                const clock=new Date(item.time).toLocaleTimeString('zh-CN',{hour12:false});
                list.insertAdjacentHTML('beforeend',`<div data-day="${day}"><time>${clock}</time><span>${escape(item.label)}</span><small>${escape(item.device)}</small></div>`);
                last=day;
              }
              more.hidden=!result.more;
              more.onclick=()=>load(group,offset+30);
            }catch(error){if(current===request)fail(error)}
          }
          page.querySelectorAll('.mill-filters button').forEach(b=>b.onclick=()=>load(b.dataset.do));
          await load('login');
          return;
        }
        const {user:u,devices,stats:s}=await api.office();
        if(!active())return;
        if(id==='card'){
          const joined=new Date(u.create_time),today=new Date();
          const localDay=d=>Date.UTC(d.getFullYear(),d.getMonth(),d.getDate());
          const days=Math.max(1,1+(localDay(today)-localDay(joined))/86400000);
          page.innerHTML=`<section class="mill-pass"><div>${avatar(u.avatar)}</div><div>
            <small>岛民编号　IS-${String(u.id).padStart(5,'0')}</small>
            <b>${escape(u.nickname||u.username)}</b><p>${escape(u.signature||'今天也来岛上走走吧。')}</p>
            <small>${date(u.create_time)} 入岛</small></div></section>
            ${stats([['在岛天数',days],['检测次数',s.reports],['护理天数',s.days],['游戏局数',s.games]])}
            <small>游戏局数统计启用事务所后，登录时完成的对局。</small>
            <details><summary>编辑身份卡</summary>
              <form class="identity"><div class="mill-avatars">${Object.entries(avatars).map(([key,title])=>`<label>
              <input type="radio" name="avatar" value="${key}" ${key===u.avatar?'checked':''}>${avatar(key)}${title}</label>`).join('')}</div>
              ${field('nickname','岛民昵称',`maxlength="20" placeholder="${escape(u.username)}" value="${escape(u.nickname)}"`)}
              ${field('signature','个人签名',`maxlength="80" value="${escape(u.signature)}"`)}
              ${submit('保存身份卡')}</form></details>
            <div class="mill-card-foot">
            <small>最近登录　${time(s.last_login)}</small>
            ${btn('account','管理登录名和手机号 ›')}</div>`;
          form('identity',async v=>{await api.office('/card','PUT',v);done('身份卡已更新。')});
          click('account',()=>select('security'));
        }
        if(id==='security'){
          page.innerHTML=`<h3>${escape(u.username)}</h3><p>最近登录　${time(s.last_login)}</p>
            <details><summary>登录名与手机号</summary><form class="contact">
            ${field('username','登录名',`value="${escape(u.username)}" maxlength="20" required`)}
            ${field('phone','手机号（留空解绑）',`type="tel" maxlength="11" pattern="[0-9]{11}" value="${escape(u.phone)}"`)}
            ${submit('保存修改')}</form></details>
            <details><summary>修改密码</summary><form class="password">
            ${pwd('old_password','当前密码')}${pwd('new_password','新密码（6 至 20 位）',true)}
            ${pwd('repeat','再次输入新密码',true)}<p>修改后其他登录会话将失效。</p>${submit('更新密码')}</form></details>
            <h4>登录中的会话 · ${devices.length}</h4>
            ${devices.map(d=>`<div class="mill-device"><span>${escape(d.device)}${d.current?' · 当前':''}</span><small>${time(d.since)}</small></div>`).join('')}
            <div class="mill-actions">${btn('others','退出其他会话',devices.length<=1?'disabled':'')}${btn('logout','退出当前账号')}</div>`;
          form('contact',async v=>{
            const changes={};
            if(v.username.trim()!==u.username)changes.username=v.username.trim();
            if(v.phone!==(u.phone||''))changes.phone=v.phone;
            if(!Object.keys(changes).length)return done('资料没有变化。');
            if(changes.username&&changes.username.length<2)throw Error('新登录名至少 2 个字。');
            await api.editContact(changes);
            if(dialog.open&&selected===id)select(id,'账号资料已更新。');
          });
          form('password',async ({old_password,new_password,repeat})=>{
            if(repeat!==new_password)throw Error('两次输入的新密码不一致。');
            await api.changePassword({old_password,new_password});
            if(dialog.open&&selected===id)select(id,'密码已更新，其他会话已退出。');
          });
          click('logout',()=>harbor.depart());
          click('others',async()=>{
            if(!confirm('退出当前会话以外的所有登录？其他设备和独立会话需要重新登录。'))return;
            const result=await api.office('/logout-others','POST');
            done('已退出 '+result.count+' 个会话。');
          });
        }
        if(id==='data'){
          page.innerHTML=`${stats([['检测报告',s.reports],['护理日记',s.entries],['护理天数',s.days]])}
            <h4>导出我的记录</h4><small>下载 JSON 文件，含文字与数据，不含照片。</small>
            <div class="mill-actions">${btn('reports','导出检测报告')}${btn('diary','导出护理日记')}</div>
            <details class="mill-photos"><summary>管理照片</summary><div></div>${btn('next','查看更多','hidden')}</details>
            <details><summary>清理本地图片缓存</summary><p>仅释放当前页面已缓存的照片，保留原图和登录状态。</p>
              ${btn('clear','清理图片缓存')}</details>
            <details class="mill-danger"><summary>注销账号并删除个人数据</summary>
            <p>此操作不可撤销。将删除本账号、检测报告及照片、护理记录、计划、灯塔设置、活动日志和全部会话。已下载文件、独立备份及本机游戏积分会保留。</p>
            <form class="close-account">${pwd('password','当前密码')}${field('confirm','输入「注销我的账号」','required autocomplete="off"')}
            ${submit('确认注销')}</form></details>`;
          for(const kind of ['reports','diary'])click(kind,async()=>{
            const data=await api.office('/export/'+kind);
            if(!active())return;
            const link=document.createElement('a');
            link.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
            link.download=`island-${kind}-${u.id}.json`;
            link.click();setTimeout(()=>URL.revokeObjectURL(link.href),30000);
          });
          click('clear',()=>{if(confirm('清理当前页面的图片缓存？服务器原图会保留。')){api.clearPhotos();done('图片缓存已清理。')}});
          form('close-account',async v=>{
            if(v.confirm!=='注销我的账号')throw Error('请完整输入「注销我的账号」。');
            if(!confirm('最后确认：永久注销账号并删除全部在线个人数据？此操作无法撤销。'))return;
            await api.closeAccount(v.password);
            if(dialog.open)select('card','账号已注销。');
          });
          const gallery=q('.mill-photos'),grid=gallery.querySelector('div'),next=gallery.querySelector('button');
          let offset=0,loading=false;
          async function load(){
            if(loading)return;
            loading=true; next.hidden=true;
            try{
              const result=await api.office('/photos?offset='+offset);
              if(!active())return;
              if(!offset&&!result.items.length)grid.textContent='还没有保存照片。';
              for(const item of result.items){
                const report=item.source==='report';
                const tile=document.createElement('article');
                tile.innerHTML=`<img alt="${report?'检测':'日记'}照片"><small>${date(item.stamp)}</small><button>删除${report?'检测':'日记'}照片</button>`;
                grid.append(tile);
                const image=tile.querySelector('img');
                (report?api.imageUrl(item.id):api.careImageUrl(item.id)).then(url=>image.src=url).catch(()=>image.alt='图片不可用');
                tile.querySelector('button').onclick=async e=>{
                  const message=report?'删除这张检测原图、分析图片及日记中的照片引用？报告分数和日记文字会保留。':'删除这张日记照片？日记文字会保留。';
                  if(!confirm(message+'图片无法恢复。'))return;
                  e.target.disabled=true;
                  try{
                    await api.office(`/photos/${item.source}/${item.id}?confirm=删除照片`,'DELETE');
                    api.clearPhotos();done('照片已删除。');
                  }catch(error){fail(error);e.target.disabled=false}
                };
              }
              offset+=result.items.length;next.hidden=!result.more;
            }catch(error){fail(error)}finally{loading=false}
          }
          gallery.ontoggle=()=>{if(gallery.open&&!offset)load()};
          next.onclick=load;
        }
      } catch(error) {
        if(!active())return;
        fail(error);page.innerHTML=btn('retry','重新读取');
        click('retry',()=>select(id));
      }
    }
  };

  window.openWindmill.avatar=id=>avatar(Object.hasOwn(avatars,id)?id:'raccoon');

  function renderPreferences(page,id,prefs,weather,done){
    const {settings:s}=prefs;
    const toggle=(key,title)=>`<label class="mill-switch">${title}<input name="${key}" type="checkbox" role="switch" ${s[key]?'checked':''}></label>`;
    const select=(key,title,options,current=s[key])=>`<label class="mill-switch">${title}<select name="${key}">
      ${Object.entries(options).map(([value,text])=>`<option value="${value}" ${String(current)===value?'selected':''}>${text}</option>`).join('')}</select></label>`;
    if(id==='sound'){
      page.innerHTML=`<h3>海风与琴声</h3><p>为这台设备调一段小岛背景音。</p>
      ${toggle('music','背景音乐')}${toggle('sea','海浪')}${toggle('wind','风声')}${toggle('gulls','海鸥')}
      ${toggle('storm','雨声与雷声')}
      <label class="mill-volume">总音量 <output>${s.volume}%</output>
      <input name="volume" type="range" min="0" max="100" value="${s.volume}"></label>`;
    }else{
      page.innerHTML=`${select('climate','默认天气',{auto:'自动切换',sunny:'晴天',rainy:'雨天',sunset:'晚霞',night:'星夜'},weather.current())}
      ${select('interval','自动切换间隔',{45:'45 秒',90:'90 秒',180:'3 分钟',300:'5 分钟'})}
      ${toggle('motion','场景动画')}${toggle('voyage','登岛与离岛动画')}${select('quality','画面质量',{high:'高',medium:'中',low:'低'})}
      <p>调整首页、事务所与游乐岛的显示效果。低画质可减轻电脑负担。</p>`;
    }
    page.insertAdjacentHTML('beforeend',`<small>更改会自动保存在当前浏览器。</small>${btn('reset','恢复声音和环境默认值')}`);
    page.oninput=e=>{
      const el=e.target;
      if(el.name==='climate')weather.set(el.value);
      else {
        const value=el.type==='checkbox'?el.checked:['interval','volume'].includes(el.name)?Number(el.value):el.value;
        if(el.name==='volume')page.querySelector('output').textContent=value+'%';
        if(el.name)prefs.save({[el.name]:value});
      }
    };
    page.querySelector('button').onclick=()=>{
      if(confirm('恢复默认天气、动画、画质和声音设置？')){
        prefs.reset();weather.set('auto');done('已恢复默认设置。');
      }
    };
  }
})();
