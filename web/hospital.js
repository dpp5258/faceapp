// Shared desktop workspace for the scan station and the records desk.
let hospitalRecords=[];
let activeClinic=null;
function detectApi(){return window.SkinIsland.detectApi}
function stopHospitalScan(){
  activeClinic?.dispose();
  activeClinic=null;
}
districtDialog.addEventListener('close',stopHospitalScan);
const clinicMetrics=[
  ['skin_score','综合分'],['acne_score','痘痘'],['pore_score','毛孔'],
  ['redness_score','泛红'],['uniform_score','均匀度']
];
const clinicNumber=value=>Number.isFinite(value)?value.toFixed(1):'—';
function clinicScores(record){
  return `<dl class="clinic-scores">${clinicMetrics.map(([key,name])=>
    `<div><dt>${name}</dt><dd>${clinicNumber(record[key])}</dd></div>`).join('')}</dl>`;
}
function clinicComparable(a,b){
  const valid=r=>r&&!r.is_demo&&['ok','ai_failed'].includes(r.data_status)&&r.quality_flag==='ok'
    &&clinicMetrics.every(([k])=>Number.isFinite(r[k]));
  return Boolean(valid(a)&&valid(b)&&['algorithm_version','analysis_edge','frame_count','capture_source']
    .every(k=>a[k]!=null&&a[k]===b[k]));
}
function clinicDiff(a,b){
  const n=Number((a-b).toFixed(1));
  return n===0?'持平':(n>0?'+':'')+n.toFixed(1);
}
function clinicIcon(name){
  const paths={
    scan:'M3 9V4h5m8 0h5v5M3 15v5h5m8 0h5v-5M3 12h18M9 8h.1m6 0h.1M9 16q3 3 6 0',
    camera:'M3 7h4l2-3h6l2 3h4v13H3zM16 13a4 4 0 1 1-8 0 4 4 0 0 1 8 0',
    upload:'M12 16V3m-5 5 5-5 5 5M3 15v6h18v-6',
    compare:'M4 4h6v16H4zM14 9h6v11h-6z',
    sun:'M12 2v2m0 16v2M2 12h2m16 0h2M5 5l2 2m10 10 2 2M5 19l2-2M17 7l2-2M17 12a5 5 0 1 0-10 0 5 5 0 1 0 10 0',
    face:'M5 10a7 7 0 0 1 14 0c0 6-3 11-7 11S5 16 5 10ZM9 10h.1m5.9 0h.1M10 15q2 2 4 0',
    clear:'M10 3l2.4 6.6L19 12l-6.6 2.4L10 21l-2.4-6.6L1 12l6.6-2.4L10 3ZM19 2v6m-3-3h6',
  };
  return paths[name]?`<svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[name]}"/></svg>`:careIcon(name);
}
function openHospital({initialTab='observe',focusRecord,trendState,afterLogin}={}){
  stopHospitalScan();closeRestChat();
  const api=detectApi(),dialog=districtDialog,content=dialog.querySelector('.district-content');
  dialog.classList.remove('skin-form-mode','mill-mode');
  dialog.classList.add('hospital-mode','in-clinic');
  dialog.setAttribute('aria-label','小岛医院');
  dialog.querySelector('.district-close').textContent='返回诊室';
  const tabs=[['observe','皮肤检测','scan'],['records','检测记录','profile'],['trend','变化趋势','chart'],['compare','两次对比','compare']];
  content.innerHTML=`<div class="clinic-shell">
    <header class="clinic-header"><div class="clinic-wordmark"><span>✚</span><div>小岛医院<small>ISLAND CLINIC</small></div></div>
      <nav class="clinic-nav" aria-label="医院服务">${tabs.map(([id,label,icon])=>
        `<button type="button" data-clinic-tab="${id}">${clinicIcon(icon)}${label}</button>`).join('')}</nav>
      <div class="detect-account"></div></header>
    <div class="clinic-body"></div></div>`;
  const q=selector=>content.querySelector(selector),body=q('.clinic-body');
  let selected=initialTab,scan=null,archive=null,version=0,errorNote='';
  const controller={dispose(){
    version++;scan?.dispose();
    window.removeEventListener('faceapp-session-change',sessionChanged);
    if(q('.clinic-shell'))content.replaceChildren();
    dialog.classList.remove('hospital-mode','in-clinic');
  }};
  activeClinic=controller;
  const current=()=>activeClinic===controller&&dialog.open;
  function account(){
    const box=q('.detect-account');
    box.replaceChildren();
    if(!api.isLoggedIn()){box.textContent='游客';return}
    box.innerHTML='<b></b><button class="detect-logout" type="button">退出</button>';
    box.querySelector('b').textContent=api.getUser()?.username||'已登录';
    box.querySelector('button').onclick=()=>harbor.depart();
  }
  function login(container){
    container.innerHTML=`<form class="detect-login"><h3>登录后${selected==='observe'?'开始检测':'查看个人记录'}</h3>
      <div class="login-row"><label>岛民账号<input class="detect-username" name="username" autocomplete="username" required maxlength="32" placeholder="输入账号"></label>
      <label>密码<input class="detect-password" type="password" name="password" autocomplete="current-password" required maxlength="64" placeholder="输入密码"></label></div>
      <p role="alert"></p><button type="submit" class="clinic-primary detect-login-button">登录</button>
      <button type="button" class="clinic-link" data-register>没有账号？去码头注册 ↗</button></form>`;
    const form=container.querySelector('form'),status=form.querySelector('[role=alert]');
    status.textContent=errorNote;
    form.querySelector('[data-register]').onclick=()=>{
      dialog.close();root.querySelector('.interior-exit').click();harbor.ticket('register');
    };
    form.onsubmit=async e=>{
      e.preventDefault();
      const button=form.querySelector('[type=submit]');
      if(button.disabled)return;
      button.disabled=true;status.textContent='正在登录…';
      try{await api.login(form.elements.username.value.trim(),form.elements.password.value)}
      catch(error){status.textContent=api.friendly(error);button.disabled=false}
    };
  }
  let signed=api.isLoggedIn();
  function sessionChanged(){
    if(!current()||signed===api.isLoggedIn())return;
    signed=api.isLoggedIn();archive=null;
    if(!signed){
      scan?.dispose();scan=null;
      errorNote='登录已过期，请重新登录。';
    }else{
      errorNote='';
      if(afterLogin){dialog.close();afterLogin();return}
    }
    account();choose(selected);
  }
  function choose(id){
    if(!current())return;
    scan?.stopCamera();
    selected=id;const renderId=++version;
    const active=()=>current()&&version===renderId;
    for(const tab of content.querySelectorAll('[data-clinic-tab]')){
      tab.setAttribute('aria-pressed',String(tab.dataset.clinicTab===id));
    }
    body.replaceChildren();body.scrollTop=0;
    if(id==='observe'){
      if(!scan)scan=createClinicScanner(api,current,()=>{
        archive=null;
        root.dispatchEvent(new Event('skin-record-updated'));
        if(selected!=='observe')choose(selected);
      });
      body.append(scan.panel);scan.refresh(login);
      return;
    }
    if(!api.isLoggedIn()){
      body.innerHTML=`<section class="clinic-empty"><div>${clinicIcon('profile')}</div><h2>你的检测档案</h2>
        <p>登录后可以查看以往报告、跟踪分数变化，或选择两次检测进行对比。</p><div data-auth></div></section>`;
      login(q('[data-auth]'));return;
    }
    if(id==='trend'){
      clinicTrend(body,api,trendState);return;
    }
    if(!archive){
      const fresh=createClinicArchive(api,choose,()=>archive===fresh&&current()&&api.isLoggedIn(),focusRecord);
      archive=fresh;
    }
    archive.render(body,id,active);
  }
  for(const b of content.querySelectorAll('[data-clinic-tab]'))b.onclick=()=>choose(b.dataset.clinicTab);
  if(!dialog.open)dialog.showModal();
  window.addEventListener('faceapp-session-change',sessionChanged);
  account();choose(initialTab);
}


