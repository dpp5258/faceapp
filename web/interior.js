let clinicInterior=null;
function openClinicInterior(){
  if(clinicInterior){clinicInterior.open();return}
  const shell=document.createElement('section');shell.className='clinic-interior';shell.setAttribute('aria-label','小岛医院三维诊室');
  shell.innerHTML='<header class="interior-top"><div class="interior-brand"><span>✚</span><div>小岛医院<small>点击招牌进入相应区域</small></div></div><button type="button" class="interior-exit">返回小岛</button></header><div class="interior-controls"><button type="button" data-room-zoom="out" aria-label="缩小诊室">−</button><button type="button" data-room-zoom="in" aria-label="放大诊室">＋</button></div><div class="interior-footnote">拖动旋转视角　·　滚轮缩放</div>';
  root.appendChild(shell);root.dataset.insideClinic='true';
  const rs=new T.Scene();
  const rc=new T.PerspectiveCamera(39,1,.1,100),rr=new T.WebGLRenderer({antialias:true,alpha:true});rr.setPixelRatio(Math.min(devicePixelRatio||1,1.5));rr.outputEncoding=T.sRGBEncoding;rr.shadowMap.enabled=true;rr.shadowMap.type=T.PCFSoftShadowMap;
  rr.domElement.setAttribute('role','img');rr.domElement.setAttribute('aria-label','可旋转的三维卡通医院内部，包含接待台、皮肤检测设备和休息区');shell.insertBefore(rr.domElement,shell.firstChild);
  const fill=new T.HemisphereLight(0xffffff,0xd0e5e1);
  const sun=new T.DirectionalLight();
  sun.position.set(6,11,4);
  sun.castShadow=true;
  sun.shadow.mapSize.set(1024,1024);
  Object.assign(sun.shadow.camera,{left:-8,right:8,top:8,bottom:-8});
  sun.shadow.bias=-.00045;
  sun.shadow.normalBias=.025;
  rs.add(fill,sun);
  function group(x,y,z,parent){
    const g=new T.Group();
    g.position.set(x,y,z);parent.add(g);return g;
  }
  const room=group(0,0,0,rs);
  const rb=(x,y,z,w,h,d,m,parent=room)=>box(x,y,z,w,h,d,m,parent);
  const ry=(x,y,z,rt,rbottom,h,m,n=12,parent=room)=>cyl(x,y,z,rt,rbottom,h,m,n,parent);
  const rm=(g,m,x,y,z,parent=room)=>mesh(g,m,x,y,z,parent);

  // Reuse the same bevels on matching upholstery, counters and cabinet fronts.
  const shapes=new Map();
  function soft(x,y,z,w,h,d,r,m,parent=room){
    const key=[w,h,d,r].join('/');
    if(!shapes.has(key)){
      const geom=new T.BoxGeometry(w,h,d,3,3,3);
      const {position,normal}=geom.attributes;
      const p=new T.Vector3(),core=new T.Vector3();
      const limit=new T.Vector3(w/2-r,h/2-r,d/2-r),min=limit.clone().negate();
      for(let i=0;i<position.count;i++){
        p.fromBufferAttribute(position,i);
        // The two inner vertices on each edge mark the start of the rounded corner.
        for(const axis of ['x','y','z']){
          if(Math.abs(p[axis])<(limit[axis]+r)*.8)p[axis]=Math.sign(p[axis])*limit[axis];
        }
        core.copy(p).clamp(min,limit);
        p.sub(core).normalize();
        normal.setXYZ(i,p.x,p.y,p.z);
        p.multiplyScalar(r).add(core);
        position.setXYZ(i,p.x,p.y,p.z);
      }
      shapes.set(key,geom);
    }
    return rm(shapes.get(key),m,x,y,z,parent);
  }
  function surface(color,roughness=.85){
    return new T.MeshStandardMaterial({color:new T.Color(color).convertSRGBToLinear(),roughness});
  }
  const plaster=surface('#fff1d9'),ivory=surface('#fffae9',.42),teal=surface('#519b8c'),
    pine=surface('#306b64'),lightMint=surface('#a2d1c0'),honey=surface('#deb483',.55),
    oak=surface('#b77b50',.62),walnut=surface('#825339'),coral=surface('#e55350',.5),
    gold=surface('#ffbb42',.55),marine=surface('#284957',.32),aqua=surface('#52b9bf',.35);
  function cross(x,y,z,size,m,parent=room){
    rb(x,y,z,size,size*.33,.048,m,parent);
    rb(x,y,z,size*.33,size,.05,m,parent);
  }
  function label(text,x,y,z,w,color){
    rb(x,y,z,w+.12,.59,.11,honey);
    const plate=signBoard(text,w,.49,color);
    plate.position.set(x,y,z+.06);room.add(plate);
  }
  function painting(width,height){
    const canvas=document.createElement('canvas');
    canvas.width=width;canvas.height=height;
    const map=new T.CanvasTexture(canvas);
    map.encoding=T.sRGBEncoding;
    return {ctx:canvas.getContext('2d'),material:new T.MeshBasicMaterial({map})};
  }
  // One tiled surface keeps the walking floor level and avoids dozens of shadow casters.
  const tiles=painting(1024,512);
  tiles.ctx.scale(1024/768,1);
  tiles.ctx.fillStyle='#a5beaa';tiles.ctx.fillRect(0,0,768,512);
  for(let i=0;i<12;i++)for(let j=0;j<8;j++){
    tiles.ctx.fillStyle=(i+j)%2?'#d4dbc7':'#bfd2c6';
    tiles.ctx.fillRect(i*64+.5,j*64+.5,63,63);
  }
  const floor=surface('#ffffff',.7);floor.map=tiles.material.map;
  rb(0,-.22,0,12.6,.35,8.5,oak);
  rb(0,-.03,0,12.64,.09,8.54,honey);
  rb(0,.06,0,12.34,.11,8.25,floor);
  // Warm plaster above painted wainscoting, with a projecting rail and baseboard.
  for(const [x,z,width,angle] of [[0,-4.12,12.6,0],[-6.2,0,8.4,Math.PI/2]]){
    const wall=group(x,0,z,room);wall.rotation.y=angle;
    rb(0,1.95,0,width,3.9,.2,plaster,wall);
    rb(0,.57,.12,width,1.05,.07,teal,wall);
    rb(0,.19,.16,width,.15,.08,pine,wall);
    rb(0,1.11,.16,width,.095,.13,honey,wall);
    rb(0,3.85,0,width+.04,.15,.28,oak,wall);
    rb(0,3.96,0,width+.08,.08,.32,honey,wall);
    for(const side of [-1,1])rb(side*(width/2-.057),1.95,0,.138,3.8,.264,oak,wall);
  }

  // Redraw the seascape on weather changes only, including in reduced motion mode.
  const view=painting(1024,512);
  const bulb=new T.MeshBasicMaterial({color:0xffe9a1});
  const sconces=[];
  for(const x of [-2.26,5.94]){
    rb(x,2.81,-3.925,.24,.39,.14,walnut);
    rb(x,2.92,-3.69,.07,.08,.45,walnut);
    ry(x,2.73,-3.49,.1,.29,.24,teal,16);
    rm(new T.SphereGeometry(.15,12,8),bulb,x,2.6,-3.49);
    const glow=new T.PointLight('#ffb54b',0,3.4,1.5);
    glow.position.set(x,2.32,-3.33);rs.add(glow);sconces.push(glow);
  }
  const climates={
    sunny:  ['#49bce5','#fff5c6','#48c9c3','#1489a7','#fffbf3',.59,.58],
    rainy: ['#799cb7','#e1edf0','#589fab','#356685','#e1f3ff',.42,.72],
    sunset: ['#af77ad','#ffb95f','#ec8e7c','#565798','#ffbc86',.74,.53],
    night:  ['#19285a','#635da4','#2a6091','#153565','#ffcf99',.39,.46]
  };
  function updateWindow(){
    const weather=root.dataset.climate||'sunny';
    const [sky,horizon,sea,depth,light,direct,ambient]=climates[weather]||climates.sunny;
    const night=weather==='night',sunset=weather==='sunset',rainy=weather==='rainy';
    if(shell.dataset.sky===weather)return;
    shell.dataset.sky=weather;
    for(const glow of sconces)glow.intensity=night ? 1.25 : sunset ? .55 : rainy ? .35 : 0;
    sun.color.set(light);sun.intensity=direct;fill.intensity=ambient;
    fill.color.set(night?'#c1d2ff':'#fffcf6');
    const c=view.ctx;
    c.setTransform(1024/960,0,0,1,0,0);
    function band(y,h,a,b){
      const grad=c.createLinearGradient(0,y,0,y+h);
      grad.addColorStop(0,a);grad.addColorStop(1,b);c.fillStyle=grad;c.fillRect(0,y,960,h);
    }
    function disk(x,y,r,color){
      c.fillStyle=color;c.beginPath();c.arc(x,y,r,0,Math.PI*2);c.fill();
    }
    function shape(color,...points){
      c.fillStyle=color;c.beginPath();
      for(const [x,y] of points)c.lineTo(x,y);
      c.closePath();c.fill();
    }
    band(0,275,sky,horizon);band(275,237,sea,depth);
    if(night)for(let i=0;i<41;i++)disk(i*113%960,i*i*43%220,1+i%3,'#fff9cd');
    if(!rainy){
      disk(655,sunset?199:111,56,'#fff3ad');
      if(night)disk(635,92,47,'#333972');
    }
    for(const [x,y] of [[20,125],[376,83],[800,162],...(rainy?[[566,138],[170,49]]:[])]){
      const cloud=night?'#656691':sunset?'#ffd4ae':rainy?'#889fb8':'#fffdf0';
      for(const [dx,r] of [[0,26],[46,47],[95,32],[130,19]])disk(x+dx,y,r,cloud);
      c.fillStyle=cloud;c.fillRect(x,y,125,20);
    }
    shape(night?'#303c71':'#6aa7a4',[708,275],[842,218],[877,233],[960,189],[960,275]);
    shape(night?'#193855':'#328374',[0,259],[80,211],[181,246],[285,226],[428,300],[0,300]);
    // The red-striped lighthouse echoes the one outside the clinic.
    shape('#fff1cf',[228,247],[244,121],[281,121],[298,247]);
    shape('#da5846',[232,211],[238,173],[288,173],[293,211]);
    c.fillStyle='#284455';c.fillRect(231,113,63,13);
    c.fillStyle='#ffdf77';c.fillRect(244,82,37,31);
    shape('#d64d3c',[229,83],[262,52],[296,83]);
    if(night||rainy)shape('#ffec9960',[275,94],[538,63],[538,144]);
    for(let i=0;i<60;i++){
      c.fillStyle=i%3===0?'#fffadaaa':'#ffffff55';
      c.fillRect(i*179%960,285+i*71%222,12+i%7*7,3+i%3);
    }
    shape('#88492d',[547,419],[708,419],[676,446],[575,446]);
    shape('#fffae3',[622,297],[622,410],[558,410]);
    shape('#ffbd58',[632,313],[693,410],[632,410]);
    if(rainy){
      c.strokeStyle='#e4f5ff99';c.lineWidth=2;c.beginPath();
      for(let i=0;i<230;i++){
        const x=i*197%960,y=i*i*17%509;
        c.moveTo(x,y);c.lineTo(x-5,y+14+i%10);
      }
      c.stroke();
    }
    view.material.map.needsUpdate=true;
  }
  rb(3.28,2.36,-3.94,4.38,2.54,.13,oak);
  rm(new T.PlaneGeometry(4.12,2.26),view.material,3.28,2.36,-3.86).castShadow=false;
  for(const x of [1.18,3.29,5.38])rb(x,2.36,-3.8,.075,2.38,.1,ivory);
  for(const y of [1.2,3.52])rb(3.28,y,-3.8,4.26,.08,.1,ivory);
  rb(3.28,1.14,-3.72,4.56,.14,.55,honey);

  // Soft contact shade under the furniture complements the moving cast shadows.
  const shade=painting(128,128);
  const fade=shade.ctx.createRadialGradient(64,64,0,64,64,64);
  fade.addColorStop(0,'#24362d70');fade.addColorStop(.55,'#24362d33');fade.addColorStop(1,'#24362d00');
  shade.ctx.fillStyle=fade;shade.ctx.fillRect(0,0,128,128);
  shade.material.transparent=true;shade.material.depthWrite=false;
  function shadow(x,z,w,d,y=.12){
    const plane=rm(new T.PlaneGeometry(w,d),shade.material,x,y,z);
    plane.rotation.x=-Math.PI/2;plane.castShadow=false;
  }
  shadow(-.25,-.85,4.45,1.95);
  shadow(-4.05,-1.25,2.85,3.45);
  shadow(3.14,-1.34,3.7,2.1);
  shadow(4.92,.83,2.1,3.7);
  shadow(3,.8,1.69,1.49,.18);
  function plant(x,y,z,s){
    if(y<.12)shadow(x,z,1.56*s,1.46*s);
    const pot=group(x,y,z,room);pot.scale.setScalar(s);
    ry(0,.28,0,.32,.23,.56,ivory,12,pot);
    ry(0,.52,0,.34,.34,.1,oak,12,pot);
    ry(0,.58,0,.29,.29,.03,walnut,12,pot);
    for(let i=0;i<8;i++){
      const a=i*2.4,height=i%2?.52:.34;
      const leaf=rm(new T.IcosahedronGeometry(1,1),leaves[i%3],.24*Math.sin(a),.84+height*.29,.24*Math.cos(a),pot);
      leaf.rotation.order='YXZ';leaf.rotation.set(i%2?.5:1.08,a,0);
      leaf.scale.set(.16,height,.085);
    }
  }
  const leaves=['#1e7362','#64ac52','#8fc64d'].map(mat);
  function bottle(parent,x,y,z,m,h){
    ry(x,y+h/2,z,.083,.09,h,m,10,parent);
    ry(x,y+h+.04,z,.05,.05,.08,ivory,10,parent);
    rb(x,y+h*.45,z+.085,.1,.1,.015,plaster,parent);
  }
  // A case of skin care supplies against the side wall.
  const cabinet=group(-5.69,.12,1.53,room);cabinet.rotation.y=Math.PI/2;
  rb(0,.53,0,2.48,1.04,.77,teal,cabinet);
  for(const x of [-.8,0,.8])for(const y of [.33,.79]){
    soft(x,y,.41,.75,.41,.07,.026,lightMint,cabinet);
    rb(x,y+.05,.46,.24,.04,.05,pine,cabinet);
  }
  rb(0,1.1,0,2.6,.13,.9,honey,cabinet);
  ry(-.55,1.25,0,.38,.31,.2,ivory,20,cabinet);
  ry(-.55,1.36,0,.3,.3,.02,aqua,20,cabinet);
  rb(-.55,1.36,-.3,.06,.44,.06,pine,cabinet);
  rb(-.55,1.56,-.17,.06,.06,.3,pine,cabinet);
  for(let i=0;i<3;i++)soft(.59,1.24+i*.15,.03,.74,.15,.53,.068,i===1?teal:ivory,cabinet);
  for(const y of [2.04,2.73]){
    rb(0,y,-.17,2.58,.09,.42,oak,cabinet);
    for(let i=0;i<5;i++)bottle(cabinet,i*.24-1.03,y+.05,-.15,[coral,gold,teal,aqua,ivory][i],.21+i%2*.12);
    rb(.67,y+.25,-.16,.76,.4,.38,y>2.1?teal:coral,cabinet);
    cross(.67,y+.25,.04,.26,ivory,cabinet);
  }
  // Frosted screen, padded bed, diagnostic ring and live status display.
  label('皮肤观察室',-4.03,3.04,-3.94,2.18,'#236d66');
  rb(-2,.6,-1.55,.15,.98,3.4,teal);
  rb(-2,1.08,-1.55,.2,.09,3.46,honey);
  const glassPane=surface('#67cfc9',.27);
  glassPane.transparent=true;glassPane.opacity=.48;
  rb(-2,1.55,-2.09,.055,.94,2.26,glassPane).castShadow=false;
  for(const z of [-3.25,-2.09,-.93])rb(-2,1.55,z,.09,1,.075,pine);
  rb(-2,2.03,-2.09,.1,.07,2.39,pine);
  const scanner=group(-4.05,.12,-1.25,room);
  ry(0,.1,0,.74,.83,.2,pine,24,scanner);
  ry(0,.25,0,.64,.69,.16,ivory,24,scanner);
  soft(0,.49,.03,1.07,.42,1.68,.09,teal,scanner);
  soft(0,.77,.08,1.24,.25,1.95,.105,ivory,scanner);
  soft(0,.98,.08,1.1,.19,1.88,.085,aqua,scanner);
  soft(0,1.15,-.48,.82,.18,.5,.08,ivory,scanner);
  for(const x of [-.76,.76])soft(x,1.29,-.76,.18,2.12,.26,.07,teal,scanner);
  soft(0,2.36,-.76,1.73,.22,.38,.085,ivory,scanner);
  const ringGlow=new T.MeshBasicMaterial({color:0x4bfde9});
  rm(new T.TorusGeometry(.482,.126,10,40),marine,0,1.82,-.62,scanner);
  rm(new T.TorusGeometry(.47,.061,8,40),ringGlow,0,1.82,-.51,scanner);
  const scanBar=rb(0,1.81,-.51,.62,.025,.025,ringGlow,scanner);
  soft(1,.83,.36,.39,1.46,.38,.065,ivory,scanner);
  soft(1,1.72,.36,.76,.61,.15,.06,marine,scanner);
  for(let i=0;i<5;i++){
    const h=[.09,.17,.29,.13,.21][i];
    rb(.79+i*.1,1.56+h/2,.445,.055,h,.014,ringGlow,scanner);
  }
  const scanLight=new T.PointLight('#3fffe5',.49,2.1);
  scanLight.position.set(-4.05,1.85,-1.48);rs.add(scanLight);

  // Slatted oak reception desk and a wall-mounted clock.
  label('小岛医院',-.38,3.04,-3.94,2.12,'#c34e45');
  const clock=group(-5.91,2.82,-1.1,room);clock.rotation.y=Math.PI/2;
  ry(0,0,0,.5,.5,.12,pine,32,clock).rotation.x=Math.PI/2;
  ry(0,0,.07,.439,.439,.05,ivory,32,clock).rotation.x=Math.PI/2;
  rb(-.08,.09,.11,.055,.28,.03,pine,clock).rotation.z=.72;
  rb(.13,.06,.12,.32,.04,.03,coral,clock).rotation.z=.42;
  soft(-.25,.68,-.85,2.8,1.1,.87,.1,oak);
  for(let i=0;i<17;i++)rb(-1.53+i*.16,.69,-.404,.117,.92,.05,honey);
  soft(-.25,1.26,-.85,3.06,.17,1.065,.065,ivory);
  rb(-.25,.2,-.85,2.73,.15,.88,walnut);
  ry(-.25,.71,-.338,.406,.406,.09,teal,36).rotation.x=Math.PI/2;
  ry(-.25,.71,-.286,.36,.36,.03,ivory,36).rotation.x=Math.PI/2;
  cross(-.25,.71,-.25,.5,coral);
  soft(-.87,1.69,-.94,.79,.51,.115,.045,marine);
  rb(-.87,1.47,-.93,.09,.26,.09,pine);
  rb(-.87,1.37,-.93,.4,.04,.28,pine);
  cross(-.87,1.69,-.868,.18,aqua);
  rb(.3,1.38,-.77,.44,.065,.51,teal);
  rb(.3,1.433,-.77,.41,.045,.48,plaster);
  rb(.3,1.47,-.77,.44,.03,.51,coral);
  plant(.92,1.35,-.84,.36);
  plant(-.98,.115,2.9,.85);
  plant(-5.5,.115,-3.28,1.02);

  // Reading nook with a layered rug, linen upholstery and wood arms.
  const linen=surface('#edbb64',.99),clay=surface('#da7350',.99);
  for(const [radius,y,m] of [[1.82,.138,clay],[1.71,.153,plaster],[1.63,.165,honey]]){
    ry(3.14,y,.78,radius,radius,.026,m,48).scale.z=.76;
  }
  function sofa(x,z,rotation){
    const s=group(x,0,z,room);s.rotation.y=rotation;
    for(const xx of [-.78,.78])rb(xx,.265,0,.11,.3,.74,walnut,s);
    soft(0,.45,0,2.19,.27,1,.1,oak,s);
    for(const side of [-1,1]){
      soft(side*.48,.71,.06,.935,.27,.85,.12,linen,s);
      soft(side*.48,1.07,-.385,.95,.86,.29,.12,linen,s).rotation.x=-.13;
      soft(side*1.025,.79,0,.19,.6,1.04,.085,oak,s);
      soft(side*1.025,1.08,0,.21,.11,1.05,.05,honey,s);
    }
    const cushion=soft(-.58,1.08,.018,.57,.55,.26,.125,teal,s);
    cushion.rotation.set(-.27,.2,-.21);
  }
  sofa(3.14,-1.34,0);sofa(4.92,.83,-Math.PI/2);
  ry(3,.64,.8,.68,.68,.14,honey,32);
  ry(3,.41,.8,.105,.15,.46,walnut);
  ry(3,.21,.8,.34,.38,.065,oak,20);
  rb(2.8,.753,.8,.4,.08,.51,teal).rotation.y=-.22;
  rb(2.8,.803,.8,.36,.025,.47,ivory).rotation.y=-.22;
  ry(3.28,.736,.72,.185,.185,.04,ivory,20);
  ry(3.28,.84,.72,.128,.09,.19,coral,20);
  ry(3.28,.937,.72,.101,.101,.005,walnut,20);
  rm(new T.TorusGeometry(.062,.019,6,12),coral,3.402,.845,.72);
  plant(5.47,.115,-2.77,1.42);
  plant(1.52,1.21,-3.67,.46);
  plant(1.18,.115,-3.12,.77);

  // Preserve the staff palette independently of the furniture.
  const deepTeal=mat('#638a81'),woodLight=mat('#c4aa86');
  // STAFF_PLACEHOLDER
  const spots=[];function spot(text,x,y,z,action){const b=document.createElement('button');b.type='button';b.className='interior-spot';b.textContent=text;b.onclick=action;shell.appendChild(b);spots.push({b,p:new T.Vector3(x,y,z)})}
  spot('皮肤检测台',-4.05,2.95,-1.25,()=>{openHospital();districtDialog.querySelector('.district-close').textContent='返回诊室'});
  spot('接待与检测记录',-.25,3.42,-.85,()=>{openHospital({initialTab:'records'});districtDialog.querySelector('.district-close').textContent='返回诊室'});
  // 休息区：镜头先转到休息区那一角（保留原来的移镜头），再把柯基医生侧栏叫出来。
  // 侧栏的 DOM/逻辑在 rest-chat.js 里（同一段 <script> 作用域，函数声明会提升），
  // 这里加 typeof 判断只是为了在没有注入该模块时不至于整个诊室打不开。
  function lounge(recordId=null){
    roomYaw=.1;roomDistance=15;lookTarget.set(2,.5,.5);drawRoom();
    openRestChat(recordId);
  }
  spot('休息区',3.43,2.19,-.85,()=>lounge());
  let roomYaw=.66,roomPitch=.68,roomDistance=20.75,lookTarget=new T.Vector3(0,.7,0),active=true,roomFrame=0;
  function drawRoom(){const narrow=shell.clientWidth<600,d=roomDistance*(narrow?Math.max(1.3,900/shell.clientWidth):1);rc.position.set(lookTarget.x+Math.sin(roomYaw)*Math.cos(roomPitch)*d,lookTarget.y+Math.sin(roomPitch)*d,lookTarget.z+Math.cos(roomYaw)*Math.cos(roomPitch)*d);rc.lookAt(lookTarget);rc.updateMatrixWorld();for(const {b,p} of spots){const v=p.clone().project(rc);b.style.left=(v.x*.5+.5)*shell.clientWidth+'px';b.style.top=(-v.y*.5+.5)*shell.clientHeight+'px';b.hidden=Math.abs(v.x)>1.05||Math.abs(v.y)>1.05}rr.render(rs,rc)}
  function fit(){if(!active)return;updateWindow();rr.setSize(shell.clientWidth,shell.clientHeight);rc.aspect=shell.clientWidth/shell.clientHeight;rc.updateProjectionMatrix();drawRoom()}
  new ResizeObserver(fit).observe(shell);
  const pointers=new Map();let pinch=0;
  rr.domElement.addEventListener('pointerdown',e=>{rr.domElement.setPointerCapture(e.pointerId);pointers.set(e.pointerId,{x:e.clientX,y:e.clientY});pinch=0});
  rr.domElement.addEventListener('pointermove',e=>{if(!pointers.has(e.pointerId))return;const old=pointers.get(e.pointerId);pointers.set(e.pointerId,{x:e.clientX,y:e.clientY});if(pointers.size===1){roomYaw=Math.max(-.35,Math.min(1.25,roomYaw-(e.clientX-old.x)*.005));roomPitch=Math.max(.4,Math.min(1.05,roomPitch+(e.clientY-old.y)*.004))}else{const [a,b]=[...pointers.values()],d=Math.hypot(a.x-b.x,a.y-b.y);if(pinch&&d)roomDistance=Math.max(12,Math.min(26,roomDistance*pinch/d));pinch=d}drawRoom()});
  for(const event of ['pointerup','pointercancel'])rr.domElement.addEventListener(event,e=>{pointers.delete(e.pointerId);pinch=0});
  rr.domElement.addEventListener('wheel',e=>{e.preventDefault();roomDistance=Math.max(12,Math.min(26,roomDistance*Math.exp(e.deltaY*.001)));drawRoom()},{passive:false});
  shell.querySelectorAll('[data-room-zoom]').forEach(b=>b.onclick=()=>{roomDistance=Math.max(12,Math.min(26,roomDistance*(b.dataset.roomZoom==='in'?.88:1.13)));drawRoom()});
  function tick(t){if(!active)return;scanLight.intensity=.49+Math.sin(t*.0016)*.16;scanBar.position.y=1.82+Math.sin(t*.002)*.28;updateRoomPets(t);drawRoom();roomFrame=requestAnimationFrame(tick)}
  shell.querySelector('.interior-exit').onclick=()=>{active=false;cancelAnimationFrame(roomFrame);shell.hidden=true;root.dataset.insideClinic='false';if(typeof closeRestChat==='function')closeRestChat();districtMarkers.find(m=>m.key==='hospital').button.focus()};
  clinicInterior={lounge,open(){active=true;shell.hidden=false;root.dataset.insideClinic='true';roomYaw=.66;roomPitch=.68;roomDistance=20.75;lookTarget.set(0,.7,0);fit();if(!matchMedia('(prefers-reduced-motion: reduce)').matches)roomFrame=requestAnimationFrame(tick)}};
  fit();if(!matchMedia('(prefers-reduced-motion: reduce)').matches)roomFrame=requestAnimationFrame(tick);
}
