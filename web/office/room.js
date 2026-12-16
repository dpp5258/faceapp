// A cutaway windmill interior. Project labels from the same objects used for picking.
window.windmillRoom = function(host, select, labels) {
  const T=window.THREE, prefs=window.IsleSettings;
  let renderer;
  try { renderer=new T.WebGLRenderer({alpha:true,antialias:true}); }
  catch { host.classList.add('no-room'); return ()=>{}; }
  const canvas=renderer.domElement;
  host.prepend(canvas);
  renderer.outputEncoding=T.sRGBEncoding;
  renderer.shadowMap.enabled=true;
  renderer.shadowMap.type=T.PCFSoftShadowMap;
  const scene=new T.Scene(), camera=new T.OrthographicCamera(-6,6,5,-5,.1,60);
  camera.position.set(7.6,8.2,12);
  camera.lookAt(0,1.85,0);
  scene.add(new T.HemisphereLight(0xfff8ed,0xe8c1ad,.78));
  const day=new T.DirectionalLight(0xfff4df,.83);
  day.position.set(4,10,5); day.castShadow=true;
  day.shadow.mapSize.set(1024,1024);
  Object.assign(day.shadow.camera,{left:-7,right:7,top:7,bottom:-7});
  day.shadow.bias=-.0007; day.shadow.normalBias=.025;
  scene.add(day);
  const mats=new Map(), geos=new Map();
  function group(x,y,z,parent=scene) {
    const g=new T.Group(); parent.add(g); g.position.set(x,y,z); return g;
  }
  function part(parent,x,y,z,type,args,color) {
    const key=type+args.join(',');
    if(!geos.has(key)) geos.set(key,new T[type](...args));
    if(!mats.has(color)) mats.set(color,new T.MeshStandardMaterial({
      color:new T.Color(color).convertSRGBToLinear(),roughness:.95,flatShading:true
    }));
    const m=new T.Mesh(geos.get(key),mats.get(color));
    parent.add(m); m.position.set(x,y,z); m.castShadow=m.receiveShadow=true;
    return m;
  }
  const box=(p,x,y,z,w,h,d,c)=>part(p,x,y,z,'BoxGeometry',[w,h,d],c);
  const cyl=(p,x,y,z,t,b,h,c,n=16)=>part(p,x,y,z,'CylinderGeometry',[t,b,h,n],c);
  const ball=(p,x,y,z,w,h,d,c)=>{
    const m=part(p,x,y,z,'SphereGeometry',[1,14,10],c);
    m.scale.set(w,h,d); return m;
  };
  const ring=(p,x,y,z,r,t,c)=>part(p,x,y,z,'TorusGeometry',[r,t,8,32],c);
  const disk=(p,x,y,z,r,t,c)=>{const m=cyl(p,x,y,z,r,r,t,c,36);m.rotation.x=Math.PI/2;return m};
  const oak=0x9f5833, walnut=0x683b2c,honey=0xd48b48,brass=0xe6a13d,ivory=0xffefc7,
    spruce=0x28615c,leaf=0x548451,brick=0xb74e37,ink=0x302832;
  const room=group(0,0,0);
  box(room,0,-.26,0,7.9,.38,6.9,walnut);
  for(let i=0;i<15;i++)box(room,0,-.05,-3.15+i*.45,7.7,.15,.44,[0xd99758,0xd08b50,0xdda36a][i%3]);
  for(let i=0;i<17;i++)box(room,-3.66+i*.456,2.38,-3.22,.45,4.76,.19,i%2?0xe0b47c:0xe6bc86);
  for(let i=0;i<14;i++)box(room,-3.75,2.38,-2.96+i*.47,.18,4.76,.46,i%2?0xbf834f:0xc88e56);
  for(const x of [-3.71,-1.75,1.32,3.75])box(room,x,2.43,-3.1,.23,4.9,.28,oak);
  for(const z of [3.22,.65])box(room,-3.68,2.4,z,.27,4.8,.22,oak);
  for(const y of [.24,4.72]){
    box(room,0,y,-3.13,7.92,.32,.32,walnut);
    box(room,-3.7,y,0,.33,.32,6.75,walnut);
  }
  const windowGroup=group(-.2,3.03,-3,room);
  disk(windowGroup,0,0,0,1.19,.12,0x81cfdf);
  ring(windowGroup,0,0,.13,1.22,.14,oak);
  ring(windowGroup,0,0,.21,1.09,.045,brass);
  ball(windowGroup,.39,.46,.1,.24,.24,.05,0xfff3ae);
  ball(windowGroup,-.49,.19,.11,.45,.087,.05,ivory);
  ball(windowGroup,-.5,.26,.11,.18,.12,.05,ivory);
  for(let i=0;i<8;i++){
    const y=-.23-i*.11;
    box(windowGroup,0,y,.09,2*Math.sqrt(1.12-y*y),.12,.045,i%2?0x52abb0:0x5ab6bb);
  }
  box(windowGroup,0,0,.16,2.22,.09,.1,honey);
  box(windowGroup,0,0,.16,.09,2.22,.1,honey);
  box(room,-.24,1.71,-2.8,2.85,.12,.53,oak);
  function plant(x,y,z,s){
    const p=group(x,y,z,room); p.scale.setScalar(s);
    cyl(p,0,.26,0,.38,.27,.52,brick);
    cyl(p,0,.5,0,.42,.42,.11,0xe58951);
    for(let i=0;i<8;i++) {
      const a=i*2.4;
      const stem=group(0,.51,0,p); stem.rotation.y=a;
      ball(stem,.21,.36,0,.16,.49,.12,i%2?leaf:0x8ba64a).rotation.z=-.42-(i%3)*.26;
    }
  }
  plant(.73,1.8,-2.69,.64); plant(3.15,.03,-.72,1.1); plant(-3.03,.03,2.46,.9);
  const rug=group(0,.045,.36,room);
  cyl(rug,0,0,0,2.57,2.57,.03,brick,48);
  for (const r of [2.42,2.29,1.82])ring(rug,0,.028,0,r,.035,0xf0b35b).rotation.x=Math.PI/2;
  const stations=[], objects=[];
  function station(id,x,y,z,dy) {
    const g=group(x,y,z,room);
    const btn=document.createElement('button');
    btn.type='button'; btn.dataset.spot=id; btn.textContent=labels[id];
    btn.onclick=()=>select(id);
    host.append(btn); g.userData.station=id; objects.push(g);
    const point=new T.Vector3(x,y+dy,z);
    if (id==='card') point.add(new T.Vector3(.55,-.47,.78));
    if (id==='data') point.add(new T.Vector3(-.36,-.38,.47));
    if (id==='sound') point.add(new T.Vector3(.5,.12,0));
    stations.push({btn,point});
    return g;
  }
  // Meshing wheels on the drive shaft.
  const drive=station('display',-3.36,3.01,-1.28,1.22);
  drive.rotation.y=Math.PI/2;
  function wheel(x,y,r,n,c){
    const g=group(x,y,.03,drive);
    ring(g,0,0,0,r*.83,r*.135,c);
    for (let i=0;i<n;i++){
      const a=i*2*Math.PI/n;
      box(g,Math.sin(a)*r,Math.cos(a)*r,0,r*.22,r*.3,r*.19,c).rotation.z=-a;
    }
    for(let i=0;i<3;i++) box(g,0,0,0,r*1.6,.12,.14,c).rotation.z=Math.PI*i/3;
    disk(g,0,0,.08,.22,.2,walnut); disk(g,0,0,.22,.105,.1,brass); return g;
  }
  const gear=wheel(0,0,.97,16,brass), pinion=wheel(-1.4,-.73,.54,9,oak);
  const clock=group(-3.45,3.4,1.88,room); clock.rotation.y=Math.PI/2;
  disk(clock,0,0,0,.61,.13,ivory); ring(clock,0,0,.1,.6,.075,walnut);
  const hands=group(0,0,.14,clock);
  box(hands,0,.2,0,.05,.42,.04,ink); box(hands,.14,0,0,.32,.06,.04,ink);
  disk(hands,0,0,.03,.08,.04,brick);
  const shelves=station('log',2.53,0,-2.52,3.9);
  box(shelves,0,1.7,0,1.85,3.32,.73,walnut);
  for(let j=0;j<4;j++){
    box(shelves,0,.17+j*.79,.14,2,.12,.89,honey);
    if(j===0) {
      for(const x of [-.46,.46]){
        box(shelves,x,.55,.28,.84,.58,.58,oak); box(shelves,x,.55,.6,.32,.085,.1,brass);
      }
    } else for(let i=0;i<8;i++){
      const h=.43+((i*7+j)%4)*.073, x=-.76+i*.214;
      box(shelves,x,.24+j*.79+h/2,.3,.189,h,.45,[spruce,brick,0xc98d31,0x568183,ivory][(i+j)%5]);
      box(shelves,x,.39+j*.79,.53,.155,.036,.018,ivory);
    }
  }
  box(shelves,0,3.37,.1,2.1,.17,1,honey);
  const safe=station('security',-2.88,0,.19,1.88);
  safe.rotation.y=1.12;
  box(safe,0,.78,0,1.36,1.55,1.22,0x344a4b);
  box(safe,0,.78,.64,1.19,1.28,.12,0x567572);
  ring(safe,0,.86,.74,.32,.06,brass);
  for(let i=0;i<3;i++) box(safe,0,.86,.74,.55,.052,.08,brass).rotation.z=i*Math.PI/3;
  disk(safe,0,.86,.81,.1,.1,walnut);
  const trunk=station('data',-.78,.03,2.4,1.24);
  box(trunk,0,.43,0,1.67,.78,1.03,oak);box(trunk,0,.88,0,1.73,.19,1.08,honey);
  for(const x of [-.54,.54])box(trunk,x,.54,0,.13,.99,1.11,walnut);
  box(trunk,0,.73,.58,.29,.28,.08,brass);
  const gram=station('sound',2.75,0,1.42,2.43);
  box(gram,0,.54,0,1.24,1,1.03,walnut);
  box(gram,0,1.07,0,1.44,.16,1.19,honey);
  const vinyl=cyl(gram,0,1.2,0,.5,.5,.09,ink,32);
  cyl(gram,0,1.26,0,.15,.15,.04,brick);
  box(vinyl,.32,.05,0,.21,.02,.03,0x666475);
  cyl(gram,.37,1.6,-.37,.07,.07,.92,brass);
  const horn=group(.34,1.92,-.35,gram);
  horn.rotation.z=.93;horn.rotation.x=.76;
  cyl(horn,0,.29,0,.52,.08,.64,brass,12);
  cyl(horn,0,.62,0,.51,.51,.026,0x97522a,12);
  ring(horn,0,.64,0,.51,.044,0xf9be49).rotation.x=Math.PI/2;
  const desk=station('card',0,0,.28,1.49);
  box(desk,0,1.12,0,3.36,.18,1.38,honey);
  box(desk,0,.61,0,3.02,1,1.12,oak);
  box(desk,0,.59,.59,2.65,.79,.08,walnut);
  box(desk,0,.59,.66,2.44,.61,.09,0xb36b37);
  disk(desk,0,.59,.74,.25,.06,brass);
  for(let i=0;i<4;i++)box(desk,0,.59,.79,.39,.055,.04,ivory).rotation.z=i*Math.PI/4;
  for(let i=0;i<3;i++)box(desk,-1.14,1.28+i*.123,0,.67,.12,.73,[spruce,ivory,brick][i]);
  const card=group(.64,1.49,.19,desk); card.rotation.x=-.35;
  box(card,0,0,0,.92,.58,.06,ivory); disk(card,-.21,.04,.04,.13,.02,spruce);
  for(let i=0;i<3;i++)box(card,.16,.1-i*.1,.045,.34,.04,.01,oak);
  // Bespectacled raccoon clerk.
  const clerk=group(-.31,0,-.91,room);clerk.rotation.y=.52;
  clerk.userData.station='card';objects.push(clerk);
  ball(clerk,0,1.12,0,.65,.85,.56,spruce);
  box(clerk,0,1.57,.46,.55,.19,.13,brick);
  const head=group(0,2.2,0,clerk);
  const fur=0xa08370;
  ball(head,0,0,0,.84,.74,.71,fur);
  for(const s of [-1,1]){
    ball(head,s*.55,.52,0,.295,.33,.22,walnut);
    ball(head,s*.55,.52,.1,.19,.23,.15,ivory);
    ball(head,s*.35,-.15,.55,.46,.28,.18,ink).rotation.z=-s*.34;
    ball(head,s*.29,-.03,.725,.071,.106,.052,0x170f15);
    ball(head,s*.29-.025,.01,.777,.022,.028,.02,0xffffff);
    ring(head,s*.31,-.045,.78,.255,.026,brass);
    ball(head,s*.24,-.38,.58,.35,.23,.21,ivory);
    ball(clerk,s*.54,1.32,.53,.19,.2,.29,fur);
  }
  box(head,0,0,.77,.15,.04,.04,brass);ball(head,0,-.27,.8,.135,.084,.08,ink);
  const ray=new T.Raycaster();
  function pick(e) {
    const r=canvas.getBoundingClientRect();
    ray.setFromCamera(new T.Vector2(2*(e.clientX-r.left)/r.width-1,1-2*(e.clientY-r.top)/r.height),camera);
    let hit=ray.intersectObjects(objects,true)[0]?.object;
    while(hit&&!hit.userData.station)hit=hit.parent;
    return hit?.userData.station;
  }
  canvas.onclick=e=>{const id=pick(e);if(id)select(id)};
  canvas.onpointermove=e=>{canvas.style.cursor=pick(e)?'pointer':'default'};
  function resize(){
    const w=host.clientWidth,h=host.clientHeight;
    if (!w||!h)return;
    const half=Math.max(5.85,4.76*w/h);
    camera.left=-half;camera.right=half;camera.top=half*h/w;camera.bottom=-camera.top;
    camera.updateProjectionMatrix(); camera.updateMatrixWorld();
    renderer.setPixelRatio(prefs.pixelRatio());renderer.setSize(w,h,false);
    for(const {btn,point} of stations){
      const p=point.clone().project(camera);
      btn.style.left=(1+p.x)*50+'%'; btn.style.top=(1-p.y)*50+'%';
    }
    renderer.render(scene,camera);
  }
  let frame,last=0;
  function animate(t){
    frame=requestAnimationFrame(animate);
    if(t-last<42||document.hidden||!prefs.settings.motion)return;
    last=t;
    gear.rotation.z=t*.00016; pinion.rotation.z=-gear.rotation.z*16/9;
    hands.rotation.z=-t*.0001;
    if(prefs.settings.music)vinyl.rotation.y=t*.002;
    head.rotation.y=.13*Math.sin(t*.0012);
    head.position.y=2.2+.022*Math.sin(t*.003);
    renderer.render(scene,camera);
  }
  const observer=new ResizeObserver(resize); observer.observe(host);
  window.addEventListener('island-options',resize);
  resize(); frame=requestAnimationFrame(animate);
  return ()=>{
    cancelAnimationFrame(frame); observer.disconnect(); window.removeEventListener('island-options',resize);
    for(const item of [...mats.values(),...geos.values()])item.dispose();
    day.shadow.map?.dispose(); renderer.dispose(); renderer.forceContextLoss();
  };
};
