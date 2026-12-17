// One ticket desk for the island, the windmill and the clinic.
function createHarbor(){
  const api=detectApi(),prefs=window.IsleSettings;
  const scene=buildHarbor();
  addMarker('harbor','岛民码头',-1.68,5.91,1.22);
  const marker=root.querySelector('.district-marker.harbor');
  const panel=document.createElement('dialog');
  panel.className='harbor-panel';
  root.appendChild(panel);
  const notice=document.createElement('div');
  notice.className='harbor-welcome';notice.setAttribute('role','status');notice.hidden=true;
  root.appendChild(notice);
  let journey=null,focus=0,busy=false,noticeTimer=0,guestArrival=false;
  let away=false;
  const displayName=()=>api.getUser()?.username||'岛民';
  const allowed=()=>prefs.settings.voyage&&prefs.settings.motion&&!matchMedia('(prefers-reduced-motion: reduce)').matches;
  const route=`<svg viewBox="0 0 90 24" width="90" height="24" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true">
    <path d="M0 14h26m37 0h26" stroke-dasharray="3 4"/>
    <path d="M33 12h24l-4 6H37zM39 12V6h12v6M45 6V2M33 21q3-3 6 0t6 0 6 0 6 0" stroke-linejoin="round"/></svg>`;
  const q=s=>panel.querySelector(s);
  const button=(id,text)=>`<button type="button" data-port="${id}">${text}</button>`;
  function updateMarker(){
    marker.title=api.isLoggedIn()?'查看通行证、切换账号或离岛':'登录或注册岛民账号';
    marker.setAttribute('aria-label','岛民码头，'+marker.title);
  }
  function show(mode,label){
    clearTimeout(noticeTimer);notice.hidden=true;
    root.dataset.harbor=mode;
    panel.setAttribute('aria-label',label);
    if(!panel.open)panel.showModal();
  }
  function home(){
    focus=0;away=false;journey=null;delete root.dataset.harbor;
    if(panel.open)panel.close();
    panel.replaceChildren();
    draw();
  }
  function welcome(){
    notice.textContent=api.isLoggedIn()?'欢迎回来，'+displayName():'欢迎来到肌肤小岛';
    notice.hidden=false;
    noticeTimer=setTimeout(()=>{notice.hidden=true},2800);
  }
  function ticket(mode=api.isLoggedIn()?'pass':'login'){
    const signed=api.isLoggedIn(),register=mode==='register',switching=mode==='switch';
    const title=signed?'岛民通行证':register?'注册岛民':switching?'切换岛民':'登岛船票';
    focus=1;
    panel.innerHTML=`<section class="harbor-ticket">
      <header><span>SKIN ISLE　/　岛民码头</span>
        <button type="button" data-port="close" aria-label="返回小岛">×</button>
        <div class="sailing-route">海岸 ${route} 肌肤小岛</div>
      </header>
      <div class="ticket-content"><h2>${title}</h2>
      ${signed?`<div class="ticket-pass"><span aria-hidden="true"></span><div><b></b><small>正式岛民 · 已登岛</small></div></div>
        <p>切换账号将退出当前账号。你的检测记录和护理日记仍会保留。</p>
        ${button('switch','切换岛民')}${button('leave','乘船离岛')}`:
        `<form>
        ${switching?'<p>已退出上一账号，请用另一个账号登岛。</p>':''}
        <label>岛民账号<input name="username" required maxlength="${register?6:32}" autocomplete="username" placeholder="${register?'1 至 6 个字符':'输入账号'}"></label>
        <label>密码<input type="password" name="password" minlength="${register?6:1}" maxlength="${register?20:64}" required autocomplete="${register?'new-password':'current-password'}" placeholder="${register?'6 至 20 位':'输入密码'}"></label>
        ${register?'<label>确认密码<input type="password" name="repeat" required maxlength="20" autocomplete="new-password" placeholder="再输入一次密码"></label>':''}
        <div class="port-message" role="alert"></div>
        <button type="submit">${register?'注册并登岛':'登录并登岛'}</button>
        <div class="ticket-links">${register?button('login','已有账号，去登录'):button('register','注册账号')}${button('guest','游客体验')}</div>
        </form>`}
      </div><footer><span>ISLE　·　01</span>${button('replay','重看登岛动画 ↗')}</footer></section>`;
    if(signed){
      const name=displayName();
      q('.ticket-pass b').textContent=name;
      const portrait=q('.ticket-pass span');
      portrait.textContent=Array.from(name)[0];
      if(window.openWindmill?.avatar){
        const owner=api.getUser();
        api.office().then(({user})=>{
          if(!portrait.isConnected||api.getUser()!==owner)return;
          portrait.innerHTML=window.openWindmill.avatar(user.avatar);
          q('.ticket-pass b').textContent=user.nickname||name;
          q('.ticket-pass small').textContent='账号 '+name+' · 已登岛';
        }).catch(()=>{ /* The session name is sufficient while the office is offline. */ });
      }
    }else q('form').onsubmit=async e=>{
      e.preventDefault();
      if(busy)return;
      const form=e.currentTarget,fields=form.elements,status=q('.port-message');
      const username=fields.username.value.trim(),password=fields.password.value;
      if(!username){status.textContent='请输入岛民账号。';return}
      if(register&&fields.repeat.value!==password){status.textContent='两次输入的密码不一致。';return}
      busy=true;
      for(const el of panel.querySelectorAll('input,button'))el.disabled=true;
      status.textContent=register?'正在办理通行证…':'正在核对船票…';
      try{
        await (register?api.register(username,password):api.login(username,password));
      }catch(error){
        status.textContent=api.friendly(error);return;
      }finally{
        busy=false;
        for(const el of panel.querySelectorAll('input,button'))el.disabled=false;
      }
      if(guestArrival){guestArrival=false;home();welcome()}
      else sail('arrive');
    };
    show('ticket',title);
    (q('input')||q('[data-port=switch]')).focus();
    draw();
  }
  function complete(reveal=false){
    const cause=journey?.cause;
    if(!cause)return;
    journey=null;
    if(cause==='leave'||cause==='switch'){
      guestArrival=false;away=true;
      ticket(cause==='switch'?'switch':'login');
    }else{
      if((cause==='intro'||cause==='replay')&&!api.isLoggedIn()){
        guestArrival=true;
        if(cause==='intro'){
          ticket('login');
          return;
        }
      }
      home();
      if(reveal){
        root.classList.add('port-arrived');
        setTimeout(()=>root.classList.remove('port-arrived'),700);
      }
      if(cause==='arrive')welcome();
    }
  }
  function sail(cause){
    const leaving=cause==='leave'||cause==='switch';
    focus=0;away=false;
    const duration=leaving?4000:6500;
    journey={cause,leaving,duration,start:performance.now()};
    if(!allowed()&&cause!=='replay'){
      complete();return;
    }
    prefs.chime(leaving);
    panel.innerHTML=`<div class="voyage">
      ${button('skip','跳过动画　›')}
      <div class="voyage-copy"><small>${route} SKIN ISLE</small><h1></h1><p></p></div>
      <div class="voyage-track"><i></i></div>
    </div>`;
    show('voyage',leaving?'乘船离岛':'乘船登岛');
    q('[data-port=skip]').focus({preventScroll:true});
    draw();
    // Explicit replay can run when ambient motion is paused.
    if(!playing){
      const current=journey;
      function replay(){
        if(journey!==current||playing)return;
        draw();requestAnimationFrame(replay);
      }
      requestAnimationFrame(replay);
    }
  }
  function frame(){
    const t=oceanUniforms.uTime.value;
    if(!journey){scene.frame(1,t,false,focus,away);return}
    const {start,duration,leaving}=journey;
    const progress=Math.min(1,(performance.now()-start)/duration);
    if(progress>=1){complete(true);return}
    const final=leaving?progress>.58:progress>.54;
    if(journey.final!==final){
      journey.final=final;
      q('h1').textContent=leaving?(final?'期待再次相见':'乘船离岛'):
        final?(api.isLoggedIn()?'欢迎回来，'+displayName():'欢迎来到肌肤小岛'):'肌肤小岛';
      q('p').textContent=leaving?'今天的护理旅程结束了。':final?'船已靠岸，开始今天的岛上时光。':'今天，也要好好照顾自己。';
    }
    q('.voyage-track i').style.transform='scaleX('+progress+')';
    scene.frame(leaving?1-progress:progress,t,leaving,0);
  }
  function depart(switching=false){
    if(!api.isLoggedIn()||journey||busy)return;
    if(districtDialog.open)districtDialog.close();
    if(root.dataset.insideClinic==='true')root.querySelector('.interior-exit').click();
    // logout clears local credentials synchronously, before the first departure frame.
    focus=0;
    api.logout();
    sail(switching?'switch':'leave');
  }
  panel.onclick=e=>{
    const id=e.target.closest('[data-port]')?.dataset.port;
    if(!id||busy)return;
    if(id==='skip')complete();
    if(id==='close'||id==='guest')home();
    if(id==='register'||id==='login')ticket(id);
    if(id==='switch'||id==='leave')depart(id==='switch');
    if(id==='replay')sail('replay');
  };
  panel.oncancel=e=>{
    e.preventDefault();
    if(!busy){if(journey)complete();else home()}
  };
  window.addEventListener('faceapp-session-change',()=>{
    updateMarker();
    if(!api.isLoggedIn()){
      notice.hidden=true;
      notice.textContent='';
    }
    if(focus&&!busy)ticket();
  });
  window.addEventListener('island-options',()=>{if(journey&&!allowed())complete()});
  window.addEventListener('pagehide',()=>{if(journey)home()});
  function start(){
    updateMarker();
    const canvas=renderer.domElement;
    let tap=null;
    canvas.addEventListener('pointerdown',e=>{
      tap=!root.dataset.viewing&&e.isPrimary&&e.button===0?{x:e.clientX,y:e.clientY,id:e.pointerId}:null;
    });
    canvas.addEventListener('pointermove',e=>{
      if(tap&&Math.hypot(e.clientX-tap.x,e.clientY-tap.y)>5)tap=null;
      if(!e.buttons)canvas.style.cursor=!root.dataset.viewing&&scene.hit(e)?'pointer':'';
    });
    canvas.addEventListener('pointercancel',()=>{tap=null});
    canvas.addEventListener('pointerup',e=>{
      if(tap?.id===e.pointerId&&Math.hypot(e.clientX-tap.x,e.clientY-tap.y)<=5&&scene.hit(e))marker.click();
      tap=null;
    });
    // Consume the entry-page request once. Refresh, history and scene links go straight to the island.
    const url=new URL(location.href);
    const params=url.searchParams;
    if(params.get('arrival')!=='boat')return;
    params.delete('arrival');
    history.replaceState(history.state,'',url);
    const nav=performance.getEntriesByType('navigation')[0];
    if(document.documentElement.dataset.guard||districtDialog.open||root.dataset.insideClinic==='true'||
       ['care','clinic','office','guard','game','scene','feature','open'].some(k=>params.has(k))||
       nav?.type==='reload'||nav?.type==='back_forward')return;
    sail('intro');
  }
  return {start,frame,ticket,depart};
}
