// Coordinates are shared by the terrain mesh, buildings, wildlife and paths.
// Positive Z faces the pier. Heights are measured from the same sea datum as the ferry.
function islandRelief(){
  const mix=(a,b,t)=>a+(b-a)*t;
  const smooth=(a,b,x)=>{
    const t=Math.max(0,Math.min(1,(x-a)/(b-a)));
    return t*t*(3-2*t);
  };
  const bump=(x,z,w,d)=>Math.exp(-x*x/(w*w)-z*z/(d*d));
  const radius=a=>1+.041*Math.sin(a*5)+.032*Math.cos(a*8+.7)+.019*Math.sin(a*13);
  function inland(x,z){
    const u=x/7.22,v=z/5.08;
    return (radius(Math.atan2(v,u))-Math.hypot(u,v))*5.08;
  }
  const center=z=>1.25+.25*Math.sin(1.57*z+.8)+.17*Math.sin(2.26*z-1)+.63*smooth(2,4.8,z);
  const width=z=>.30+.04*Math.cos(z*3)+.34*bump(0,z+3.04,1,.53)+.42*smooth(3.6,5.1,z);
  const level=z=>1.55-.12*smooth(-3.5,-2.44,z)-.53*smooth(-2.44,-2.09,z)
    -.54*smooth(-2.12,3.76,z)-1.02*smooth(3.66,5.06,z);
  const channel=(x,z)=>Math.hypot(x-center(z),Math.max(-3.12-z,0))-width(z);
  // Keep level pads under foundations and a shallow grade on the approaches.
  // [centre x,z, half extents, elevation, blend margin, rotation]
  const pads=[
    [-3.9,-.85,1.36,1.07,1.01,.69,.28],[-3,-2.9,.47,.47,1.19,.42,-.45],
    [-.7,-2,.86,.87,1.32,.78,0],[3,-2.2,.86,.88,1.88,.88,0],
    [5.5,-.4,.56,.52,.92,.59,-.85],[-3.35,2.55,1.06,1.04,.76,.5,0],
    [-.35,.8,1.03,.77,.82,.56,.65],[3.65,2.55,1.02,.79,.69,.54,-.55],
    [-.55,2.5,.77,.77,.76,.46,0],[-.26,4.18,.7,.16,.655,.55,0],
    [center(2.17),2.17,1.04,.46,.735,.5,0],[center(-.94),-.94,1,.32,1.19,.45,0]
  ].map(([x,z,w,d,y,r,a])=>({x,z,w,d,y,r,s:Math.sin(a),c:Math.cos(a)}));
  function heights(x,z){
    const edge=inland(x,z);
    const shore=smooth(-.22,1.36,edge);
    let h=.68+1.34*bump(x-3.15,z+2.52,2.15,2.39)+.75*bump(x+.72,z+2.88,2.98,1.87)
      +.39*bump(x+4.37,z+1.62,2.46,2.95)+.25*bump(x+5.6,z-1.4,1,1.6)
      +.075*Math.sin(2*x+.6*z)*Math.cos(1.7*z)+.04*Math.sin(4*z-x);
    for(const p of pads){
      const dx=x-p.x,dz=z-p.z;
      const dist=Math.max(Math.abs(dx*p.c-dz*p.s)-p.w,Math.abs(dx*p.s+dz*p.c)-p.d);
      if(dist<p.r)h=mix(p.y,h,smooth(0,p.r,dist));
    }
    // A broad sloping beach at the front, cut rock shelves along the northern rim.
    const beach=smooth(-.4,2.82,z);
    const sand=mix(-.84,.54,smooth(-.46,.95,edge));
    const cliff=mix(-.87,h-.14*(1-shore),smooth(-.31,.48,edge));
    h=mix(cliff,mix(sand,h,shore),beach);
    // Flat apron for the first board and the game stall, above storm tide.
    const apron=Math.hypot(Math.max(0,Math.abs(x-3.87)-.47),Math.max(0,Math.abs(z-3.24)-.11));
    h=mix(.67,h,smooth(.47,.98,apron));
    h=mix(.76,h,smooth(.96,1.39,Math.hypot(x+3.35,z-2.55)));
    const promenade=Math.hypot(Math.max(0,Math.abs(x+1.96)-1.14),z-3.86);
    h=mix(h,.68,(1-smooth(.31,.72,promenade))*smooth(3.1,3.75,z));
    if(z>3.83&&z<4.68)h=mix(h,.655,(1-smooth(.43,.82,Math.abs(x+.26)))*smooth(3.83,4.14,z)*(1-smooth(4.24,4.68,z)));
    // Recess the cabin shore so the stilts stay visible at every tide.
    h-=.83*bump(x-6.69,z-1.96,.88,1.04);
    h+=.38*bump(x-1.19,z+3.67,1.04,.49);
    const bank=channel(x,z);
    if(bank<.48){
      const bed=level(z)-.19+.26*smooth(-.14,.075,bank);
      h=mix(bed,h,smooth(.05,.48,bank));
    }
    // Level the abutments all the way across each deck even on the outer bend.
    for(const b of crossings){
      const offset=Math.abs(x-b.x)-b.span/2;
      const blend=Math.max(Math.abs(z-b.z)-b.depth/2,Math.abs(offset)-.045);
      if(blend<.18)h=mix(b.deck,h,smooth(0,.18,blend));
    }
    return h;
  }
  const crossings=[
    {x:center(2.17),z:2.17,span:1.69,depth:.76,deck:.735},
    {x:center(-.94),z:-.94,span:1.52,depth:.58,deck:1.19}
  ];
  return {heights,inland,radius,center,level,width,channel,smooth,crossings};
}

