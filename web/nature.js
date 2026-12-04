// Keep generous space between the village buildings, garden and woodland.
const foliage=[mat('#6c976d'),mat('#7fa776'),mat('#8fb281'),mat('#b0c08b')];
const rose=mat('#d9909e'),butter=mat('#edd68a'),lilac=mat('#baabd1'),petalWhite=mat('#f3eee1');
const animalActors=[];
// Branching lanes connect the raised hospital, central tent and lower orchard stall.
ribbon([[-3.45,.3],[-2.8,.9],[-2.0,1.35],[-1.2,1.65],[-.25,1.65]],.26,M.path);
ribbon([[.1,1.5],[.6,2.0],[.8,2.7],[1.0,3.2]],.24,M.path);
ribbon([[2.2,3.2],[2.65,3.0],[3.1,3.1],[3.5,3.1]],.25,M.path);
function woodlandTree(x,z,s=1,kind=0){const y=heights(x,z);cyl(x,y+.43*s,z,.045*s,.08*s,.86*s,M.wood,6);if(kind===0){for(let j=0;j<3;j++)cyl(x,y+(.86+j*.33)*s,z,0,(.46-j*.075)*s,.92*s,foliage[j%3],7)}else{for(let j=0;j<3;j++){const a=j*2.094;const crown=mesh(new T.IcosahedronGeometry(.43*s,1),foliage[(kind+j)%4],x+Math.cos(a)*.23*s,y+(1.02+(j%2)*.17)*s,z+Math.sin(a)*.22*s);crown.scale.y=1.1}}}
// Small, irregular groves wrap around the village rather than covering the entrances.
const groves=[
  [-5.55,-1.7,.88,1],[-5.7,-.85,.72,0],[-5.35,-2.5,.9,0],[-4.7,-2.9,.92,1],[-3.65,-3.3,.82,0],[-2.85,-3.7,.86,0],[-2.05,-3.8,.72,1],[-1.2,-3.8,.85,0],
  [4.1,-3,.82,0],[4.8,-2.6,.88,1],[5.3,-1.85,.98,0],[5.8,-1.35,.76,1],[5.95,-.65,.8,0],[5.7,.3,.74,1],[5.8,1.05,.64,0],
  [-5.8,.5,.75,1],[-5.45,1.0,.62,0],[4.8,3.0,.64,1],[5.3,2.75,.65,0],[-4.8,3.1,.58,1]
];groves.forEach(v=>woodlandTree(...v));
function hedge(x,z,s=.32){const o=mesh(new T.IcosahedronGeometry(s,1),foliage[1],x,heights(x,z)+s*.65,z);o.scale.set(1.25,.75,.9)}
for(const [x,z] of [[-4.9,-1.0],[-4.6,-1.3],[-3,-1.6],[-2.6,-1.4],[-5.7,1.8],[5.5,.8],[5.15,1],[4.6,3.25],[-2.2,3.6],[2.5,-3.5],[2.1,-3.6]])hedge(x,z);
// An actual flower garden, with soil beds, a curved path and a climbing arch.
const garden=localGroup(-3.35,2.55);
cyl(0,.055,0,1.13,1.16,.11,mat('#809d6d'),24,garden);
const edging=mesh(new T.TorusGeometry(1.06,.055,5,32),M.path,0,.13,0,garden);edging.rotation.x=Math.PI/2;
for(const x of [-.47,.47]){box(x,.15,0,.54,.15,1.12,M.wood,garden);box(x,.24,0,.45,.025,1.03,mat('#947960'),garden)}
for(let i=0;i<5;i++)box(0,.13,-.7+i*.35,.27,.055,.23,M.path,garden);
for(const x of [-.38,.38]){box(x,.6,.95,.055,1.18,.055,M.wood,garden);for(let n=0;n<4;n++)mesh(new T.IcosahedronGeometry(.1,0),foliage[1],x,.35+n*.22,.95,garden)}
const archPoints=[];for(let i=0;i<=16;i++){const a=i/16*Math.PI;archPoints.push(new T.Vector3(Math.cos(a)*.38,1.17+Math.sin(a)*.3,.95))}mesh(new T.TubeGeometry(new T.CatmullRomCurve3(archPoints),16,.045,5,false),M.wood,0,0,0,garden);
for(let i=0;i<7;i++){const a=i/6*Math.PI;mesh(new T.IcosahedronGeometry(.075,0),i%2?rose:petalWhite,Math.cos(a)*.38,1.2+Math.sin(a)*.3,.97,garden)}
// Instancing adds abundant flowers without hundreds of individual draw calls.
const flowerSites=[];
for(let row=0;row<5;row++)for(const side of [-1,1])for(let col=0;col<2;col++)flowerSites.push({x:-3.35+side*(.35+col*.2),z:2.55-.42+row*.21,y:heights(-3.35,2.55)+.28});
for(let i=0;i<72;i++){const a=i*2.399,r=.15+(i%7)*.07;const centers=[[-5.0,2.1],[2.65,3.6],[4.6,-.7],[-2.1,-2.2]][i%4];const x=centers[0]+Math.cos(a)*r,z=centers[1]+Math.sin(a)*r;flowerSites.push({x,z,y:heights(x,z)+.1})}
const stemMesh=new T.InstancedMesh(new T.CylinderGeometry(.012,.012,.16,4),foliage[0],flowerSites.length);world.add(stemMesh);
const flowerMeshes=[rose,butter,lilac,petalWhite].map(m=>{const inst=new T.InstancedMesh(new T.IcosahedronGeometry(.075,0),m,Math.ceil(flowerSites.length/4));inst.count=0;world.add(inst);return inst});
const dummy=new T.Object3D();flowerSites.forEach((p,i)=>{dummy.position.set(p.x,p.y+.08,p.z);dummy.scale.set(1,1,1);dummy.updateMatrix();stemMesh.setMatrixAt(i,dummy.matrix);dummy.position.y=p.y+.18;dummy.scale.set(1,.55,1);dummy.rotation.y=i;dummy.updateMatrix();const f=flowerMeshes[i%4];f.setMatrixAt(f.count++,dummy.matrix)});stemMesh.instanceMatrix.needsUpdate=true;flowerMeshes.forEach(f=>f.instanceMatrix.needsUpdate=true);
// A tiny orchard beside the apple stall, matching the stall's scale.
for(const [x,z] of [[5.05,1.2],[4.9,2.2],[3.25,3.15]]){woodlandTree(x,z,.65,1);for(let i=0;i<4;i++){const a=i*1.57;apple(x+Math.cos(a)*.23,heights(x,z)+.77,z+Math.sin(a)*.23,.065,world)}}
// Rabbits and a corgi are deliberately much smaller than the buildings.
function bunny(x,z,rotation=0){const g=localGroup(x,z);g.rotation.y=rotation;const fur=mat('#eee8da');const body=mesh(new T.IcosahedronGeometry(.18,1),fur,0,.17,0,g);body.scale.set(.85,1,1.3);mesh(new T.IcosahedronGeometry(.13,1),fur,0,.31,.16,g);for(const xx of [-.055,.055]){const ear=mesh(new T.IcosahedronGeometry(.055,1),fur,xx,.49,.15,g);ear.scale.set(.7,2.6,.55);const inner=mesh(new T.IcosahedronGeometry(.033,0),pink,xx,.49,.18,g);inner.scale.set(.65,2.6,.3);mesh(new T.SphereGeometry(.018,5,4),darkWood,xx,.33,.275,g)}mesh(new T.IcosahedronGeometry(.06,1),petalWhite,0,.18,-.21,g);animalActors.push({g,x,z,type:'bunny',phase:x});return g}
bunny(-2.1,3.1,.35);bunny(-4.3,1.8,-.4);
function corgi(x,z){const g=localGroup(x,z);g.rotation.y=-.6;const fur=mat('#c89560');const body=mesh(new T.BoxGeometry(.27,.24,.43),fur,0,.24,0,g);box(0,.22,.11,.25,.23,.22,M.cream,g);for(const xx of [-.09,.09])for(const zz of [-.12,.13])box(xx,.09,zz,.07,.17,.08,fur,g);mesh(new T.IcosahedronGeometry(.17,1),fur,0,.38,.27,g);box(0,.31,.4,.18,.1,.12,M.cream,g);for(const xx of [-.1,.1]){cyl(xx,.56,.27,0,.085,.19,fur,3,g);mesh(new T.SphereGeometry(.019,5,4),darkWood,xx*.65,.4,.405,g)}mesh(new T.SphereGeometry(.025,6,4),darkWood,0,.335,.47,g);const tail=mesh(new T.IcosahedronGeometry(.07,1),M.cream,0,.28,-.24,g);animalActors.push({g,x,z,type:'dog',phase:2,tail});return g}
corgi(2.5,3.6);
function sheep(x,z){const g=localGroup(x,z);for(let i=0;i<4;i++)mesh(new T.IcosahedronGeometry(.12,1),petalWhite,(i%2-.5)*.15,.28,Math.floor(i/2)*.15-.08,g);mesh(new T.IcosahedronGeometry(.1,1),M.wood,0,.29,.24,g);for(const xx of [-.08,.08])for(const zz of [-.1,.12])box(xx,.09,zz,.035,.18,.035,darkWood,g);animalActors.push({g,x,z,type:'sheep',phase:x});return g}
sheep(5.15,.45);sheep(5.45,.65);
// Duck family floats in the existing stream instead of standing on the grass.
for(let i=0;i<3;i++){const x=1.6+i*.1,z=3.0+i*.3,g=new T.Group();g.position.set(x,heights(x,z)+.21,z);world.add(g);const s=i===0?1:.65;g.scale.setScalar(s);const b=mesh(new T.IcosahedronGeometry(.11,1),butter,0,.065,0,g);b.scale.z=1.45;mesh(new T.IcosahedronGeometry(.075,1),butter,0,.16,.11,g);box(0,.145,.19,.075,.035,.07,M.roof,g);animalActors.push({g,x,z,type:'duck',phase:i,y:g.position.y})}
function updateNature(t){for(const a of animalActors){
  if(a.type==='duck'){
    const u=(t*.24+a.phase*.34)%(Math.PI*2),z=3.35+Math.sin(u)*.42;
    const x=1.6+(z-3)*.286+Math.cos(u)*.065;
    a.g.position.set(x,heights(x,z)+.23+Math.sin(t*4+a.phase)*.025,z);
    a.g.rotation.y=Math.atan2(Math.cos(u)*.12-Math.sin(u)*.065,Math.cos(u)*.42);
  }else if(a.type==='bunny'){
    const u=t*.65+a.phase,x=a.x+Math.sin(u)*.32,z=a.z+Math.cos(u)*.2;
    a.g.position.set(x,heights(x,z)+Math.abs(Math.sin(t*4.8+a.phase))*.16,z);
    a.g.rotation.y=Math.atan2(Math.cos(u)*.32,-Math.sin(u)*.2);
    a.g.rotation.x=Math.sin(t*4.8+a.phase)*.08;
  }else if(a.type==='dog'){
    const u=t*.55,x=a.x+Math.cos(u)*.5,z=a.z+Math.sin(u)*.22;
    a.g.position.set(x,heights(x,z)+Math.abs(Math.sin(t*7))*.035,z);
    a.g.rotation.y=Math.atan2(-Math.sin(u)*.5,Math.cos(u)*.22);
    a.tail.rotation.y=Math.sin(t*9)*.5;a.g.rotation.z=Math.sin(t*7)*.035;
  }else{
    const u=t*.24+a.phase,x=a.x+Math.sin(u)*.19,z=a.z+Math.cos(u)*.14;
    a.g.position.set(x,heights(x,z)+Math.sin(t*3+a.phase)*.015,z);
    a.g.rotation.y=Math.atan2(Math.cos(u)*.19,-Math.sin(u)*.14);
  }
}}