function createClinicScanner(api,current,onSaved){
  const panel=document.createElement('section');
  panel.className='clinic-observe';
  panel.innerHTML=`<div class="clinic-intro"><div><h2>皮肤检测台</h2><p>用一张清晰的正脸照，记录今天的皮肤状态。</p></div>
    <ol class="clinic-steps"><li>选择照片</li><li>上传分析</li><li>查看报告</li></ol></div>
    <div class="clinic-workspace"><section class="clinic-photo-panel">
      <div class="clinic-photo">
        <div class="clinic-placeholder">
          <svg width="186" height="166" viewBox="0 0 186 166" aria-hidden="true">
            <circle cx="93" cy="83" r="72" fill="#b4ddcc"/><circle cx="93" cy="83" r="66" fill="#f7f0d7"/>
            <path fill="#245d58" d="M42 94V69C42 1 144 1 144 69v25q0 18-15 20H57Q42 112 42 94Z"/>
            <path fill="#50a697" d="M43 127Q93 91 143 127Q95 171 43 127"/>
            <path fill="#eeac7d" d="M79 101v19q14 18 28 0v-19Z"/>
            <g fill="#ffd0a1"><circle cx="55" cy="81" r="9"/><circle cx="131" cy="81" r="9"/>
            <path d="M56 65Q90 62 104 39Q112 58 130 65V83C124 133 62 133 56 83Z"/></g>
            <g fill="none" stroke="#255652" stroke-linecap="round" stroke-width="4"><path d="M76 75v4m34-4v4m-23 19q6 5 12 0"/>
            <path stroke="#388e7f" d="M18 53V22h30m90 0h30v31M18 113v31h30m90 0h30v-31"/></g>
            <path stroke="#f58e76" stroke-width="6" stroke-linecap="round" d="M68 89h7m36 0h7"/>
            <path d="M21 86H165" stroke="#32b6aa" stroke-width="2" stroke-dasharray="5 4"/>
          </svg>
          <strong>点击或拖入正脸照</strong><small>JPG、PNG 或 WebP · 最大 24 MB</small>
        </div>
        <img class="clinic-preview" alt="检测照片预览" hidden><video muted autoplay playsinline hidden></video>
        <div class="clinic-scan-line" hidden></div>
      </div>
      <div class="clinic-sources">
        <input type="file" accept="image/jpeg,image/png,image/webp" class="clinic-file" hidden>
        <button type="button" class="clinic-file-button">${clinicIcon('upload')}本地上传</button>
        <button type="button" data-camera>${clinicIcon('camera')}相机拍摄</button>
        <button type="button" data-shoot hidden>拍摄照片</button><button type="button" data-cancel hidden>取消</button>
      </div>
    </section><section class="clinic-controls">
      <div class="clinic-guidance"><div class="clinic-guide-top"><h3>拍摄准备</h3>
        <a class="clinic-pro" href="./detect/?from=clinic" title="在专业检测页检查照片质量或使用辅助连拍">专业检测 ↗</a></div>
      <ul>${[['sun','光线均匀','面向光源，避免逆光和强阴影'],['face','正脸入镜','平视镜头，露出额头和双颊'],['clear','保留原貌','关闭美颜和滤镜，避免遮挡']].map(([icon,name,hint])=>
        `<li>${clinicIcon(icon)}<div><b>${name}</b><small>${hint}</small></div></li>`).join('')}</ul>
      <div class="clinic-features">${clinicMetrics.slice(1).map(([,name])=>`<span>${name}</span>`).join('')}</div></div>
      <div class="clinic-report" hidden aria-live="polite"></div>
      <div data-auth></div><p class="clinic-error" role="alert"></p>
      <div class="clinic-progress" role="status" hidden></div>
      <button class="clinic-primary clinic-start" type="button" disabled>开始检测</button>
      <small class="clinic-privacy">点击开始检测后才会上传照片。删除记录会一并删除原图。结果仅供日常观察参考。</small>
    </section></div>`;
  const q=s=>panel.querySelector(s);
  const file=q('.clinic-file'),video=q('video'),preview=q('img'),photo=q('.clinic-photo'),error=q('.clinic-error');
  const start=q('.clinic-start'),report=q('.clinic-report'),progress=q('.clinic-progress');
  const upload=q('.clinic-file-button'),camera=q('[data-camera]'),shoot=q('[data-shoot]'),cancel=q('[data-cancel]');
  let releaseCamera;
  let picture=null,url='',stream=null,run=0,dead=false,busy=false,timer=0,opening=false;
  function refresh(login){
    if(login){
      const auth=q('[data-auth]');auth.replaceChildren();
      if(!api.isLoggedIn())login(auth);
    }
    const capturing=opening||!!stream;
    q('.clinic-pro').hidden=busy||capturing;
    preview.hidden=!picture||capturing;
    video.hidden=!stream;
    q('.clinic-placeholder').hidden=!!picture||!!stream;
    camera.hidden=upload.hidden=capturing;
    camera.disabled=upload.disabled=busy;
    cancel.hidden=!capturing;shoot.hidden=!stream;
    photo.classList.toggle('can-pick',!capturing&&!busy);
    q('.clinic-scan-line').hidden=!busy;
    progress.hidden=!busy;
    start.hidden=!api.isLoggedIn()||!report.hidden||capturing;
    start.disabled=!picture||busy||!api.isLoggedIn();
    start.textContent=busy?'正在分析…':'开始检测';
    q('.clinic-guidance').hidden=!report.hidden;
    q('.clinic-privacy').hidden=!api.isLoggedIn();
    for(const [i,el] of Array.from(q('.clinic-steps').children).entries())el.classList.toggle('active',i<=(busy?1:report.hidden?0:2));
  }
  function stopCamera(){
    if(!stream&&!opening)return;
    run++;opening=false;error.textContent='';stream?.getTracks().forEach(track=>track.stop());stream=null;
    video.srcObject=null;
    releaseCamera?.();releaseCamera=null;refresh();
  }
  async function select(blob){
    if(!blob||busy||dead)return;
    stopCamera();error.textContent='';
    const seq=++run;
    if(!['image/jpeg','image/png','image/webp'].includes(blob.type)||blob.size>24*1024*1024){
      error.textContent='请选择 24 MB 以内的 JPG、PNG 或 WebP 照片。';return;
    }
    const image=new Image(),local=URL.createObjectURL(blob);
    try{
      image.src=local;await image.decode();
      if(dead||seq!==run)return;
      if(url)URL.revokeObjectURL(url);
      url=local;picture=blob;preview.src=url;report.hidden=true;report.replaceChildren();refresh();
    }catch{if(seq===run)error.textContent='照片打不开，请重新选择。'}
    finally{if(local!==url)URL.revokeObjectURL(local)}
  }
  file.onchange=()=>{select(file.files[0]);file.value=''};
  upload.onclick=()=>file.click();
  photo.onclick=()=>{if(photo.classList.contains('can-pick'))file.click()};
  photo.ondragover=e=>{e.preventDefault();photo.classList.add('over')};
  photo.ondragleave=()=>photo.classList.remove('over');
  photo.ondrop=e=>{e.preventDefault();photo.ondragleave();select(e.dataTransfer.files[0])};
  camera.onclick=async()=>{
    if(!navigator.mediaDevices?.getUserMedia){error.textContent='当前地址无法访问相机，请使用本机地址或上传照片。';return}
    if(document.documentElement.dataset.guard==='locked')return;
    const seq=++run;opening=true;report.hidden=true;refresh();error.textContent='等待相机权限…';
    try{
      releaseCamera=FaceCamera.claim('皮肤检测');
      const source=await navigator.mediaDevices.getUserMedia({video:{facingMode:'user',width:{ideal:1280}},audio:false});
      if(dead||seq!==run){source.getTracks().forEach(t=>t.stop());return}
      source.getVideoTracks()[0].addEventListener('ended',()=>{
        if(stream===source){stopCamera();error.textContent='摄像头已断开，请重新连接。'}
      },{once:true});
      stream=source;video.srcObject=stream;error.textContent='';opening=false;refresh();
      await video.play();
    }catch{
      if(seq!==run)return;
      stopCamera();error.textContent='相机不可用，请检查权限或选择本地上传。';
    }
  };
  cancel.onclick=()=>{stopCamera();error.textContent=''};
  shoot.onclick=()=>{
    if(!video.videoWidth||video.readyState<2)return;
    const canvas=document.createElement('canvas');
    canvas.width=video.videoWidth;canvas.height=video.videoHeight;
    canvas.getContext('2d').drawImage(video,0,0);
    stopCamera();const seq=run;
    canvas.toBlob(blob=>{
      if(seq!==run||dead)return;
      if(blob)select(new File([blob],'camera.jpg',{type:'image/jpeg'}));
      else error.textContent='照片未保存，请重新拍摄。';
    },'image/jpeg',.94);
  };
  start.onclick=async()=>{
    if(!picture||busy||!api.isLoggedIn())return;
    const seq=++run,started=performance.now();
    busy=true;error.textContent='';refresh();
    function tick(){progress.textContent='正在上传并分析 · '+Math.floor((performance.now()-started)/1000)+' 秒'}
    tick();timer=setInterval(tick,500);
    try{
      const {data}=await api.assess(picture,{source:'pc'});
      if(dead||seq!==run||!current())return;
      report.hidden=false;
      report.innerHTML='<h3>检测完成</h3>'+clinicScores({...data,...data.metrics})+
        '<a class="clinic-primary detect-report-open">打开分析报告 →</a><button class="clinic-link">再测一次</button>';
      report.querySelector('a').href=api.summaryUrl(data.id,'records');
      report.querySelector('button').onclick=()=>{report.hidden=true;refresh()};
      onSaved();
    }catch(err){if(!dead)error.textContent=api.friendly(err)}
    finally{clearInterval(timer);busy=false;if(!dead)refresh()}
  };
  const visibility=()=>{if(document.hidden)stopCamera()};
  window.addEventListener('pagehide',stopCamera);
  document.addEventListener('visibilitychange',visibility);
  return {panel,refresh,stopCamera,dispose(){
    dead=true;run++;clearInterval(timer);stopCamera();
    if(url)URL.revokeObjectURL(url);
    window.removeEventListener('pagehide',stopCamera);
    document.removeEventListener('visibilitychange',visibility);
  }};
}