const relief=islandRelief();
const heights=relief.heights;

function buildIslandLandscape(){
  const {inland,channel,smooth,center,width,level}=relief;
  let seed=3629;
  const rand=()=>((seed=seed*16807%2147483647)/2147483647);
  const color=hex=>new T.Color(hex).convertSRGBToLinear();
  const grass=color('#82b35a'),lime=color('#baca60'),pine=color('#4e9260');
  const sand=color('#f6cd87'),wet=color('#bb9371'),stone=color('#897f73'),bank=color('#639a76');
  const ground=new T.BufferGeometry(),pos=[],rgb=[],uv=[],indices=[];
  const paint=new T.Color(),coast=new T.Color();
  const nx=200,nz=150;
  // Build a single continuous surface. The border descends below the lowest wave.
  for(let j=0;j<=nz;j++)for(let i=0;i<=nx;i++){
    const x=(i-nx/2)*.08,z=(j-nz/2)*.08;
    const edge=inland(x,z),stream=channel(x,z),y=heights(x,z);
    pos.push(x,y,z);uv.push(i/nx,1-j/nz);
    const patch=.45*Math.sin(1.92*x+.76*z)+.34*Math.cos(z*3.16-.92*x)+.21*Math.sin(4*x+5*z);
    paint.copy(grass).lerp(lime,Math.max(0,.26+patch*.61))
      .lerp(pine,Math.max(0,.16-.48*patch+.12*y));
    paint.lerp(bank,1-smooth(.08,.52,stream));
    coast.copy(stone).lerp(sand,smooth(-.75,2.05,z)).lerp(wet,1-smooth(-.31,.08,y));
    const beachWidth=.48+.53*smooth(0,2.8,z)+.1*patch;
    paint.lerp(coast,1-smooth(beachWidth-.25,beachWidth+.06,edge));
    paint.multiplyScalar(.94+.09*rand());
    rgb.push(paint.r,paint.g,paint.b);
    if(j&&i){
      const d=j*(nx+1)+i,a=d-nx-2,b=a+1,c=d-1;
      if(edge>-.63)indices.push(a,c,b,b,c,d);
    }
  }
  ground.setAttribute('position',new T.Float32BufferAttribute(pos,3));
  ground.setAttribute('color',new T.Float32BufferAttribute(rgb,3));
  ground.setAttribute('uv',new T.Float32BufferAttribute(uv,2));
  ground.setIndex(indices);
  ground.computeVertexNormals();
  const terrain=mat('#ffffff');
  terrain.vertexColors=true;
  terrain.map=islandPaving(rand);
  // Blend the transparent path atlas into the grass in the same draw call.
  terrain.onBeforeCompile=shader=>{
    shader.fragmentShader=shader.fragmentShader.replace('#include <map_fragment>','')
      .replace('#include <color_fragment>',`
        vec4 pavement=mapTexelToLinear(texture2D(map,vUv));
        diffuseColor.rgb*=mix(vColor.rgb,pavement.rgb,pavement.a);
      `);
  };
  mesh(ground,terrain).name='Village terrain';

  // Set the ocean shader's coastline from the actual polar profile.
  const profile=new Uint8Array(512*4);
  for(let i=0;i<512;i++)profile[i*4]=Math.round((relief.radius((i+.5)*Math.PI/256)-.8)*600);
  const shore=new T.DataTexture(profile,512,1,T.RGBAFormat);
  shore.wrapS=T.RepeatWrapping;shore.magFilter=shore.minFilter=T.LinearFilter;shore.needsUpdate=true;
  oceanUniforms.uCoast.value=shore;
  oceanUniforms.uVillage.value=1;

  // Faceted outcrops break the cliffs into shelves. Instance one irregular stone mesh.
  const rocks=[],dummy=new T.Object3D();
  function outcrop(x,y,z,w,h,d,tint){
    dummy.position.set(x,y,z);
    dummy.scale.set(w,h,d);
    dummy.rotation.set(rand()*.35,rand()*Math.PI,rand()*.42);
    dummy.updateMatrix();
    rocks.push([dummy.matrix.clone(),color(tint).multiplyScalar(.83+.25*rand())]);
  }
  for(let i=0;i<79;i++){
    const a=2*Math.PI*(i+rand()*.63)/79,r=relief.radius(a);
    const x=Math.cos(a)*7.22*r,z=Math.sin(a)*5.08*r;
    if(z>3.7&&x>-3.5&&x<3.2||z>1&&x>5.6)continue;
    const high=z<.1,sz=high?.36+rand()*.36:.13+rand()*.24;
    const h=high?(.35+.48*heights(x*.917,z*.917))*(.66+rand()*.46):sz*.78;
    outcrop(x*.977,h*.32-.16,z*.977,sz,h,sz*.94,high?'#968f83':'#c5ae88');
    outcrop(x*1.033,-.22,z*1.033,sz*.72,sz*.54,sz*.68,'#807e75');
    if(high&&i%3===0)outcrop(x*.94,h*.87-.23,z*.94,sz*.97,h*.56,sz*.81,'#b2a38f');
  }
  for(let i=0;i<94;i++){
    const z=-3.58+rand()*7.95,s=rand()*.1+.042,x=center(z)+(width(z)+rand()*.12)*(i%2?1:-1);
    if(Math.abs(z-2.17)<.43||Math.abs(z+.94)<.36)continue;
    outcrop(x,heights(x,z),z,s*1.35,s*.92,s,i%3?'#b6b6a0':'#84948a');
  }
  const rockGeo=new T.DodecahedronGeometry(1,0);
  const stoneField=new T.InstancedMesh(rockGeo,mat('#ffffff'),rocks.length);
  rocks.forEach(([matrix,tint],i)=>{stoneField.setMatrixAt(i,matrix);stoneField.setColorAt(i,tint)});
  stoneField.castShadow=stoneField.receiveShadow=true;
  world.add(stoneField);
  islandMeadow(rand);
  islandStream();
}

