from pathlib import Path
import re

project = Path(__file__).parent
source = (project/'base-scene.html').read_text()
source = source.replace('height:650px;', 'height:100vh;min-height:620px;')
source = source.replace('border-radius:22px;', 'border-radius:0;')
source = source.replace('height:680px', 'height:100vh;min-height:680px')
source = source.replace('font-size:11px', 'font-size:13px').replace('font-size:12px', 'font-size:14px')
source = source.replace('font-size:15px', 'font-size:16px')
source = source.replace('POLY WEATHER · 小岛天气', 'ISLE / 小岛天气')
source = source.replace('正在搭建小岛…', '正在打开童话海岸…')
source = source.replace('<div class="tools">', '<div class="tools"><button type="button" data-action="left" aria-label="向左旋转">左转</button><button type="button" data-action="right" aria-label="向右旋转">右转</button>')
source = source.replace('min(560px,calc', 'min(650px,calc')
source = source.replace('box-shadow:0 12px 30px #24495720;', 'box-shadow:0 12px 30px #24495720;backdrop-filter:blur(16px);')
source = source.replace('scene.add(world);', 'scene.add(world);')
source = source.replace("scene.fog=new T.Fog('#dce7e8',32,80)", "scene.fog=new T.Fog('#dce7e8',48,120)")
source = source.replace("const mat=c=>new T.MeshStandardMaterial({color:c,roughness:1,flatShading:true})", "const mat=c=>new T.MeshStandardMaterial({color:new T.Color(c).convertSRGBToLinear(),roughness:1,flatShading:true})")
source = source.replace("heights(p[0],p[1])+.026", "heights(p[0],p[1])+.16")
source = source.replace('g.computeVertexNormals();mesh(g,material)', 'g.computeVertexNormals();mesh(g,material).material.side=T.DoubleSide')
source = source.replace('distance=23;', 'distance=26;')
source = source.replace("renderer.outputEncoding=T.sRGBEncoding;", "renderer.outputEncoding=T.sRGBEncoding;renderer.toneMapping=T.ACESFilmicToneMapping;renderer.toneMappingExposure=.86;")
source = source.replace("'#a4bac4',1.05", "'#a4bac4',.65").replace("'#fff0d5',1.35", "'#fff0d5',1.05")
source = source.replace("const water=mesh(new T.PlaneGeometry(200,200),M.water", "M.water=new T.MeshStandardMaterial({color:new T.Color('#78adbf').convertSRGBToLinear(),roughness:1});const water=mesh(new T.PlaneGeometry(200,200),M.water")
source = source.replace("const narrow=root.clientWidth<600,target=new T.Vector3(narrow?0:-.9,.8,0);camera.position.set(target.x+Math.sin(yaw)*Math.cos(pitch)*distance,target.y+Math.sin(pitch)*distance,target.z+Math.cos(yaw)*Math.cos(pitch)*distance)", "const narrow=root.clientWidth<600,target=new T.Vector3(narrow?0:-.9,narrow?1.5:.8,0),d=distance*(narrow?Math.max(1.3,600/root.clientWidth):1);camera.position.set(target.x+Math.sin(yaw)*Math.cos(pitch)*d,target.y+Math.sin(pitch)*d,target.z+Math.cos(yaw)*Math.cos(pitch)*d)")
source = source.replace('</style>', '''
@media(max-width:600px){#storybook-island .weather{top:85px;right:22px;height:110px}#storybook-island .weather .eyebrow{display:none}#storybook-island .city{margin:0}#storybook-island .temperature{font-size:54px}#storybook-island .description{position:absolute;left:105px;top:2px;margin:0;font-size:15px}#storybook-island .sub{position:absolute;left:105px;top:31px;margin:0;font-size:12px}#storybook-island .metrics{position:absolute;left:105px;top:57px;margin:0;font-size:12px}#storybook-island .metrics strong{font-size:14px}#storybook-island .status{top:49px;left:22px;right:auto;max-width:none}#storybook-island .forecast{padding:12px 6px;gap:4px}#storybook-island .day{font-size:12px;white-space:nowrap}#storybook-island .symbol{font-size:21px;margin:4px 0}#storybook-island .tools{bottom:134px}#storybook-island button{font-size:14px;padding:8px 12px}}
</style>''')

