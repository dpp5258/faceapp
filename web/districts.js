// Three landmarks are built from the same low-poly materials as the original island.
const coral=mat('#d98185'),pink=mat('#f3d9d3'),mint=mat('#9bcbbf'),purple=mat('#8c78b4'),lavender=mat('#c5b6d6'),red=mat('#cf6553'),appleGreen=mat('#88aa61');
const districtMarkers=[],floatingBalloons=[];
function localGroup(x,z){const g=new T.Group();g.position.set(x,heights(x,z),z);world.add(g);return g}
function signBoard(text,w,h,color){const c=document.createElement('canvas');c.width=640;c.height=200;const ctx=c.getContext('2d');ctx.fillStyle=color;ctx.fillRect(0,0,640,200);ctx.fillStyle='#fff9ed';ctx.font='500 86px "PingFang SC",sans-serif';ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText(text,320,105);const texture=new T.CanvasTexture(c);texture.encoding=T.sRGBEncoding;return new T.Mesh(new T.PlaneGeometry(w,h),new T.MeshBasicMaterial({map:texture,side:T.DoubleSide}))}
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
// Fortune booth: purple tent, star pennants, a crystal ball and face portrait.
function stall(x,z,canopyMat,accent){const g=localGroup(x,z);box(0,.06,0,2.0,.12,1.5,M.path,g);for(const xx of [-.83,.83])for(const zz of [-.55,.55])box(xx,1.01,zz,.07,1.9,.07,M.wood,g);box(0,.58,.35,1.8,.74,.5,accent,g);box(0,.99,.35,1.96,.1,.66,M.cream,g);box(0,1.86,0,1.98,.16,1.56,canopyMat,g);const roof=mesh(new T.ConeGeometry(1.3,.57,4),canopyMat,0,2.18,0,g);roof.rotation.y=Math.PI/4;roof.scale.z=.85;for(let i=0;i<9;i++)box(-.88+i*.22,1.72,.8,.2,.2,.06,i%2?M.cream:canopyMat,g);return g}
const fortune=stall(-.35,.8,purple,lavender);fortune.rotation.y=.65;
const fortuneSign=signBoard('面相分析',1.34,.33,'#7c659b');fortuneSign.position.set(0,1.83,.86);fortune.add(fortuneSign);
const crystal=mesh(new T.IcosahedronGeometry(.22,1),mat('#bedbdd'),.35,1.25,.3,fortune);cyl(.35,1.04,.3,.21,.23,.08,M.gold,10,fortune);
box(-.42,1.19,.28,.4,.055,.45,purple,fortune);box(-.42,1.23,.28,.33,.045,.4,M.cream,fortune);
const portrait=mesh(new T.SphereGeometry(.14,8,6),M.cream,-.45,1.49,-.5,fortune);portrait.scale.set(1,1.3,.2);box(-.45,1.48,-.53,.5,.65,.05,purple,fortune);
for(const x of [-.63,.66]){const star=mesh(new T.OctahedronGeometry(.13,0),M.gold,x,1.45,.58,fortune);star.scale.set(1,1.5,.25);beam([x,1.7,.58],[x,1.55,.58],.012,M.gold,fortune)}
cyl(.35,.25,1.12,.23,.27,.15,purple,10,fortune);for(const x of [.2,.5])box(x,.14,1.12,.04,.25,.04,M.wood,fortune);
fortune.scale.setScalar(.66);
addMarker('fortune','面相小摊',-.35,.8,2.02);
// Apple game stall: striped canopy, baskets, a bite-sized mascot and apple signage.
const appleStall=stall(3.65,2.55,red,mint);appleStall.rotation.y=-.55;
const appleSign=signBoard('吃苹果挑战',1.5,.33,'#ae5c43');appleSign.position.set(0,1.83,.86);appleStall.add(appleSign);
function apple(x,y,z,s,parent){const a=mesh(new T.IcosahedronGeometry(s,1),red,x,y,z,parent);a.scale.y=.92;box(x,y+s,z,.025,s*.35,.025,M.wood,parent);const l=mesh(new T.SphereGeometry(s*.32,5,4),appleGreen,x+s*.2,y+s*1.05,z,parent);l.scale.set(1.4,.3,.7)}
for(const xx of [-.52,.48]){box(xx,1.08,.35,.47,.12,.36,M.wood,appleStall);for(let n=0;n<5;n++)apple(xx-.15+(n%3)*.14,1.24+(n>2?.1:0),.32+(n%2)*.08,.095,appleStall)}
apple(0,2.64,0,.34,appleStall);
const mascot=mesh(new T.SphereGeometry(.23,10,8),M.cream,-.32,1.36,-.25,appleStall);for(const x of [-.39,-.25])mesh(new T.SphereGeometry(.025,6,4),darkWood,x,1.4,-.033,appleStall);
box(.9,.22,.98,.46,.43,.45,M.wood,appleStall);apple(.9,.53,.98,.16,appleStall);
appleStall.scale.setScalar(.66);
addMarker('apple','吃苹果小游戏',3.65,2.55,2.18);
// Welcoming balloons, bunting, flower beds and stepping stones make the plaza lively.
function balloons(x,z,colors){const base=heights(x,z);colors.forEach((color,i)=>{const g=new T.Group();g.position.set(x+(i-1)*.32,base+2.7+(i%2)*.35,z);world.add(g);const balloon=mesh(new T.IcosahedronGeometry(.25,1),mat(color),0,0,0,g);balloon.scale.set(1,1.3,1);cyl(0,-.35,0,.04,0,.08,mat(color),5,g);const points=[new T.Vector3(0,-.36,0),new T.Vector3(.05,-1.2,.02),new T.Vector3((1-i)*.32,-2.45,0)];g.add(new T.Line(new T.BufferGeometry().setFromPoints(points),new T.LineBasicMaterial({color:'#e4ddc4'})));floatingBalloons.push({g,y:g.position.y,phase:i+x})})}
balloons(-5.3,1.3,['#e6aa94','#f4ce79','#96c7c1']);balloons(5.3,2.45,['#a89acb','#e4a29b','#f4ce79']);balloons(.25,-3.3,['#a8cdbb','#e3b2b2','#e1bf77']);
for(const [ax,az,bx,bz] of [[-2.6,1.4,-1.5,3],[1.8,2.9,3,3.2]]){const ay=heights(ax,az)+1.4,by=heights(bx,bz)+1.4;beam([ax,ay,az],[bx,by,bz],.018,M.wood);for(let i=0;i<7;i++){const f=(i+.5)/7,x=ax+(bx-ax)*f,z=az+(bz-az)*f,y=ay+(by-ay)*f;const flag=mesh(new T.ConeGeometry(.095,.23,3),[coral,mint,M.gold,purple][i%4],x,y-.13,z);flag.rotation.z=Math.PI}}
for(let i=0;i<14;i++){const x=-5.3+i*.72,z=3.55+.18*Math.sin(i);if(Math.abs(x-1.6)<.7)continue;const stone=mesh(new T.CylinderGeometry(.17,.18,.05,6),M.path,x,heights(x,z)+.13,z);stone.scale.z=.7}
for(const [x,z] of [[-4.9,2.2],[1.7,.4],[5.3,1.2],[2.5,3.4]]){cyl(x,heights(x,z)+.15,z,.26,.22,.3,M.roof,7);for(let i=0;i<5;i++){const a=i*1.256;mesh(new T.IcosahedronGeometry(.1,0),[coral,M.gold,pink][i%3],x+Math.cos(a)*.18,heights(x,z)+.4,z+Math.sin(a)*.18)}}
function updateDistrictMotion(t){floatingBalloons.forEach(({g,y,phase})=>{g.position.y=y+Math.sin(t*1.4+phase)*.08;g.rotation.z=Math.sin(t*.8+phase)*.045})}
function updateDistrictLabels(){camera.updateMatrixWorld();for(const marker of districtMarkers){const p=marker.position.clone().project(camera);marker.button.style.left=((p.x*.5+.5)*root.clientWidth)+'px';marker.button.style.top=((-p.y*.5+.5)*root.clientHeight)+'px';marker.button.hidden=p.z>1||p.z< -1||Math.abs(p.x)>1.1||Math.abs(p.y)>1.1}}
const districtDialog=document.createElement('dialog');districtDialog.className='district-dialog';districtDialog.innerHTML='<button class="district-close" type="button" aria-label="关闭">关闭</button><div class="district-content"></div>';root.appendChild(districtDialog);
let lastDistrictButton=null,appleScore=0;
function setupDistrictInteractions(){
  districtDialog.querySelector('.district-close').onclick=()=>districtDialog.close();
  districtDialog.addEventListener('close',()=>lastDistrictButton?.focus());
  for(const marker of districtMarkers)marker.button.onclick=()=>{
    lastDistrictButton=marker.button;const content=districtDialog.querySelector('.district-content');
    if(marker.key==='hospital'){openClinicInterior();return;}
    districtDialog.classList.remove('hospital-mode');
    districtDialog.querySelector('.district-close').textContent='关闭';
    if(marker.key==='fortune')content.innerHTML='<div class="district-icon">✦</div><h2>面相分析小摊</h2><p>紫色帐篷、水晶球和星星吊饰，组成一处神秘的小角落。</p><p class="district-note">趣味面相解读的规划入口，当前尚未接入分析功能。</p>';
    if(marker.key==='apple'){appleScore=0;content.innerHTML='<div class="district-icon">🍎</div><h2>吃苹果小游戏</h2><p>点一下苹果，吃掉一口。吃完 5 个苹果就过关！</p><p class="apple-score" aria-live="polite">已吃 0 / 5 个苹果</p><button type="button" class="apple-target" aria-label="吃一个苹果">🍎</button><button type="button" class="apple-restart" hidden>再玩一次</button>';const target=content.querySelector('.apple-target'),restart=content.querySelector('.apple-restart');target.onclick=()=>{appleScore++;content.querySelector('.apple-score').textContent=appleScore===5?'挑战成功！5 个苹果吃完啦！':'已吃 '+appleScore+' / 5 个苹果';target.style.transform='translateX('+Math.sin(appleScore*2.1)*40+'px)';if(appleScore===5){target.hidden=true;restart.hidden=false}};restart.onclick=()=>marker.button.click()}
    districtDialog.setAttribute('aria-label',marker.button.textContent);if(!districtDialog.open)districtDialog.showModal();
  };
}