// Sparse low grass and waterside reeds in a single mesh, away from doorways.
function islandMeadow(rand){
  const vertices=[],colors=[];
  const blades=[new T.Color('#577c3e'),new T.Color('#65954c'),new T.Color('#a8bb56')];
  for(const c of blades)c.convertSRGBToLinear();
  function tuft(x,z,h){
    const y=heights(x,z)-.026;
    for(let j=0;j<5;j++){
      const phi=j*2.4+rand(),dx=Math.cos(phi),dz=Math.sin(phi);
      const v=h*(.6+rand()*.55),r=.034+rand()*.025;
      vertices.push(x+r*dx,y,z+r*dz,x-r*dz,y,z+r*dx,x+dx*v*.52,y+v,z+dz*v*.52);
      const col=blades[j%3];
      colors.push(col.r,col.g,col.b,col.r,col.g,col.b,col.r*1.4,col.g*1.4,col.b*1.4);
    }
  }
  for(const [cx,cz,r] of [[-6,.02,.5],[-5.3,-1.75,.48],[-2.3,-3.4,.54],[.04,-3.61,.51],
    [3.22,-3.26,.52],[4.33,-1.3,.72],[3.25,.9,.28],[-1.63,3.2,.34],[-4.1,1.25,.3],[4.97,1.76,.42]]){
    for(let j=0;j<14;j++)tuft(cx+(rand()*2-1)*r,cz+(rand()*2-1)*r,.09+rand()*.1);
  }
  for(const z of [-3.22,-2.76,-1.6,-.23,.26,1.34,2.84,3.36]){
    for(let j=0;j<6;j++){
      const v=z+.27*rand();
      tuft(relief.center(v)-(relief.width(v)+.072+rand()*.085),v,.17+rand()*.19);
    }
  }
  const geometry=new T.BufferGeometry();
  geometry.setAttribute('position',new T.Float32BufferAttribute(vertices,3));
  geometry.setAttribute('color',new T.Float32BufferAttribute(colors,3));
  geometry.computeVertexNormals();
  const material=mat('#ffffff');material.vertexColors=true;material.side=T.DoubleSide;
  mesh(geometry,material).castShadow=false;
}


