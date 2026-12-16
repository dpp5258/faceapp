// Use the island's existing orbit camera. The viewing session is temporary:
// the regular framing and any saved widget state survive a full tour.
let panorama;
function setupPanorama(){
  const scenery=document.createElement('button');
  scenery.type='button';scenery.className='view-enter';
  const icon=path=>`<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${path}"/></svg>`;
  scenery.innerHTML=icon('M3 9V4h5m8 0h5v5M3 15v5h5m8 0h5v-5M5 16l5-7 3 4 2-2 4 5M16 7h.01')+'观景模式';
  const bar=document.createElement('section');
  bar.className='view-strip';
  bar.setAttribute('aria-label','观景控制');
  bar.innerHTML=`<div class="view-weather" role="group" aria-label="切换天气"></div>
    <button type="button" data-tour aria-pressed="false"></button>
    <button type="button" data-full></button>
    <button type="button" data-return>${icon('M10 5H4v14h6M8 12h13m-5-5 5 5-5 5')}退出观景</button>
    <span role="status" aria-live="polite"></span>`;
  root.append(scenery,bar);
  const tour=bar.querySelector('[data-tour]'),full=bar.querySelector('[data-full]');
  const leave=bar.querySelector('[data-return]'),notice=bar.querySelector('[role=status]');
  islandWeather.attachViewer(bar.querySelector('.view-weather'));
  const ui=[...root.querySelectorAll(':scope > :is(.brand,.status,.district-marker,.skin-overview,.skin-actions,.tools,.island-climate,.view-enter)')];
  let original=null,slide=null,frame=0,last=0,mix=0,auto=false,timer=0,ownedFull=false;
  const active=()=>!!original;
  const cameraState=()=>({yaw,pitch,distance,mix});
  const nearest=angle=>yaw+Math.atan2(Math.sin(angle-yaw),Math.cos(angle-yaw));
  function move(target){
    slide={from:cameraState(),to:{...target,yaw:nearest(target.yaw)},start:performance.now()};
    if(reduceMotion||!playing){
      ({yaw,pitch,distance,mix}=target);
      slide=null;
      draw();
    }else startFrame();
  }
  function startFrame(){
    if(!frame){last=performance.now();frame=requestAnimationFrame(step)}
  }
  function step(now){
    frame=0;
    if(!root.isConnected)return;
    if(slide){
      const progress=Math.min(1,Math.max(0,(now-slide.start)/760));
      const f=progress*progress*(3-2*progress);
      const value=k=>slide.from[k]*(1-f)+slide.to[k]*f;
      yaw=value('yaw');pitch=value('pitch');distance=value('distance');mix=value('mix');
      if(progress===1)slide=null;
    }else if(auto&&!document.hidden&&!document.documentElement.dataset.guard&&!document.querySelector('dialog[open]')){
      yaw+=Math.max(0,Math.min(100,now-last))*Math.PI*2/105000;
    }
    last=now;
    if(!playing||!slide&&!auto)draw();
    if(slide||auto)frame=requestAnimationFrame(step);
  }
  function cruise(on){
    auto=on;
    tour.setAttribute('aria-pressed',String(on));
    tour.innerHTML=on?icon('M8 6v12m8-12v12')+'暂停巡游':icon('M9 9v6l6-3zM5 7c-5 2-4 9 5 10m-3-3 3 3-3 3M19 17c5-2 4-9-5-10m3 3-3-3 3-3')+'自动巡游';
    if(on)startFrame();
  }
  function wake(){
    if(!active())return;
    clearTimeout(timer);
    delete root.dataset.viewIdle;
    timer=setTimeout(()=>{
      if(!active()||bar.querySelector(':focus-visible'))return;
      root.dataset.viewIdle='true';
    },3000);
  }
  function enter(){
    if(active()||root.dataset.harbor||root.dataset.insideClinic==='true'||document.querySelector('dialog[open]'))return;
    original=slide?.to||cameraState();
    root.dataset.viewing='true';
    ui.forEach(node=>node.inert=true);
    bar.inert=false;scenery.blur();
    cruise(false);wake();
    move({yaw,pitch:.68,distance:25.8,mix:1});
  }
  async function toggleFull(){
    notice.textContent='';
    try{
      if(document.fullscreenElement){
        ownedFull=false;
        await document.exitFullscreen();
      }else{
        // Keep the privacy dialogs and notifications inside fullscreen.
        await document.documentElement.requestFullscreen();
        ownedFull=true;
      }
    }catch{notice.textContent='浏览器未允许全屏，仍可继续观景。'}
  }
  function syncFull(){
    const expanded=!!document.fullscreenElement;
    full.innerHTML=icon(expanded?'M9 3v6H3m12-6v6h6M3 15h6v6m6 0v-6h6':'M8 3H3v5m13-5h5v5M3 16v5h5m8 0h5v-5')+(expanded?'退出全屏':'全屏');
    if(ownedFull&&!expanded){ownedFull=false;exit()}
  }
  function exit(){
    if(!active())return;
    const restore=original;
    original=null;cruise(false);clearTimeout(timer);
    delete root.dataset.viewing;delete root.dataset.viewIdle;
    bar.inert=true;ui.forEach(node=>node.inert=false);
    notice.textContent='';
    if(ownedFull&&document.fullscreenElement)toggleFull();
    move(restore);
    scenery.focus({preventScroll:true});
  }
  function manual(){
    if(slide){slide=null;mix=active()?1:0}
    if(active()){if(auto)cruise(false);wake()}
  }
  scenery.onclick=enter;
  leave.onclick=exit;
  full.onclick=toggleFull;
  full.hidden=!document.fullscreenEnabled;
  tour.onclick=()=>{cruise(!auto);wake()};
  bar.inert=true;
  bar.addEventListener('pointerleave',wake);
  bar.addEventListener('click',wake);
  bar.addEventListener('focusout',wake);
  bar.addEventListener('focusin',wake);
  root.addEventListener('pointermove',wake);
  renderer.domElement.addEventListener('pointerdown',manual,{capture:true});
  renderer.domElement.addEventListener('wheel',manual,{capture:true,passive:true});
  document.addEventListener('keydown',e=>{
    if(!active()||document.querySelector('dialog[open]'))return;
    wake();
    if(e.key==='Escape'){e.preventDefault();exit()}
  });
  document.addEventListener('fullscreenchange',syncFull);
  syncFull();
  return {get mix(){return mix},get transient(){return active()||!!slide}};
}