start = source.index('function house(')
end = source.index('\nhouse(-2.8', start)
source = source[:start] + '''
const trim=mat('#d6c9ad'),tileLight=mat('#cb8a64'),darkWood=mat('#665c51'),leaf=mat('#6a8461'),glass=mat('#638e9a');
function beam(a,b,w,m,parent=world){const av=new T.Vector3(...a),bv=new T.Vector3(...b),mid=av.clone().add(bv).multiplyScalar(.5),o=mesh(new T.BoxGeometry(w,av.distanceTo(bv),w),m,...mid.toArray(),parent);o.quaternion.setFromUnitVectors(new T.Vector3(0,1,0),bv.sub(av).normalize());return o}
function roofMesh(g,w,d,y,h){const pts=[-w,y,-d,w,y,-d,0,y+h,-d,-w,y,d,w,y,d,0,y+h,d];const ix=[0,2,1,3,4,5,0,3,5,0,5,2,2,5,4,2,4,1];const geom=new T.BufferGeometry();geom.setAttribute('position',new T.Float32BufferAttribute(pts,3));geom.setIndex(ix);geom.computeVertexNormals();mesh(geom,M.roof,0,0,0,g).material.side=T.DoubleSide;
// Individual staggered clay tiles laid across both roof pitches.
for(const side of [-1,1])for(let row=0;row<5;row++)for(let col=0;col<8;col++){const f=(row+.5)/5,x=side*w*(1-f),z=-d+(col+.5)*d/4;const tile=box(x,y+h*f+.018,z,w/5+.015,.035,d/4-.02,(row+col)%3?M.roof:tileLight,g);tile.rotation.z=side*Math.atan(h/w)}
for(let i=0;i<9;i++)box(0,y+h+.035,-d+i*d/4,.11,.08,.17,tileLight,g);
}
function house(x,z,s=1){const g=new T.Group();g.position.set(x,heights(x,z),z);g.scale.setScalar(s);world.add(g);
box(0,.08,0,1.58,.16,1.38,M.rock,g);box(0,.7,0,1.4,1.25,1.2,M.cream,g);roofMesh(g,.91,.79,1.34,.66);
// Timber corners, sill rails, and a triangular gable frame.
for(const xx of [-.68,.68])for(const zz of [-.59,.59])box(xx,.7,zz,.07,1.3,.07,darkWood,g);
for(const yy of [.17,1.28])box(0,yy,.614,1.4,.065,.06,darkWood,g);
beam([-.68,1.34,.62],[0,1.91,.62],.06,darkWood,g);beam([0,1.91,.62],[.68,1.34,.62],.06,darkWood,g);box(0,1.58,.626,.08,.53,.06,darkWood,g);
box(0,.49,.63,.36,.78,.06,darkWood,g);box(0,.5,.67,.27,.68,.03,M.wood,g);mesh(new T.SphereGeometry(.027,6,4),M.gold,.09,.49,.7,g);
for(const xx of [-.45,.45]){box(xx,.88,.628,.34,.43,.06,trim,g);box(xx,.88,.665,.26,.34,.015,glass,g);box(xx,.88,.68,.025,.36,.02,trim,g);box(xx,.88,.68,.27,.025,.02,trim,g);
for(const side of [-1,1])box(xx+side*.23,.88,.65,.1,.4,.06,M.pine,g);
box(xx,.61,.72,.44,.12,.19,darkWood,g);for(let n=0;n<4;n++){mesh(new T.IcosahedronGeometry(.075,0),leaf,xx-.15+n*.1,.71,.74,g);mesh(new T.IcosahedronGeometry(.035,0),n%2?M.gold:M.roof,xx-.15+n*.1,.77,.76,g)}}
// Chimney with cap, porch steps, and a tiny hanging sign.
box(-.43,1.83,-.22,.24,.68,.24,M.cream,g);for(const yy of [1.6,1.78,1.96])box(-.43,yy,-.092,.25,.035,.02,M.roof,g);box(-.43,2.2,-.22,.32,.11,.32,darkWood,g);
for(let i=0;i<3;i++)box(0,.08-i*.025,.72+i*.13,.57,.1,.17,M.rock,g);
box(.8,.96,.63,.27,.21,.065,M.wood,g);beam([.66,1.2,.62],[.92,1.2,.62],.035,darkWood,g);return g}
''' + source[end:]