// All roads share this world-space atlas. Stroke every border before the fills so
// intersections merge cleanly, including on sloped and strongly curved ground.
function islandPaving(rand){
  const c=document.createElement('canvas');
  c.width=2048;c.height=1536;
  const g=c.getContext('2d');
  g.setTransform(128,0,0,128,1024,768);
  g.lineCap='round';g.lineJoin='round';
  const routes=[];
  const lower=relief.center(2.17),upper=relief.center(-.94);
  function lane(w,points){
    const curve=new T.CatmullRomCurve3(points.map(([x,z])=>new T.Vector3(x,0,z)));
    const path=new Path2D();
    for(const p of curve.getPoints(points.length*12))path.lineTo(p.x,p.z);
    routes.push({path,w,curve});
  }
  const plaza=[-.55,2.5],crossing=[-2.07,1.08];
  lane(.61,[[-.26,4.29],[-.34,3.72],[-.61,3.14],plaza]);
  lane(.46,[plaza,[-1.37,1.88],crossing,[-2.92,.72],[-3.72,.18],[-3.93,-.12]]);
  lane(.38,[crossing,[-2.12,.18],[-1.97,-.65],[-1.34,-1.03],[-.7,-1.24]]);
  lane(.31,[[-1.97,-.65],[-2.25,-1.47],[-2.51,-2.06],[-3.25,-2.4]]);
  lane(.42,[plaza,[-.12,1.99],[.12,1.56],[-.055,1.18]]);
  lane(.35,[[-.34,3.72],[-1.27,3.83],[-2.28,4.03],[-3.05,3.94],[-3.35,3.46]]);
  lane(.32,[[-2.92,.72],[-3.28,1.1],[-3.35,1.64]]);
  lane(.48,[plaza,[.03,2.28],[lower-.75,2.17]]);
  lane(.44,[[lower+.76,2.17],[2.37,2.34],[2.73,3.06],[3.24,3.35]]);
  lane(.39,[[3.24,3.35],[3.4,2.94]]);
  lane(.36,[[3.24,3.35],[3.76,3.65],[4.37,3.47],[4.64,3.21]]);
  lane(.37,[[lower+.76,2.17],[2.19,1.6],[2.04,.83],[2.38,.1],[2.92,-.73],[3,-1.49]]);
  lane(.33,[[2.38,.1],[3.27,.31],[4.17,.16],[4.99,.06]]);
  lane(.36,[[-.7,-1.24],[-.17,-1.06],[upper-.72,-.94]]);
  lane(.35,[[upper+.72,-.94],[2.38,-.93],[2.92,-.73]]);
  for(const [extra,ink] of [[.105,'#729252'],[.064,'#ab895c'],[.03,'#f7d997'],[0,'#d7b077']]){
    g.strokeStyle=ink;
    for(const {path,w} of routes){g.lineWidth=w+extra;g.stroke(path)}
  }
  for(const {w,curve} of routes){
    const length=curve.getLength();
    for(let i=0;i<length*23;i++){
      const t=rand(),p=curve.getPointAt(t),v=curve.getTangentAt(t);
      const offset=w*(rand()-.5)*.87;
      g.fillStyle=i%3?'#f9e1af':'#cda56f';g.beginPath();
      g.ellipse(p.x+offset*v.z,p.z-offset*v.x,.012+rand()*.025,.012,rand()*3,0,Math.PI*2);g.fill();
    }
  }
  // Local stone treads up the ridge and a compass mosaic at the arrival plaza.
  for(let i=0;i<7;i++){
    const t=i/7;
    g.save();g.translate(2.39+.52*t,.08-.79*t);g.rotate(.58);
    g.fillStyle='#b19778';g.fillRect(-.235,-.064,.47,.13);
    g.fillStyle=i%2?'#f8dfa9':'#ffebbc';g.fillRect(-.22,-.06,.44,.098);g.restore();
  }
  g.translate(...plaza);
  function circle(r,fill){
    g.fillStyle=fill;g.beginPath();g.arc(0,0,r,0,Math.PI*2);g.fill();
  }
  circle(.82,'#b58c5a');circle(.79,'#ffe6b2');circle(.65,'#c29a69');circle(.625,'#efcf98');
  g.lineWidth=.015;g.strokeStyle='#ceaa79';
  for(let i=0;i<26;i++){
    g.rotate(Math.PI/13);g.beginPath();g.moveTo(.65,0);g.lineTo(.795,0);g.stroke();
  }
  circle(.49,'#cb9761');circle(.46,'#fff0c5');
  for(let i=0;i<8;i++){
    g.rotate(Math.PI/4);
    const point=i%2?.48:.32;
    for(const s of [-1,1]){
      g.beginPath();g.moveTo(0,0);g.lineTo(point,0);g.lineTo(.11,.11*s);g.closePath();
      g.fillStyle=s>0?'#579b8e':'#336f69';g.fill();
    }
  }
  circle(.087,'#e39846');
  const map=new T.CanvasTexture(c);
  map.encoding=T.sRGBEncoding;map.anisotropy=4;
  return map;
}

