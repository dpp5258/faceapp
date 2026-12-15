let clinicInterior=null;
function openClinicInterior(){
  if(clinicInterior){clinicInterior.open();return}
  const shell=document.createElement('section');shell.className='clinic-interior';shell.setAttribute('aria-label','小岛医院三维诊室');
  shell.innerHTML='<header class="interior-top"><div class="interior-brand"><span>✚</span><div>小岛医院<small>温柔的岛屿诊室</small></div></div><button type="button" class="interior-exit">返回小岛</button></header><div class="interior-caption"><h2>欢迎来到小岛医院</h2><p>拖动看看诊室，点击设备上的招牌开始体验。</p></div><div class="interior-controls"><button type="button" data-room-zoom="out" aria-label="缩小诊室">−</button><button type="button" data-room-zoom="in" aria-label="放大诊室">＋</button></div><div class="interior-footnote">3D 诊室原型 · 皮肤检测流程为演示</div>';
  root.appendChild(shell);root.dataset.insideClinic='true';
  const rs=new T.Scene();rs.background=new T.Color('#dce9e4');
  const rc=new T.PerspectiveCamera(39,1,.1,100),rr=new T.WebGLRenderer({antialias:true});rr.setPixelRatio(Math.min(devicePixelRatio||1,1.5));rr.outputEncoding=T.sRGBEncoding;rr.toneMapping=T.ACESFilmicToneMapping;rr.toneMappingExposure=.95;rr.shadowMap.enabled=true;rr.shadowMap.type=T.PCFSoftShadowMap;
  rr.domElement.setAttribute('role','img');rr.domElement.setAttribute('aria-label','可旋转的三维卡通医院内部，包含接待台、皮肤检测设备和休息区');shell.insertBefore(rr.domElement,shell.firstChild);
  rs.add(new T.HemisphereLight('#fff8e4','#a3b8ad',.8));const roomSun=new T.DirectionalLight('#fff0d6',1.25);roomSun.position.set(-5,12,8);roomSun.castShadow=true;roomSun.shadow.mapSize.set(1024,1024);Object.assign(roomSun.shadow.camera,{left:-10,right:10,top:10,bottom:-10});roomSun.shadow.normalBias=.04;rs.add(roomSun);
  const room=new T.Group();rs.add(room);
  const rb=(x,y,z,w,h,d,m,parent=room)=>box(x,y,z,w,h,d,m,parent);
  const ry=(x,y,z,rt,rbottom,h,m,n=12,parent=room)=>cyl(x,y,z,rt,rbottom,h,m,n,parent);
  const rm=(g,m,x,y,z,parent=room)=>mesh(g,m,x,y,z,parent);
  const plaster=mat('#f2e5d4'),floorMat=mat('#d7dfca'),teal=mat('#91b9ae'),roseWall=mat('#d6a5a0'),lightMint=mat('#c3d6c5'),deepTeal=mat('#638a81'),woodLight=mat('#c4aa86'),monitorMat=mat('#4f777d');
  rb(0,-.18,0,12.6,.38,8.5,woodLight);rb(0,.035,0,12.3,.12,8.2,floorMat);
  for(let ix=0;ix<12;ix++)for(let iz=0;iz<8;iz++){if((ix+iz)%2)rb(-5.5+ix,.105,-3.5+iz,.965,.018,.965,lightMint)}
  // Two open walls keep the room readable as a dollhouse from every allowed view.
  rb(0,1.95,-4.12,12.6,3.9,.2,plaster);rb(-6.2,1.95,0,.2,3.9,8.4,plaster);
  rb(0,.36,-3.99,12.4,.65,.06,teal);rb(-6.08,.36,0,.06,.65,8.2,teal);
  rb(0,3.95,-4.12,12.7,.12,.28,woodLight);rb(-6.2,3.95,0,.28,.12,8.4,woodLight);
  // Broad sunlit window and warm frame behind the waiting area.
  rb(3.1,2.25,-3.98,3.4,2.3,.09,M.cream);rb(3.1,2.25,-3.91,3.15,2.05,.045,mat('#b5d7d9'));
  rb(3.1,2.25,-3.86,.07,2.08,.04,M.cream);rb(3.1,2.25,-3.86,3.17,.07,.04,M.cream);rb(3.1,1.08,-3.72,3.6,.14,.45,woodLight);
  const windowSun=rm(new T.CircleGeometry(.33,32),new T.MeshBasicMaterial({color:'#fff1bb'}),3.7,2.8,-3.87);
  for(let i=0;i<5;i++)rb(2.1+i*.36,.13,-2.5+i*.14,.25,.012,2.2,mat('#e6dfbb')).rotation.y=-.4;
  function roomSign(text,x,y,z,w=1.7,color='#8b7870'){const sign=signBoard(text,w,.37,color);sign.position.set(x,y,z);room.add(sign)}
  roomSign('小岛医院',-.5,3.35,-3.95,2.4,'#a57775');roomSign('皮肤观察室',-4.1,2.85,-3.95,2.0,'#7c9a8b');
  // Central reception desk with a computer, book, flowers and cross emblem.
  rb(-.25,.67,-.85,2.8,1.16,.85,plaster);rb(-.25,1.28,-.85,3.0,.13,1.02,woodLight);rb(-.25,.67,-.38,2.4,.58,.04,roseWall);
  rb(-.25,.7,-.34,.12,.39,.04,M.cream);rb(-.25,.7,-.34,.39,.12,.04,M.cream);
  rb(-.6,1.6,-.93,.62,.41,.1,monitorMat);rb(-.6,1.36,-.93,.08,.2,.08,deepTeal);rb(-.6,1.31,-.7,.65,.035,.23,deepTeal);
  rb(.52,1.39,-.76,.36,.08,.48,roseWall);rb(.52,1.44,-.76,.3,.03,.43,M.cream);
  // A low partition and translucent panel define the skin scanning zone.
  rb(-2.0,.66,-1.55,.14,1.2,3.4,lightMint);rb(-2.0,1.55,-2.15,.1,.56,2.0,teal);
  const scanner=new T.Group();scanner.position.set(-4.05,0,-1.25);room.add(scanner);
  ry(0,.16,0,.8,.92,.3,M.cream,16,scanner);rb(0,.65,.05,1.1,.62,1.65,M.cream,scanner);rb(0,1.02,.08,.96,.2,1.65,teal,scanner);rb(0,1.16,-.48,.7,.16,.46,M.cream,scanner);
  for(const x of [-.7,.7])rb(x,1.25,-.65,.14,2.2,.15,plaster,scanner);rb(0,2.35,-.65,1.54,.18,.3,plaster,scanner);
  const scanRing=rm(new T.TorusGeometry(.36,.06,8,32),mint,0,1.92,-.42,scanner);scanRing.rotation.x=.18;
  rb(.95,1.12,.4,.48,1.7,.45,M.cream,scanner);rb(.95,2.03,.4,.58,.52,.15,monitorMat,scanner);rb(.95,2.03,.49,.43,.36,.025,lightMint,scanner);
  const scanLight=new T.PointLight('#c2efd8',.8,3);scanLight.position.set(-4.05,1.9,-1.6);rs.add(scanLight);
  // Shelf of lotions, clean towels and a small basin.
  rb(-5.55,.8,1.3,.75,1.4,1.4,plaster);rb(-5.55,1.55,1.3,.85,.1,1.5,woodLight);
  ry(-5.55,1.63,1.0,.24,.28,.12,M.cream);for(let i=0;i<3;i++){ry(-5.7+i*.17,1.79,1.6,.055,.055,.3,[mint,pink,M.cream][i]);rb(-5.7+i*.17,1.96,1.6,.08,.05,.08,woodLight)}
  // Waiting nook with sofas, circular rug, book table and indoor trees.
  const rug=ry(3.05,.13,.9,1.6,1.6,.035,mat('#dac3ad'),32);rug.scale.z=.75;
  function sofa(x,z,rotation=0){const s=new T.Group();s.position.set(x,0,z);s.rotation.y=rotation;room.add(s);rb(0,.38,0,1.8,.47,.8,teal,s);rb(0,.82,-.32,1.8,.65,.18,teal,s);for(const xx of [-.86,.86])rb(xx,.63,0,.16,.52,.85,deepTeal,s);for(const xx of [-.45,.45])rb(xx,.64,.04,.76,.14,.61,lightMint,s);for(const xx of [-.7,.7])rb(xx,.12,0,.08,.22,.52,woodLight,s)}
  sofa(3.2,-1.35);sofa(4.75,.65,-Math.PI/2);
  ry(3.0,.54,.8,.6,.6,.12,woodLight,20);ry(3.0,.28,.8,.07,.12,.5,deepTeal);rb(2.9,.64,.75,.32,.045,.4,roseWall);
  function roomPlant(x,z,s=1){ry(x,.28*s,z,.26*s,.2*s,.5*s,M.roof,10);ry(x,.9*s,z,.035,.05,1.1*s,M.wood,6);for(let i=0;i<5;i++){const a=i*1.257,leaf=rm(new T.IcosahedronGeometry(.27*s,1),[foliage[0],foliage[1],foliage[2]][i%3],x+Math.cos(a)*.23*s,(1.13+(i%2)*.22)*s,z+Math.sin(a)*.23*s);leaf.scale.set(1,1.2,.75)}}
  roomPlant(5.3,-2.8,1.15);roomPlant(-1.35,2.4,.9);roomPlant(1.3,-3.5,.75);roomPlant(.8,-.8,.35);
  // STAFF_PLACEHOLDER
  const spots=[];function spot(text,x,y,z,action){const b=document.createElement('button');b.type='button';b.className='interior-spot';b.textContent=text;b.onclick=action;shell.appendChild(b);spots.push({b,p:new T.Vector3(x,y,z)})}
  spot('皮肤检测台',-4.05,2.95,-1.25,()=>{openHospital();districtDialog.querySelector('.district-close').textContent='返回诊室'});
  spot('接待与体验记录',-.25,2.0,-.85,()=>{openHospital();districtDialog.querySelector('[data-clinic-tab="records"]').click();districtDialog.querySelector('.district-close').textContent='返回诊室'});
  // 休息区：镜头先转到休息区那一角（保留原来的移镜头），再把柯基医生侧栏叫出来。
  // 侧栏的 DOM/逻辑在 rest-chat.js 里（同一段 <script> 作用域，函数声明会提升），
  // 这里加 typeof 判断只是为了在没有注入该模块时不至于整个诊室打不开。
  spot('休息区',3.3,1.8,.5,()=>{roomYaw=.1;roomDistance=15;lookTarget.set(2,.5,.5);drawRoom();if(typeof openRestChat==='function')openRestChat()});
  let roomYaw=.66,roomPitch=.68,roomDistance=19,lookTarget=new T.Vector3(0,.7,0),active=true,roomFrame=0;
  function drawRoom(){const narrow=shell.clientWidth<600,d=roomDistance*(narrow?Math.max(1.3,900/shell.clientWidth):1);rc.position.set(lookTarget.x+Math.sin(roomYaw)*Math.cos(roomPitch)*d,lookTarget.y+Math.sin(roomPitch)*d,lookTarget.z+Math.cos(roomYaw)*Math.cos(roomPitch)*d);rc.lookAt(lookTarget);rc.updateMatrixWorld();for(const {b,p} of spots){const v=p.clone().project(rc);b.style.left=(v.x*.5+.5)*shell.clientWidth+'px';b.style.top=(-v.y*.5+.5)*shell.clientHeight+'px';b.hidden=Math.abs(v.x)>1.05||Math.abs(v.y)>1.05}rr.render(rs,rc)}
  function fit(){if(!active)return;rr.setSize(shell.clientWidth,shell.clientHeight);rc.aspect=shell.clientWidth/shell.clientHeight;rc.updateProjectionMatrix();drawRoom()}
  new ResizeObserver(fit).observe(shell);
  const pointers=new Map();let pinch=0;
  rr.domElement.addEventListener('pointerdown',e=>{rr.domElement.setPointerCapture(e.pointerId);pointers.set(e.pointerId,{x:e.clientX,y:e.clientY});pinch=0});
  rr.domElement.addEventListener('pointermove',e=>{if(!pointers.has(e.pointerId))return;const old=pointers.get(e.pointerId);pointers.set(e.pointerId,{x:e.clientX,y:e.clientY});if(pointers.size===1){roomYaw=Math.max(-.35,Math.min(1.25,roomYaw-(e.clientX-old.x)*.005));roomPitch=Math.max(.4,Math.min(1.05,roomPitch+(e.clientY-old.y)*.004))}else{const [a,b]=[...pointers.values()],d=Math.hypot(a.x-b.x,a.y-b.y);if(pinch&&d)roomDistance=Math.max(12,Math.min(26,roomDistance*pinch/d));pinch=d}drawRoom()});
  for(const event of ['pointerup','pointercancel'])rr.domElement.addEventListener(event,e=>{pointers.delete(e.pointerId);pinch=0});
  rr.domElement.addEventListener('wheel',e=>{e.preventDefault();roomDistance=Math.max(12,Math.min(26,roomDistance*Math.exp(e.deltaY*.001)));drawRoom()},{passive:false});
  shell.querySelectorAll('[data-room-zoom]').forEach(b=>b.onclick=()=>{roomDistance=Math.max(12,Math.min(26,roomDistance*(b.dataset.roomZoom==='in'?.88:1.13)));drawRoom()});
  function tick(t){if(!active)return;scanLight.intensity=.7+Math.sin(t*.0016)*.18;updateRoomPets(t);drawRoom();roomFrame=requestAnimationFrame(tick)}
  shell.querySelector('.interior-exit').onclick=()=>{active=false;cancelAnimationFrame(roomFrame);shell.hidden=true;root.dataset.insideClinic='false';if(typeof closeRestChat==='function')closeRestChat();districtMarkers.find(m=>m.key==='hospital').button.focus()};
  clinicInterior={open(){active=true;shell.hidden=false;root.dataset.insideClinic='true';roomYaw=.66;roomPitch=.68;roomDistance=19;lookTarget.set(0,.7,0);fit();if(!matchMedia('(prefers-reduced-motion: reduce)').matches)roomFrame=requestAnimationFrame(tick)}};
  fit();if(!matchMedia('(prefers-reduced-motion: reduce)').matches)roomFrame=requestAnimationFrame(tick);
}
