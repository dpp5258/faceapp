// Three landmarks are built from the same low-poly materials as the original island.
const coral=mat('#d98185'),pink=mat('#f3d9d3'),mint=mat('#9bcbbf'),purple=mat('#8c78b4'),lavender=mat('#c5b6d6'),red=mat('#cf6553'),appleGreen=mat('#88aa61');
const districtMarkers=[],floatingBalloons=[];
function localGroup(x,z){const g=new T.Group();g.position.set(x,heights(x,z),z);world.add(g);return g}
function signBoard(text,w,h,color){const c=document.createElement('canvas');c.width=640;c.height=200;const ctx=c.getContext('2d');ctx.fillStyle=color;ctx.fillRect(0,0,640,200);ctx.fillStyle='#fff9ed';ctx.font='600 82px "Microsoft YaHei","PingFang SC","Noto Sans CJK SC",sans-serif';ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText(text,320,105,560);const texture=new T.CanvasTexture(c);texture.encoding=T.sRGBEncoding;texture.anisotropy=4;return new T.Mesh(new T.PlaneGeometry(w,h),new T.MeshBasicMaterial({map:texture,side:T.DoubleSide}))}
function badgeCross(x,y,z,s,parent){box(x,y,z,.18*s,.62*s,.055,coral,parent);box(x,y,z,.62*s,.18*s,.055,coral,parent)}
function addMarker(key,text,x,z,height){const button=document.createElement('button');button.type='button';button.className='district-marker '+key;button.textContent=text;button.setAttribute('aria-label','探索'+text);root.appendChild(button);districtMarkers.push({key,button,position:new T.Vector3(x,heights(x,z)+height,z)})}
// Pink-and-cream cartoon hospital with an unmistakable cross and ambulance.
const hospital=localGroup(-3.9,-.85);hospital.position.y+=.14;hospital.rotation.y=.28;
box(0,.1,0,3.05,.2,2.1,M.rock,hospital);box(0,1.05,0,2.7,1.9,1.8,pink,hospital);box(0,2.05,0,2.85,.16,1.95,M.cream,hospital);box(0,2.18,-.15,1.35,.2,1.2,mint,hospital);
box(-.99,1.2,0,.62,2.15,1.9,M.cream,hospital);box(-.99,2.34,0,.75,.16,2.02,coral,hospital);
badgeCross(-.99,1.72,.98,1,hospital);
for(const x of [-.35,.45,.98])for(const y of [.65,1.47]){box(x,y,.925,.48,.5,.055,M.cream,hospital);box(x,y,.962,.38,.4,.02,glass,hospital);box(x,y,.98,.025,.42,.02,M.cream,hospital)}
box(-.3,.51,.96,.62,.9,.09,glass,hospital);box(-.3,.51,1.02,.04,.9,.03,M.cream,hospital);
box(-.3,1.12,1.12,.98,.12,.58,coral,hospital);for(const x of [-.74,.14])box(x,.58,1.32,.04,1.05,.04,M.cream,hospital);
const hospitalSign=signBoard('小岛医院',1.45,.42,'#ba6871');hospitalSign.position.set(.35,2.37,.84);hospital.add(hospitalSign);badgeCross(.35,2.9,.1,.8,hospital);box(.35,2.9,.06,.86,.86,.08,M.cream,hospital);
// Repeat the cross in front, above the white backing plate.
badgeCross(.35,2.9,.12,.8,hospital);
const ambulance=new T.Group();ambulance.position.set(-1.3,.25,1.65);hospital.add(ambulance);box(0,.35,0,.88,.64,.48,M.cream,ambulance);box(.32,.44,0,.3,.43,.5,M.cream,ambulance);box(.32,.55,.26,.23,.22,.025,glass,ambulance);box(-.17,.71,0,.18,.1,.26,coral,ambulance);badgeCross(-.2,.36,.25,.5,ambulance);for(const x of [-.28,.3])for(const z of [-.25,.25]){const tyre=cyl(x,.08,z,.12,.12,.08,darkWood,10,ambulance);tyre.rotation.x=Math.PI/2}
hospital.scale.setScalar(.7);
const hospitalTerrace=cyl(-3.9,hospital.position.y-.06,-.85,1.32,1.42,.15,M.path,12);hospitalTerrace.scale.z=.82;
addMarker('hospital','小岛医院',-3.9,-.85,2.76);
// Animation studio: purple canopy, camera and storyboard.
function stall(x,z,canopyMat,accent){const g=localGroup(x,z);box(0,.06,0,2.0,.12,1.5,M.path,g);for(const xx of [-.83,.83])for(const zz of [-.55,.55])box(xx,1.01,zz,.07,1.9,.07,M.wood,g);box(0,.58,.35,1.8,.74,.5,accent,g);box(0,.99,.35,1.96,.1,.66,M.cream,g);box(0,1.86,0,1.98,.16,1.56,canopyMat,g);const roof=mesh(new T.ConeGeometry(1.3,.57,4),canopyMat,0,2.18,0,g);roof.rotation.y=Math.PI/4;roof.scale.z=.85;for(let i=0;i<9;i++)box(-.88+i*.22,1.72,.8,.2,.2,.06,i%2?M.cream:canopyMat,g);return g}
const studio=stall(-.35,.8,purple,lavender);studio.rotation.y=.65;
const studioSign=signBoard('动画工作室',1.48,.36,'#65518e');studioSign.position.set(0,1.83,.86);studio.add(studioSign);
box(.35,1.29,.35,.53,.32,.31,darkWood,studio);box(.35,1.12,.35,.19,.12,.2,M.gold,studio);
const studioLens=cyl(.35,1.29,.54,.12,.14,.15,glass,12,studio);studioLens.rotation.x=Math.PI/2;
box(-.4,1.31,.4,.52,.32,.09,darkWood,studio);box(-.4,1.49,.4,.54,.09,.1,M.cream,studio).rotation.z=.16;
for(const x of [-.58,-.41,-.24])box(x,1.49+(x+.4)*.16,.456,.05,.083,.025,purple,studio).rotation.z=.16;
for(const x of [-.63,.66]){const star=mesh(new T.OctahedronGeometry(.13,0),M.gold,x,1.45,.58,studio);star.scale.set(1,1.5,.25);beam([x,1.7,.58],[x,1.55,.58],.012,M.wood,studio)}
studio.scale.setScalar(.66);
addMarker('studio','岛民动画工作室',-.35,.8,2.02);
// Apple game stall: striped canopy, baskets, a bite-sized mascot and apple signage.
const appleStall=stall(3.65,2.55,red,mint);appleStall.rotation.y=-.55;
const appleSign=signBoard('岛民游戏中心',1.6,.33,'#ae5c43');appleSign.position.set(0,1.83,.86);appleStall.add(appleSign);
function apple(x,y,z,s,parent){const a=mesh(new T.IcosahedronGeometry(s,1),red,x,y,z,parent);a.scale.y=.92;box(x,y+s,z,.025,s*.35,.025,M.wood,parent);const l=mesh(new T.SphereGeometry(s*.32,5,4),appleGreen,x+s*.2,y+s*1.05,z,parent);l.scale.set(1.4,.3,.7)}
for(const xx of [-.52,.48]){box(xx,1.08,.35,.47,.12,.36,M.wood,appleStall);for(let n=0;n<5;n++)apple(xx-.15+(n%3)*.14,1.24+(n>2?.1:0),.32+(n%2)*.08,.095,appleStall)}
apple(0,2.64,0,.34,appleStall);
const mascot=mesh(new T.SphereGeometry(.23,10,8),M.cream,-.32,1.36,-.25,appleStall);for(const x of [-.39,-.25])mesh(new T.SphereGeometry(.025,6,4),darkWood,x,1.4,-.033,appleStall);
box(.9,.22,.98,.46,.43,.45,M.wood,appleStall);apple(.9,.53,.98,.16,appleStall);
appleStall.scale.setScalar(.66);
addMarker('arcade','岛民游戏中心',3.65,2.55,2.18);
const CARE_COTTAGE_NAME='护理木屋';
const careSign=signBoard(CARE_COTTAGE_NAME,1.18,.30,'#805739');
careSign.position.set(0,1.35,.74);
stilt.add(careSign);
const {x:careX,y:careY,z:careZ}=stilt.position;
addMarker('care',CARE_COTTAGE_NAME,careX,careZ,careY+2.35*stilt.scale.y-heights(careX,careZ));
addMarker('lighthouse','隐私守护灯塔',lx,lz,5.05);
addMarker('office','风车事务所',wx,wz,3.43);
const guardLamp = new T.Group();
guardLamp.position.set(lx,ly+4,lz);
world.add(guardLamp);
guardLamp.visible = false;
const lampGlass = new T.MeshBasicMaterial({toneMapped:false});
const lampRay = new T.MeshBasicMaterial({
  transparent:true, depthWrite:false, blending:T.AdditiveBlending, toneMapped:false
});
const beamFade = document.createElement('canvas');
beamFade.width=2; beamFade.height=128;
const beamCtx=beamFade.getContext('2d');
const fade=beamCtx.createLinearGradient(0,0,0,128);
fade.addColorStop(0,'white');
fade.addColorStop(1,'rgba(255,255,255,0)');
beamCtx.fillStyle=fade;
beamCtx.fillRect(0,0,2,128);
lampRay.map=new T.CanvasTexture(beamFade);
const lantern = cyl(0,0,0,.366,.366,.58,lampGlass,10,guardLamp);
const ray = mesh(new T.ConeGeometry(.93,6.8,24,1,true),lampRay,0,0,3.4,guardLamp);
ray.rotation.x = -Math.PI/2;
ray.castShadow = lantern.castShadow = false;
const haloCanvas=document.createElement('canvas');
haloCanvas.width=haloCanvas.height=128;
const haloCtx=haloCanvas.getContext('2d');
const glow=haloCtx.createRadialGradient(64,64,0,64,64,64);
glow.addColorStop(0,'white');
glow.addColorStop(.3,'rgba(255,255,255,.4)');
glow.addColorStop(1,'rgba(255,255,255,0)');
haloCtx.fillStyle=glow;
haloCtx.fillRect(0,0,128,128);
const lampHalo=new T.Sprite(new T.SpriteMaterial({
  map:new T.CanvasTexture(haloCanvas),transparent:true,depthWrite:false,blending:T.AdditiveBlending
}));
lampHalo.scale.set(2.45,2.45,1);
guardLamp.add(lampHalo);
let guardSignal=null, beaconStrength=0;
function lightBeacon(strength) {
  beaconStrength=strength;
  guardLamp.visible=!!guardSignal || strength>.01;
  const tint=guardSignal || '#ffda82';
  lampGlass.color.set(tint).convertSRGBToLinear();
  lampRay.color.copy(lampGlass.color);
  lampHalo.material.color.copy(lampGlass.color);
  lampRay.opacity=(guardSignal ? .26 : 0)+strength*.58;
  lampHalo.material.opacity=(guardSignal ? .36 : 0)+strength*.78;
}
window.addEventListener('lighthouse-light', event => {
  guardSignal=event.detail;
  lightBeacon(beaconStrength);
  draw();
});
// Welcoming balloons, bunting, flower beds and stepping stones make the plaza lively.
function balloons(x,z,colors){const base=heights(x,z);colors.forEach((color,i)=>{const g=new T.Group();g.position.set(x+(i-1)*.32,base+2.7+(i%2)*.35,z);world.add(g);const balloon=mesh(new T.IcosahedronGeometry(.25,1),mat(color),0,0,0,g);balloon.scale.set(1,1.3,1);cyl(0,-.35,0,.04,0,.08,mat(color),5,g);const points=[new T.Vector3(0,-.36,0),new T.Vector3(.05,-1.2,.02),new T.Vector3((1-i)*.32,-2.45,0)];g.add(new T.Line(new T.BufferGeometry().setFromPoints(points),new T.LineBasicMaterial({color:'#e4ddc4'})));floatingBalloons.push({g,y:g.position.y,phase:i+x})})}
balloons(-5.3,1.3,['#e6aa94','#f4ce79','#96c7c1']);balloons(5.3,2.45,['#a89acb','#e4a29b','#f4ce79']);balloons(.25,-3.3,['#a8cdbb','#e3b2b2','#e1bf77']);
for(const [ax,az,bx,bz] of [[-2.6,1.4,-1.5,3],[1.8,2.9,3,3.2]]){const ay=heights(ax,az)+1.4,by=heights(bx,bz)+1.4;beam([ax,ay,az],[bx,by,bz],.018,M.wood);for(let i=0;i<7;i++){const f=(i+.5)/7,x=ax+(bx-ax)*f,z=az+(bz-az)*f,y=ay+(by-ay)*f;const flag=mesh(new T.ConeGeometry(.095,.23,3),[coral,mint,M.gold,purple][i%4],x,y-.13,z);flag.rotation.z=Math.PI}}
for(const [x,z] of [[-4.9,2.2],[2.91,.85],[5.3,1.2],[4.43,1.92]]){cyl(x,heights(x,z)+.15,z,.26,.22,.3,M.roof,7);for(let i=0;i<5;i++){const a=i*1.256;mesh(new T.IcosahedronGeometry(.1,0),[coral,M.gold,pink][i%3],x+Math.cos(a)*.18,heights(x,z)+.4,z+Math.sin(a)*.18)}}
function updateDistrictMotion(t){
  guardLamp.rotation.y = t*.7;
  floatingBalloons.forEach(({g,y,phase})=>{g.position.y=y+Math.sin(t*1.4+phase)*.08;g.rotation.z=Math.sin(t*.8+phase)*.045})
}
function updateDistrictLabels(){camera.updateMatrixWorld();for(const marker of districtMarkers){const p=marker.position.clone().project(camera);marker.button.style.left=((p.x*.5+.5)*root.clientWidth)+'px';marker.button.style.top=((-p.y*.5+.5)*root.clientHeight)+'px';marker.button.hidden=p.z>1||p.z< -1||Math.abs(p.x)>1.1||Math.abs(p.y)>1.1}}
const districtDialog=document.createElement('dialog');districtDialog.className='district-dialog';districtDialog.innerHTML='<button class="district-close" type="button" aria-label="关闭">关闭</button><div class="district-content"></div>';root.appendChild(districtDialog);
let lastDistrictButton=null;
function setupDistrictInteractions(){
  districtDialog.querySelector('.district-close').onclick=()=>districtDialog.close();
  districtDialog.addEventListener('close',()=>lastDistrictButton?.focus());
  for(const marker of districtMarkers)marker.button.onclick=()=>{
    lastDistrictButton=marker.button;
    if(marker.key==='harbor'){harbor.ticket();return;}
    if(marker.key==='hospital'){openClinicInterior();return;}
    if(marker.key==='lighthouse'){
      const panel = document.getElementById('guard-panel');
      if (panel) panel.showModal();
      else status.textContent='请通过本机服务打开小岛并刷新，加载隐私守护灯塔。';
      return;
    }
    if(marker.key==='studio'||marker.key==='arcade')window.dispatchEvent(new Event('lighthouse-yield'));
    if(marker.key==='studio'){window.location.assign('./studio/');return;}
    if(marker.key==='care'){openCareCottage();return;}
    if(marker.key==='office'){
      window.openWindmill(districtDialog, islandWeather, harbor);
      return;
    }
    if(marker.key==='arcade'){window.location.assign('./arcade/');}
  };
  const params = new URLSearchParams(location.search);
  if (params.get('office') === '1' && !params.has('clinic') && !params.has('care')) {
    lastDistrictButton = root.querySelector('.district-marker.office');
    lastDistrictButton.click();
  }
  if (params.get('game') === 'apple' && !params.has('office') && !params.has('care') && !params.has('clinic')) openAppleGame();
  const entry=params.get('clinic') || (params.get('scene') === 'clinic' ? 'room' : null);
  if (entry === 'room') openClinicInterior();
  if (['records','trend','rest'].includes(entry)) {
    openClinicInterior();
    const id=Number(params.get('record'));
    if(entry==='rest')clinicInterior.lounge(Number.isSafeInteger(id)&&id>0?id:null);
    else openHospital({initialTab:entry,focusRecord:params.get('record'),trendState:params});
  }
}