function islandStream(){
  const {level,center,width}=relief;
  const geometry=new T.BufferGeometry(),positions=[],indices=[],coords=[];
  const rows=240,columns=8;
  for(let j=0;j<=rows;j++){
    const z=-3.69+j*9.08/rows;
    for(let i=0;i<=columns;i++){
      const side=2*i/columns-1;
      positions.push(center(z)+side*(width(z)+.1),level(z),z);
      coords.push(side,z);
      if(j&&i){
        const d=j*(columns+1)+i,b=d-columns-1;
        indices.push(b-1,d-1,b,b,d-1,d);
      }
    }
  }
  geometry.setAttribute('position',new T.Float32BufferAttribute(positions,3));
  geometry.setAttribute('uv',new T.Float32BufferAttribute(coords,2));
  geometry.setIndex(indices);
  const material=new T.ShaderMaterial({
    uniforms:{time:oceanUniforms.uTime,weather:oceanUniforms.uMix,flash:oceanUniforms.uFlash,
      shallow:oceanUniforms.uShallow,deep:oceanUniforms.uDeep},
    side:T.DoubleSide,
    vertexShader:`varying vec2 stream;
      void main(){
        stream=uv;
        gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);
      }`,
    fragmentShader:`
      uniform float time,flash;
      uniform vec4 weather;
      uniform vec3 shallow,deep;
      varying vec2 stream;
      void main(){
        float x=stream.x,z=stream.y,t=time*.7;
        float falls=smoothstep(-2.49,-2.34,z)*(1.-smoothstep(-2.12,-1.83,z));
        float crest=sin(z*24.-t*12.+1.35*sin(x*4.+z*2.7)+.63*sin(x*9.-t));
        float glint=smoothstep(.91,1.,crest)*smoothstep(.1,.86,sin(x*10.+z*5.-t));
        float bank=smoothstep(.47,.88,abs(x));
        vec3 water=mix(vec3(.044,.36,.40),vec3(.23,.67,.57),bank);
        float froth=falls*(.41+.25*sin(x*32.+z*9.-t*11.)+.12*crest);
        water+=vec3(.65,.8,.8)*(froth+.21*glint+.013*crest+.20*flash);
        water*=1.-.55*weather.w-.30*weather.y-.18*weather.z;
        water=mix(water,mix(deep,shallow,.83),smoothstep(3.7,4.61,z));
        gl_FragColor=vec4(water,1.);
        #include <tonemapping_fragment>
        #include <encodings_fragment>
      }`
  });
  const stream=mesh(geometry,material);
  stream.castShadow=false;
  stream.name='Spring to sea';
}


