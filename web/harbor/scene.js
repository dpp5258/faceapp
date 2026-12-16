// The ferry and pier share the island renderer. Distances are in island world units.
function buildHarbor(){
  const {PI,sin,cos}=Math;
  const lerp=T.MathUtils.lerp, smooth=T.MathUtils.smoothstep;
  const group=(parent,x=0,y=0,z=0)=>{
    const g=new T.Group();parent.add(g);g.position.set(x,y,z);return g;
  };
  const port=group(world);
  const timber=mat('#a56235'),honey=mat('#e5a761'),cream=mat('#fff3cc'),brass=mat('#f4ba4a');
  const navy=mat('#17405a'),sea=mat('#197f87'),orange=mat('#ed6040'),rope=mat('#ebce90');
  const ink=mat('#31263a'),leather=mat('#75412b'),skin=mat('#ffbd87'),hair=mat('#512e26');
  const lit=new T.MeshStandardMaterial({color:0xffe5a4,emissive:0xffaf41});
  const ballGeo=new T.IcosahedronGeometry(1,1);
  function oval(parent,m,x,y,z,w,h,d){
    const o=mesh(ballGeo,m,x,y,z,parent);o.scale.set(w,h,d);return o;
  }
  function lantern(parent,x,y,z){
    cyl(x,y,z,.074,.068,.18,lit,8,parent);
    cyl(x,y+.13,z,.026,.119,.085,navy,8,parent);
    cyl(x,y-.105,z,.09,.09,.035,brass,8,parent);
  }
  // The eastern side is open for boarding. The inner end slopes up to the path.
  const pierHeight=z=>.32+Math.min(.365,Math.max(0,5.68-z)*.41);
  for(let i=0;i<16;i++){
    const z=4.28+i*.18;
    const plank=box(-.26,pierHeight(z)-.06,z,1.36,.12,.173,i%3?honey:timber,port);
    if(z<5.68&&z>4.79)plank.rotation.x=.39;
  }
  for(const x of [-.84,.32]){
    box(x,.135,6.1,.14,.16,1.98,timber,port);
    for(const z of [5.34,6.14,6.94]){
      const tall=x<0||z===5.34, y=tall ? .89 : .45;
      cyl(x,(y-.65)/2,z,.085,.11,y+.65,leather,9,port);
      cyl(x,y,z,.097,.097,.052,cream,10,port);
      for(let i=0;i<2;i++)cyl(x,y-.085-i*.052,z,.094,.094,.04,rope,10,port);
      if(tall&&z!==6.14)lantern(port,x,y+.14,z);
    }
  }
  for(const z of [5.34,6.14]){
    const line=new T.QuadraticBezierCurve3(new T.Vector3(-.84,.8,z),new T.Vector3(-.84,.46,z+.4),new T.Vector3(-.84,.8,z+.8));
    mesh(new T.TubeGeometry(line,10,.023,5,false),rope,0,0,0,port);
  }
  const sign=group(port,-1.25,1.38,5.12);
  sign.rotation.y=.26;
  box(0,-.46,0,.095,1.16,.105,timber,sign);
  box(0,0,0,1.46,.53,.1,timber,sign);
  const board=signBoard('岛民码头',1.38,.445,'#165163');board.position.z=.055;sign.add(board);
  const buoy=mesh(new T.TorusGeometry(.173,.044,8,28),orange,-.79,.43,6.5,port);
  buoy.rotation.y=1.15;
  for(let i=0;i<4;i++){
    const stripe=mesh(new T.TorusGeometry(.173,.046,7,6,.43),cream,0,0,0,buoy);
    stripe.rotation.z=i*PI/2-.21;
  }

  // Build an open, double-ended launch with flared sides and a raised bow.
  const ferry=group(world);
  const stations=[[-1.08,.045,.145],[-.74,.423,.056],[-.28,.52,.01],[.44,.52,.015],[.88,.39,.065],[1.06,.12,.105]];
  function hullBand(low,high,m){
    const points=[];
    const point=([z,w,rise],y,side)=>[side*w*(.72+.28*smooth(y,-.1,.4)),y+rise,z];
    for(let i=1;i<stations.length;i++)for(const side of [-1,1]){
      const a=stations[i-1],b=stations[i];
      const p=point(a,low,side),q=point(b,low,side),r=point(b,high,side),s=point(a,high,side);
      points.push(...p,...q,...r,...p,...r,...s);
    }
    const geo=new T.BufferGeometry();
    geo.setAttribute('position',new T.Float32BufferAttribute(points,3));geo.computeVertexNormals();
    const paint=m.clone();paint.side=T.DoubleSide;
    mesh(geo,paint,0,0,0,ferry);
  }
  hullBand(-.18,.14,navy);hullBand(.14,.305,sea);hullBand(.305,.385,cream);hullBand(.385,.44,timber);
  for(const [z,w,rise] of [stations[0],stations.at(-1)])box(0,.18+rise,z,w*2,.52,.043,sea,ferry);
  for(let i=0;i<12;i++){
    const z=-.887+i*.16;
    box(0,.222,z,.92-.62*smooth(Math.abs(z),.37,1.05),.058,.155,i%3?honey:timber,ferry);
  }
  for(const z of [-.66,.15,.73])box(0,.476,z,.91,.085,.216,honey,ferry);
  for(const side of [-1,1]){
    for(const z of [-.44,.46]){
      const fender=oval(ferry,cream,side*.5,.24,z,.088,.18,.09);
      fender.rotation.z=side*.2;
      box(side*.5,.407,z,.033,.12,.028,navy,ferry);
    }
  }
  cyl(.2,.775,.79,.022,.026,.85,timber,8,ferry);
  const pennant=mesh(new T.ConeGeometry(.125,.33,3),orange,.2,1.06,.95,ferry);
  pennant.rotation.x=PI/2;
  lantern(ferry,0,.68,-.93);
  const bowLight=new T.PointLight('#ffd691',0,2.3,2);
  bowLight.position.set(0,.95,-.84);ferry.add(bowLight);
  const glow=new T.Sprite(new T.SpriteMaterial({map:lampHalo.material.map,transparent:true,depthWrite:false,
    blending:T.AdditiveBlending,color:0xffca61}));
  glow.position.set(0,.7,-.94);glow.scale.setScalar(1.1);ferry.add(glow);

  // A little traveller in a straw hat. Hips, knees, shoulders and neck pivot separately.
  const person=group(world),body=group(person),head=group(body,0,.672,0);
  cyl(0,.22,0,.174,.215,.405,sea,12,body);
  cyl(0,.095,0,.21,.218,.071,cream,12,body);
  cyl(0,.402,0,.173,.19,.075,orange,12,body);
  oval(head,hair,0,.04,-.049,.331,.322,.308);
  oval(head,skin,0,0,.042,.31,.291,.298);
  const limbs=[];
  for(const side of [-1,1]){
    const arm=group(body,side*.2,.349,0);
    cyl(0,-.103,0,.084,.077,.22,sea,9,arm);
    cyl(0,-.211,0,.079,.078,.048,cream,9,arm);
    oval(arm,skin,0,-.303,0,.069,.108,.075);
    const thigh=group(person,side*.106,0,0);
    cyl(0,-.105,0,.098,.086,.247,navy,9,thigh);
    const shin=group(thigh,0,-.211,0);
    cyl(0,-.096,0,.078,.069,.198,cream,9,shin);
    oval(shin,leather,0,-.19,.034,.091,.079,.144);
    limbs.push({side,arm,thigh,shin});
    oval(head,skin,side*.29,-.02,.015,.068,.077,.063);
    oval(head,ink,side*.119,.009,.317,.027,.047,.026);
    oval(head,cream,side*.115,.024,.338,.009,.013,.008);
    oval(head,mat('#ee856e'),side*.187,-.05,.274,.049,.023,.023);
    oval(head,hair,side*.21,.165,.195,.118,.086,.072).rotation.z=side*-.62;
    box(side*.122,.274,.156,.036,.27,.049,leather,body);
  }
  mesh(new T.TorusGeometry(.044,.008,5,12,PI),ink,0,-.048,.331,head).rotation.z=PI;
  cyl(0,.218,0,.442,.45,.045,brass,24,head);
  cyl(0,.315,0,.244,.321,.189,honey,18,head);
  cyl(0,.274,0,.306,.328,.075,orange,18,head);
  oval(body,leather,0,.21,-.213,.205,.227,.12);
  box(0,.18,-.303,.3,.221,.071,timber,body);
  box(0,.27,-.324,.33,.115,.056,honey,body);
  box(0,.225,-.362,.065,.087,.025,brass,body);

  const foam=Array.from({length:28},(_,i)=>{
    const f=oval(world,cream,0,0,0,.08,.03,.12);
    f.castShadow=f.receiveShadow=false;return f;
  });
  const gulls=[0,1,2].map(()=>{
    const bird=group(world);
    oval(bird,cream,0,0,0,.049,.047,.154);
    const wings=[-1,1].map(side=>{
      const wing=group(bird);
      oval(wing,cream,side*.15,0,0,.19,.025,.082);
      oval(wing,navy,side*.332,-.02,.018,.088,.021,.048);
      return wing;
    });
    return {bird,wings};
  });
  // The island caches its sun shadow map. Never bake a moving actor into the dock.
  for(const obj of [person,ferry,...gulls.map(g=>g.bird)])obj.traverse(o=>{o.castShadow=false});
  const shade=mesh(new T.PlaneGeometry(.86,.55),new T.MeshBasicMaterial({
    map:lampHalo.material.map,transparent:true,depthWrite:false,color:0x331e12,opacity:.6
  }),0,0,0,world);
  shade.rotation.x=-PI/2;shade.castShadow=shade.receiveShadow=false;
  const waterLevel=(x,z,t)=>water.position.y+oceanUniforms.uHeight.value*(.065*sin(x*1.05+t*1.3)+.035*cos(z*1.4+t*.9));


  function pose(progress,t,leaving){
    const travel=1-smooth(progress,-.09,.5);
    const x=1.005+travel*travel*1.86,z=6.79+travel*11.3;
    const y=waterLevel(x,z,t), swell=oceanUniforms.uHeight.value;
    ferry.position.set(x,y,z);
    ferry.rotation.set(.038*cos(1.37*t)*swell,Math.atan(.33*travel),.043*sin(1.82*t)*swell);
    const lamps=pathBulb.emissiveIntensity;
    bowLight.intensity=lamps*.53;lit.emissiveIntensity=.15+lamps;glow.material.opacity=.4*lamps;
    const speed=smooth(travel,0,.18);
    for(const [i,f] of foam.entries()){
      f.visible=speed>0;
      if(!f.visible)continue;
      const age=(t*1.3+Math.floor(i/2)/14)%1,side=i%2?1:-1;
      const tail=(leaving?-1:1)*age*2.1;
      const xx=x+side*(.47+age*.73)+tail*sin(ferry.rotation.y),zz=z+tail;
      f.position.set(xx,waterLevel(xx,zz,t)+.018,zz);
      const size=speed*(1-age)*(.088+.03*sin(i*23));
      f.scale.set(size,size*.51,size*2.18);f.rotation.y=side*.5;
    }
    const rise=smooth(progress,.483,.565),cross=smooth(progress,.56,.7),walk=smooth(progress,.7,.857);
    const phase=walk*PI*6, stride=sin(walk*PI);
    const footZ=z+.12-.245*rise-2.22*walk;
    const deck=lerp(y+.249,pierHeight(footZ),cross);
    person.position.set(lerp(x,-.22,cross),deck+.345+.136*rise+.296*sin(cross*PI)+.037*Math.abs(sin(phase))*stride,footZ);
    const lookBack=smooth(progress,.835,.904);
    shade.visible=cross>.87;
    shade.position.set(person.position.x,deck+.018,footZ);
    shade.rotation.x=-PI/2+(footZ<5.68&&footZ>4.79 ? .39 : 0);
    person.rotation.y=leaving
      ? 1.54*smooth(progress,.42,.56)*(1-smooth(progress,.66,.76))
      : PI+1.57*smooth(progress,.37,.55)-1.57*smooth(progress,.666,.745)-PI*lookBack;
    body.rotation.x=.23*sin(rise*PI)+.085*stride;
    head.rotation.y=.28*sin(t*1.6);
    for(const {side,arm,thigh,shin} of limbs){
      const swing=side*sin(phase)*stride;
      thigh.rotation.x=-1.5*(1-rise)+.58*swing+side*.59*sin(2*PI*cross);
      shin.rotation.x=1.5*(1-rise)+.51*Math.max(0,swing)+.59*sin(PI*cross);
      arm.rotation.x=-.45*swing-.44*(1-rise);
      arm.rotation.z=side*(.13+.58*sin(PI*cross));
      const wave=leaving?smooth(progress,.2,.46)*(1-rise):lookBack*(1-smooth(progress,.94,1));
      if(side===1)arm.rotation.z+=wave*(2.25+.31*sin(t*13));
    }
    for(const [i,{bird,wings}] of gulls.entries()){
      const a=t*.23+i*.21;
      bird.position.set(3.9*sin(a)-4,2.62+i*.39+.17*cos(t+i),6.6+2.7*cos(a)+i*.6);
      bird.rotation.y=PI/2+a;bird.rotation.z=.14*cos(a);
      wings.forEach((w,j)=>w.rotation.z=(j?1:-1)*(.19+.51*sin(t*5+i)));
    }
  }
  // Blend directly into the user's orbit. The view never overwrites a saved camera angle.
  function frame(progress,t,leaving,focus,away){
    pose(progress,t,leaving);
    person.visible=ferry.visible=!away;
    if(away)shade.visible=false;
    const mix=focus||1-smooth(progress,.797,1);
    if(!mix)return;
    const approach=smooth(progress,.04,.54);
    const {x,z}=ferry.position;
    const from=new T.Vector3(x+lerp(2.95,2.86,approach),lerp(3.48,2.83,approach),z+lerp(8.3,4.96,approach));
    const aim=new T.Vector3(lerp(x-.33,-.02,approach),lerp(1.04,.72,approach),z-lerp(.55,.34,approach));
    if(focus){
      const shift=Math.min(1.65,3.12*420/root.clientHeight);
      aim.x+=shift;from.x+=shift;aim.z-=.45;from.z-=.45;
    }
    const target=camera.getWorldDirection(new T.Vector3()).multiplyScalar(distance).add(camera.position);
    camera.position.lerp(from,mix);
    camera.lookAt(target.lerp(aim,mix));
  }
  const pick=new T.Raycaster(),pointer=new T.Vector2();
  function hit(event){
    const r=renderer.domElement.getBoundingClientRect();
    pointer.set(2*(event.clientX-r.left)/r.width-1,1-2*(event.clientY-r.top)/r.height);
    pick.setFromCamera(pointer,camera);
    return pick.intersectObjects([port,ferry,person],true).length>0;
  }
  return {frame,hit};
}