insert = '''
// Lighthouse balcony railings, doorway arch, windows and a paved base.
cyl(lx,ly+.045,lz,.78,.83,.09,M.rock,14);
for(let i=0;i<16;i++){const a=i/16*Math.PI*2;box(lx+Math.cos(a)*.64,ly+3.91,lz+Math.sin(a)*.64,.035,.44,.035,trim);const b=(i+1)/16*Math.PI*2;beam([lx+Math.cos(a)*.64,ly+4.13,lz+Math.sin(a)*.64],[lx+Math.cos(b)*.64,ly+4.13,lz+Math.sin(b)*.64],.035,trim)}
for(let i=0;i<3;i++){const yy=ly+1+i*.82,rad=.42-i*.03;box(lx,yy,lz+rad,.19,.3,.04,darkWood);box(lx,yy,lz+rad+.025,.12,.23,.015,glass)}
// Windmill plinth, front door and small window shutters.
cyl(wx,wy+.04,wz,.83,.9,.09,M.rock,10);box(wx,wy+.36,wz+.72,.3,.68,.06,darkWood);box(wx-.37,wy+.91,wz+.61,.23,.29,.05,glass);box(wx-.52,wy+.91,wz+.61,.06,.33,.06,M.pine);box(wx-.22,wy+.91,wz+.61,.06,.33,.06,M.pine);
// Cottage garden fences with two rails and caps.
function fence(ax,az,bx,bz,count){for(let i=0;i<=count;i++){const f=i/count,x=ax+(bx-ax)*f,z=az+(bz-az)*f,y=heights(x,z);box(x,y+.31,z,.075,.62,.075,M.wood);cyl(x,y+.66,z,0,.07,.1,M.cream,4);if(i<count){const ff=(i+1)/count,xx=ax+(bx-ax)*ff,zz=az+(bz-az)*ff;for(const h of [.22,.48])beam([x,y+h,z],[xx,heights(xx,zz)+h,zz],.045,M.wood)}}}
fence(-4.2,1.1,-3.3,2.4,5);fence(-3.3,2.4,-1.7,2.3,7);fence(2.1,1.4,3.8,1.1,7);
// Bridge over the stream, deck planks and handrails.
const bridgeY=heights(1.1,1.8)+.15;for(let i=0;i<9;i++)box(.55+i*.14,bridgeY,1.8,.12,.09,.68,M.wood);for(const z of [1.48,2.12]){for(const x of [.55,1.11,1.67])box(x,bridgeY+.22,z,.05,.5,.05,darkWood);beam([.55,bridgeY+.43,z],[1.67,bridgeY+.43,z],.05,darkWood)}
// Fishing pier with rail, mooring posts, crates and rope coils.
for(const x of [-.61,.21]){for(const z of [4.1,4.7,5.4]){box(x,.4,z,.075,.58,.075,darkWood);cyl(x,.71,z,.07,.07,.06,trim,8)}beam([x,.62,4.1],[x,.62,5.4],.045,M.wood)}
box(-.2,.38,4.4,.33,.37,.31,M.wood);for(const z of [4.245,4.555]){box(-.2,.4,z,.35,.035,.02,trim);box(-.2,.52,z,.35,.035,.02,trim)}
for(const z of [4.9,5.2]){const rope=mesh(new T.TorusGeometry(.09,.018,4,12),M.path,-.37,.205,z);rope.rotation.x=Math.PI/2}
const barrel=cyl(6.95,.77,2.45,.15,.15,.42,M.wood,10);for(const y of [.64,.86]){const band=mesh(new T.TorusGeometry(.155,.018,4,10),darkWood,6.95,y,2.45);band.rotation.x=Math.PI/2}
// Benches and small lanterns along the footpath.
for(const [x,z] of [[-1.6,1.5],[-3.4,-1]]){const y=heights(x,z);for(const zz of [-.12,.02,.16])box(x,y+.33,z+zz,.67,.06,.11,M.wood);box(x,y+.6,z-.2,.7,.25,.05,M.wood);for(const xx of [-.25,.25])box(x+xx,y+.18,z,.06,.36,.3,darkWood)}
const pathBulb=mat('#d1ae63'), pathLights=[];
for(const [x,z] of [[-2.5,1.8],[-1.3,-1],[.1,3.3]]){
  const y=heights(x,z);
  cyl(x,y+.5,z,.025,.04,1,darkWood,6);
  box(x,y+1.05,z,.16,.22,.16,pathBulb);
  cyl(x,y+1.22,z,0,.16,.13,darkWood,4);
  const light=new T.PointLight('#ffae52',0,2.65,2);
  light.position.set(x,y+1.05,z);
  world.add(light);
  pathLights.push(light);
}
// A small circular stone well beside the cottage.
const qx=-1.25,qz=.15,qy=heights(qx,qz);cyl(qx,qy+.22,qz,.3,.34,.44,M.rock,12);cyl(qx,qy+.445,qz,.22,.22,.012,darkWood,12);for(const dx of [-.32,.32])box(qx+dx,qy+.65,qz,.055,.9,.055,M.wood);box(qx,qy+1.08,qz,.75,.07,.35,M.roof);
// A few low garden stones and bushes, with deterministic placement.
for(let i=0;i<22;i++){const a=i*2.399,x=-3+Math.cos(a)*1.45,z=.1+Math.sin(a)*1.15;if(Math.abs(z)<.35)continue;const b=mesh(new T.IcosahedronGeometry(.14+(i%3)*.035,0),leaf,x,heights(x,z)+.13,z);b.scale.y=.7}
'''
source = source.replace('// Small pale ripples on the water.', insert+'\n// Small pale ripples on the water.')
source = source.replace("distance=clamp(distance*(b.dataset.action==='in'?.85:1.18),12,35);draw();save()", "if(b.dataset.action==='left')yaw-=.25;else if(b.dataset.action==='right')yaw+=.25;else distance=clamp(distance*(b.dataset.action==='in'?.85:1.18),12,35);draw();save()")
source = source.replace("status.textContent='拖动旋转 · 滚轮 / 双指缩放';", "status.textContent='拖动旋转 · 滚轮 / 双指缩放';\nlet frame,last=0;const reduceMotion=matchMedia('(prefers-reduced-motion: reduce)').matches;function animate(t){if(!root.isConnected)return;if(!document.hidden){const dt=Math.min((t-last)/1000,.05);rotor.rotation.z-=dt*.25;draw()}last=t;frame=requestAnimationFrame(animate)}if(!reduceMotion)frame=requestAnimationFrame(animate);")
source = source.replace("if(!window.THREE)await new Promise", "if(!window.THREE)await new Promise")
dependency = (project/'three.min.js').read_text()
source = source.replace('</style>', '\n'+(project/'glass.css').read_text()+'\n</style>', 1)
source = source.replace('water.castShadow=false;', 'water.castShadow=false;\n'+(project/'ocean.js').read_text()+(project/'island-sky.js').read_text()+'\nconst oceanUniforms=createIslandOcean(T,water);', 1)
source = source.replace('</style>', '\n'+(project/'weather.css').read_text()+'\n</style>', 1)
start_ripples = source.index("const rippleMat=")
end_ripples = source.index('\nlet yaw=', start_ripples)
source = source[:start_ripples] + source[end_ripples:]
source = source.replace('rotor.rotation.z-=dt*.25;draw()', 'rotor.rotation.z-=dt*.25;oceanUniforms.uTime.value+=dt;draw()')
animation_start=source.index('let frame,last=0;')
animation_end=source.index('if(!reduceMotion)frame=requestAnimationFrame(animate);', animation_start)+len('if(!reduceMotion)frame=requestAnimationFrame(animate);')
source=source[:animation_start]+'''
let frame=0,lastPaint=0,startTime=null,elapsed=0;
const reduceMotion=matchMedia('(prefers-reduced-motion: reduce)').matches;
let playing=!reduceMotion;
function updateMotionLabel(){motionButton.textContent=playing?'海浪 · 流动中':'海浪 · 已暂停';motionButton.setAttribute('aria-label',playing?'暂停海浪动画':'播放海浪动画');motionButton.setAttribute('aria-pressed',String(playing))}
function animate(t){
  if(!root.isConnected)return;
  if(playing&&!document.hidden&&t-lastPaint>=32){
    if(startTime===null)startTime=t-elapsed*1000;
    elapsed=(t-startTime)/1000;
    islandWeather.update(elapsed);
    rotor.rotation.z=-elapsed*.25;
    root.dataset.seaTime=elapsed.toFixed(2);
    draw();lastPaint=t;
  }
  if(playing)frame=requestAnimationFrame(animate);
}
motionButton.onclick=()=>{playing=!playing;startTime=null;updateMotionLabel();if(playing)frame=requestAnimationFrame(animate);else {cancelAnimationFrame(frame);islandWeather.finish();draw()}};
document.addEventListener('visibilitychange',()=>{startTime=null});
updateMotionLabel();if(playing)frame=requestAnimationFrame(animate);
''' + source[animation_end:]
source = source.replace("status.textContent='拖动旋转 · 滚轮 / 双指缩放';", "status.textContent='拖动旋转 · 滚轮 / 双指缩放';root.querySelectorAll('.weather,.forecast,.tools').forEach(panel=>panel.addEventListener('pointermove',e=>{const r=panel.getBoundingClientRect();panel.style.setProperty('--glass-x',((e.clientX-r.left)/r.width*100)+'%');panel.style.setProperty('--glass-y',((e.clientY-r.top)/r.height*100)+'%')}));")
# Bundle the exact renderer into the export so no external downloads are needed.
source=source.replace('Math.cos(a)*6.5*f*edge','Math.cos(a)*7.4*f*edge').replace('Math.sin(a)*4.5*f*edge','Math.sin(a)*5.2*f*edge')
source=source.replace("p/vec2(6.7,4.7)","p/vec2(7.6,5.4)")
source=source.replace('house(-2.8,.1,1.1);house(-4,-1.7,.65);house(3.9,.7,.65);','const backCottage=house(-3.0,-2.9,.55);backCottage.rotation.y=-.45;const eastCottage=house(5.5,-.4,.65);eastCottage.rotation.y=-.85;')
source=source.replace('[4.5,1.8,.9,2],[3,2.3,1,0],[-.8,1.1,.8,1],','')
source=source.replace('distance=26;', 'distance=24;').replace('pitch=.83','pitch=.79')
source=source.replace('if(saved){yaw=', 'if(saved?.cameraFrameVersion===3){yaw=')
source=source.replace('privateContent:{yaw,pitch,distance}', 'privateContent:{yaw,pitch,distance,cameraFrameVersion:3}')
source=source.replace('Math.max(1.3,600/root.clientWidth)','Math.max(1.25,560/root.clientWidth)')
source=source.replace("\nlet yaw=", '\n'+(project/'districts.js').read_text()+'\nlet yaw=',1)
source=source.replace("\nlet yaw=", '\n'+(project/'nature.js').read_text()+'\nlet yaw=',1)
source=source.replace("\nlet yaw=", '\n'+(project/'hospital.js').read_text()+'\nlet yaw=',1)
interior_source=(project/'interior.js').read_text().replace('// STAFF_PLACEHOLDER',(project/'staff.js').read_text())
source=source.replace("\nlet yaw=", '\n'+interior_source+'\nlet yaw=',1)
source=source.replace('if(playing&&!document.hidden&&t-lastPaint>=32)', "if(playing&&!document.hidden&&root.dataset.insideClinic!=='true'&&t-lastPaint>=32)")
source=source.replace('function draw(){view();renderer.render(scene,camera)}','function draw(){view();updateDistrictLabels();renderer.render(scene,camera)}')
source=source.replace('rotor.rotation.z=-elapsed*.25;', 'rotor.rotation.z=-elapsed*.25;updateDistrictMotion(elapsed);updateNature(elapsed);')
source=source.replace('\nupdateMotionLabel();if(playing)', '\nsetupDistrictInteractions();updateMotionLabel();if(playing)')
source=source.replace('4+i*.16','5+i*.16').replace('z of [4,5.5]','z of [5,6.5]').replace('M.roof,.85,-.06,5.2','M.roof,.85,-.06,6.2').replace('box(.85,.08,5.2','box(.85,.08,6.2')
source=source.replace('z of [4.1,4.7,5.4]','z of [5.1,5.7,6.4]').replace('.62,4.1','.62,5.1').replace('.62,5.4','.62,6.4').replace('box(-.2,.38,4.4','box(-.2,.38,5.4').replace('z of [4.245,4.555]','z of [5.245,5.555]').replace('z of [4.9,5.2]','z of [5.9,6.2]')
source=source.replace('fence(-4.2,1.1,-3.3,2.4,5);fence(-3.3,2.4,-1.7,2.3,7);','fence(-4.7,1.5,-4.7,3.4,7);fence(-4.7,3.4,-3.8,3.8,4);')
source=source.replace('</style>', '\n'+(project/'districts.css').read_text()+'\n</style>',1)
source=source.replace("\nlet yaw=", '\n'+(project/'atmosphere.js').read_text()+'\nlet yaw=',1)
source=source.replace('</style>', '\n'+(project/'hospital.css').read_text()+'\n</style>',1)
source=source.replace('</style>', '\n'+(project/'interior.css').read_text()+'\n</style>',1)
source=source.replace('ISLE / 小岛天气','SKIN ISLE / 肌肤小岛').replace('童话天气小岛交互概念','肌肤健康小岛').replace('低多边形天气小岛','肌肤健康小岛')
overview='<div class="skin-overview"><div class="skin-overview-kicker">MY SKIN / 我的状态</div><h1>我的肌肤</h1><dl><div><dt>自述肤质</dt><dd data-skin-value="type">未填写</dd></div><div><dt>关注方向</dt><dd data-skin-value="concerns">待选择</dd></div><div><dt>最近观察</dt><dd data-skin-value="last">暂无观察记录</dd></div></dl><div class="skin-today"><span>今天的肌肤</span><strong data-skin-value="today">今天还没有记录</strong></div><button type="button" class="skin-enter" data-skin-action="observe">进入皮肤观察室</button><p class="skin-overview-note">填写档案，开始了解自己的肌肤。</p></div>'
source=re.sub(r'<div class="weather">.*?</div>\n<div class="status"',overview+'\n<div class="status"',source,count=1,flags=re.S)
actions='<nav class="skin-actions" aria-label="肌肤服务"><button type="button" data-skin-action="observe"><span class="skin-action-icon" aria-hidden="true">◎</span>皮肤观察<small>前往小岛医院</small></button><button type="button" data-skin-action="diary"><span class="skin-action-icon" aria-hidden="true">✎</span>护理日记<small data-skin-value="diary">0 条</small></button><button type="button" data-skin-action="profile"><span class="skin-action-icon" aria-hidden="true">▤</span>肌肤档案<small>补充基本信息</small></button><button type="button" data-skin-action="records"><span class="skin-action-icon" aria-hidden="true">◷</span>观察记录<small>查看本次体验</small></button></nav>'
source=re.sub(r'<div class="forecast">[^\n]*</div>',actions,source,count=1)
source=source.replace('.weather','.skin-overview').replace('.forecast','.skin-actions')
source=source.replace("\nlet yaw=", '\n'+(project/'skin-home.js').read_text()+'\nlet yaw=',1)
source=source.replace('\nsetupDistrictInteractions();updateMotionLabel()', '\nsetupDistrictInteractions();setupSkinHome();islandWeather.setup();updateMotionLabel()')
source=source.replace('</style>', '\n'+(project/'skin-home.css').read_text()+'\n</style>',1)