function islandCrossings(){
  const timber=mat('#b07243'),gold=mat('#d89a59'),rail=mat('#855232'),post=mat('#fff0bb');
  post.emissive.set('#ffae43').convertSRGBToLinear();
  post.emissiveIntensity=0;
  function bridge(z,span,depth,deck){
    const x=relief.center(z);
    const y=f=>deck+.025+.135*Math.sin(Math.PI*f);
    const n=13;
    for(let i=0;i<n;i++){
      const f=(i+.5)/n;
      const plank=box(x+span*(f-.5),y(f)-.053,z,span/n-.006,.105,depth,i%3?gold:timber);
      plank.rotation.z=Math.atan(.135*Math.PI/span*Math.cos(f*Math.PI));
    }
    for(const sign of [-1,1]){
      const side=z+sign*(depth/2-.028);
      for(let j=0;j<=4;j++){
        const f=j/4,u=x+(f-.5)*span,v=y(f);
        box(u,v+.134,side,.064,.52,.064,rail);
        cyl(u,v+.416,side,.051,.055,.062,post,6);
        if(!j)continue;
        for(const h of [.33,-.085])beam([u-span/4,y(f-.25)+h,side],[u,v+h,side],h>0?.049:.096,rail);
      }
    }
  }
  for(const b of relief.crossings)bridge(b.z,b.span,b.depth,b.deck);

  // A curved, pile-supported boardwalk follows the eastern beach to the cabin door.
  const walk=new T.CatmullRomCurve3([[4.5,.69,3.38],[5.05,.61,3.18],[5.74,.54,3.17],
    [6.44,.51,2.98],[6.6,.51,2.46]].map(p=>new T.Vector3(...p)));
  const count=19,steps=walk.getSpacedPoints(count);
  const railEnds=new Map(),boardVertices=[],boardColors=[];
  let previous;
  for(let i=0;i<=count;i++){
    const f=i/count,p=steps[i],dir=walk.getTangentAt(f).setY(0).normalize();
    const across=new T.Vector3(dir.z,0,-dir.x);
    // Adjacent planks reuse the same two edge points, including the curved corner.
    const section=[-.308,.308].map(d=>p.clone().addScaledVector(across,d));
    if(previous){
      const [a,b]=previous,[c,d]=section;
      const down=new T.Vector3(0,-.099,0);
      function face(u,v,w,r,material){
        for(const vertex of [u,v,w,v,r,w]){
          boardVertices.push(vertex.x,vertex.y,vertex.z);
          boardColors.push(...material.color.toArray());
        }
      }
      face(a,b,c,d,i%3?gold:timber);
      face(a,c,a.clone().add(down),c.clone().add(down),rail);
      face(b,d,b.clone().add(down),d.clone().add(down),rail);
    }
    previous=section;
    if(i%3===0||i===count){
      for(const side of [-1,1]){
        const a=p.clone().addScaledVector(across,.274*side);
        const height=a.y+.99;
        cyl(a.x,height/2-.69,a.z,.045,.06,height,rail,7);
        cyl(a.x,a.y+.309,a.z,.052,.052,.048,post,7);
        const top=[a.x,a.y+.23,a.z];
        if(railEnds.has(side))beam(railEnds.get(side),top,.038,timber);
        railEnds.set(side,top);
      }
    }
  }
  const panels=new T.BufferGeometry();
  panels.setAttribute('position',new T.Float32BufferAttribute(boardVertices,3));
  panels.setAttribute('color',new T.Float32BufferAttribute(boardColors,3));
  panels.computeVertexNormals();
  const finish=mat('#ffffff');finish.side=T.DoubleSide;finish.vertexColors=true;
  mesh(panels,finish).name='Cabin boardwalk';
  return post;
}