function openAppleGame() {
  lastDistrictButton = root.querySelector('.district-marker.arcade');
  districtDialog.classList.remove('skin-form-mode');
  districtDialog.querySelector('.district-close').textContent = '关闭';
  const content = districtDialog.querySelector('.district-content');
  content.innerHTML = '<div class="district-icon">🍎</div><h2>吃苹果小游戏</h2><p>点一下苹果，吃掉一口。吃完 5 个苹果就过关！</p><p class="apple-score" aria-live="polite">已吃 0 / 5 个苹果</p><button type="button" class="apple-target" aria-label="吃一个苹果">🍎</button><button type="button" class="apple-restart" hidden>再玩一次</button>';
  const target = content.querySelector('.apple-target');
  const restart = content.querySelector('.apple-restart');
  let score = 0;
  target.onclick = () => {
    score++;
    content.querySelector('.apple-score').textContent = score === 5 ? '挑战成功！5 个苹果吃完啦！' : '已吃 '+score+' / 5 个苹果';
    target.style.transform = 'translateX('+Math.sin(score*2.1)*40+'px)';
    if (score === 5) { target.hidden = true; restart.hidden = false; }
  };
  restart.onclick = openAppleGame;
  districtDialog.setAttribute('aria-label','吃苹果小游戏');
  if (!districtDialog.open) districtDialog.showModal();
}
