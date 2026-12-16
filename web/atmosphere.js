// Island-only atmosphere. The clinic has an independent renderer and light rig.
const motionButton=document.createElement('button');
motionButton.type='button';
motionButton.className='sea-motion';
const islandWeather=(()=>{
  const storageKey='faceapp.island.climate.v1';
  const options=window.IsleSettings.settings;
  const presets=createIslandSky(T,oceanUniforms);
  const storm=createIslandStorm(T,scene,oceanUniforms);
  const fill=scene.children.find(child=>child.isHemisphereLight);
  renderer.shadowMap.autoUpdate=false;
  renderer.shadowMap.needsUpdate=true;
  glass.emissive.set('#ff9f40').convertSRGBToLinear();
  pathBulb.emissive.set('#ffb44c').convertSRGBToLinear();
  const glowMaterial=lampHalo.material.clone();
  glowMaterial.color.set('#ffc56c').convertSRGBToLinear();
  for(const light of pathLights){
    const sprite=new T.Sprite(glowMaterial);
    sprite.scale.setScalar(1.2);
    light.add(sprite);
  }
  const weights=[1,0,0,0];
  let index=0, automatic=true, nextChange, transition, lastElapsed=0;
  const bar=document.createElement('section');
  bar.className='island-climate';
  bar.setAttribute('aria-label','小岛天气');
  bar.innerHTML=`<div class="climate-options" role="group" aria-label="固定天气">${presets.map(p=>
    `<button type="button" data-climate="${p.id}" title="固定为${p.name}"><svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${p.icon}</svg>${p.name}</button>`
  ).join('')}</div><div class="climate-footer">
    <button type="button" role="switch" class="climate-auto"><i></i>自动切换</button>
  </div>`;
  bar.lastElementChild.append(motionButton);
  const toggle=bar.querySelector('.climate-auto');
  const choices=[...bar.querySelectorAll('[data-climate]')];
  const viewerButtons=[];
  function attachViewer(container){
    for(const [i,btn] of choices.entries()){
      const option=btn.cloneNode(true);
      option.onclick=()=>choose(i,false);
      container.append(option);
      viewerButtons.push(option);
    }
  }

  function amount(key){
    return weights.reduce((sum,w,i)=>sum+w*presets[i][key],0);
  }
  function blend(target,key){
    target.setRGB(0,0,0);
    for(let i=0;i<presets.length;i++){
      const c=presets[i][key];
      target.r+=weights[i]*c.r;
      target.g+=weights[i]*c.g;
      target.b+=weights[i]*c.b;
    }
  }
  function apply(){
    const u=oceanUniforms;
    u.uMix.value.fromArray(weights);
    blend(u.uDeep.value,'deep');
    blend(u.uShallow.value,'shallow');
    blend(u.uReflection.value,'waterLight');
    blend(scene.fog.color,'haze');
    scene.background.copy(scene.fog.color);
    u.uSky.value.copy(scene.fog.color).convertSRGBToLinear();
    u.uHeight.value=amount('height');
    u.uGlint.value=amount('glint');
    u.uFoam.value=amount('foam');
    blend(sun.color,'sunlight');
    blend(fill.color,'ambient');
    renderer.toneMappingExposure=amount('exposure');
    const lamps=amount('windows');
    glass.emissiveIntensity=lamps;
    pathBulb.emissiveIntensity=lamps*2;
    crossingCaps.emissiveIntensity=lamps*1.55;
    glowMaterial.opacity=lamps*.84;
    for(const light of pathLights)light.intensity=lamps*2.5;
    lightBeacon(amount('beacon'));
  }
  function updateStorm(dt){
    const flash=storm.update(dt,weights[1],playing&&presets[index].id==='rainy'&&
      root.dataset.insideClinic!=='true'&&!districtDialog.open);
    sun.intensity=amount('sunPower')+flash*.48;
    fill.intensity=amount('fill')+flash*.29;
  }
  function finish(){
    transition=null;
    weights.fill(0);
    weights[index]=1;
    apply();
    updateStorm(0);
  }
  function select(i,animate){
    index=i;
    root.dataset.climate=presets[i].id;
    try{sessionStorage.setItem('faceapp.climate.current',presets[i].id)}catch{}
    root.dataset.climateMode=automatic?'auto':'manual';
    choices.forEach((btn,n)=>btn.setAttribute('aria-pressed',String(n===i)));
    viewerButtons.forEach((btn,n)=>btn.setAttribute('aria-pressed',String(n===i)));
    toggle.setAttribute('aria-checked',String(automatic));
    if(animate && playing && !reduceMotion){
      transition={start:performance.now(),from:weights.slice()};
    }else{
      finish();
      draw();
    }
  }
  function schedule(){
    toggle.title='每 '+options.interval+' 秒随机切换天气';
    clearTimeout(nextChange);
    if(!automatic || document.hidden || !root.isConnected)return;
    nextChange=setTimeout(()=>{
      if(root.dataset.insideClinic!=='true' && (!districtDialog.open || districtDialog.classList.contains('skin-form-mode'))){
        const offset=1+Math.floor(Math.random()*(presets.length-1));
        select((index+offset)%presets.length,true);
      }
      schedule();
    },options.interval*1000);
  }
  function choose(i,auto){
    automatic=auto;
    try{localStorage.setItem(storageKey,auto?'auto':presets[i].id)}catch{}
    select(i,true);
    schedule();
  }
  function setup(){
    root.appendChild(bar);
    const applyOptions=changes=>{
      if ('interval' in changes) schedule();
      if ('motion' in changes && playing!==options.motion) motionButton.click();
      if ('quality' in changes) {
        renderer.setPixelRatio(window.IsleSettings.pixelRatio());
        renderer.shadowMap.enabled=options.quality!=='low';
        renderer.shadowMap.needsUpdate=true;
        draw();
      }
    };
    window.addEventListener('island-options',event=>applyOptions(event.detail));
    // Indoor views suspend the island's render loop. Stop storm audio on entry.
    const indoor=new MutationObserver(()=>updateStorm(0));
    indoor.observe(root,{attributes:true,attributeFilter:['data-inside-clinic']});
    indoor.observe(districtDialog,{attributes:true,attributeFilter:['open']});
    applyOptions({quality:options.quality});
    let saved;
    try{saved=islandClimateId(localStorage.getItem(storageKey))}catch{}
    const fixed=presets.findIndex(p=>p.id===saved);
    automatic=fixed<0;
    let previous=0;
    try{previous=Math.max(0,presets.findIndex(p=>p.id===islandClimateId(sessionStorage.getItem('faceapp.climate.current'))))}catch{}
    select(automatic?previous:fixed,false);
    choices.forEach((btn,i)=>btn.onclick=()=>choose(i,false));
    toggle.onclick=()=>choose(index,!automatic);
    document.addEventListener('visibilitychange',schedule);
    schedule();
  }
  function update(t){
    if(transition){
      const f=Math.min(1,(performance.now()-transition.start)/1800);
      const k=f*f*(3-2*f);
      for(let i=0;i<weights.length;i++)weights[i]=transition.from[i]*(1-k)+(i===index?k:0);
      apply();
      if(f===1)transition=null;
    }
    const dt=Math.min(.15,t-lastElapsed);
    updateStorm(dt);
    oceanUniforms.uTime.value+=dt*amount('speed');
    lastElapsed=t;
  }
  return {setup,update,finish,attachViewer,
    current:()=>automatic?'auto':presets[index].id,
    set:id=>choose(id==='auto'?index:presets.findIndex(item=>item.id===id),id==='auto')};
})();