# ── 休息区 · 柯基医生侧边栏 ──
# 休息区那块招牌在 interior.js 里调 openRestChat()；两者在同一个 <script> 作用域，
# 函数声明会提升，所以注入顺序不影响调用。样式沿用 .district-dialog 的纸色+玻璃感。
source=source.replace("\nlet yaw=", '\n'+(project/'rest-chat.js').read_text()+'\nlet yaw=',1)
source=source.replace('</style>', '\n'+(project/'rest-chat.css').read_text()+'\n</style>',1)

# ── 真实检测模块（dpp）：接口层 + 报告渲染 + 样式 ──
# api.js / report.js 都用 IIFE 包住、只往 window.SkinIsland 挂入口，
# 所以这里的注入顺序不影响它们与其他模块的全局变量。
detect_dir = project/'detect'
for _name in ('detect.css',):
    source = source.replace('</style>', '\n'+(detect_dir/_name).read_text()+'\n</style>', 1)
for _name in ('report.js', 'api.js', 'mdtext.js', 'trend.js'):
    source = source.replace("\nlet yaw=", '\n'+(detect_dir/_name).read_text()+'\nlet yaw=', 1)


source = source.replace('<script>\n(async()=>', '<script>'+dependency+'</script>\n<script>\n(async()=>', 1)
(project/'scene.html').write_text(source)
print('Detailed scene prepared:', len(source.encode()), 'bytes')
