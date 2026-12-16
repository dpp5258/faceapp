// Low-poly scenery built from the same Three.js primitives as the island home.
export function buildFair(T, scene) {
  const colors = {
    grass: 0x8eb36d, earth: 0x927354, sand: 0xe4c18b, path: 0xf9dba7,
    pine: 0x356854, leaf: 0x659959, spring: 0xa2bd61, cream: 0xffefca,
    wood: 0x9a6546, coral: 0xe97559, lavender: 0x9480bb, gold: 0xf1ba59,
    lake: 0x58a8a4, road: 0x557b73, mint: 0x80ba9d,
  };
  const materials = new Map();
  const group = (parent, x = 0, y = 0, z = 0) => {
    const item = new T.Group();
    item.position.set(x, y, z);
    parent.add(item);
    return item;
  };

  function mesh(parent, geometry, color, x, y, z) {
    if (!materials.has(color)) {
      materials.set(color, new T.MeshStandardMaterial({
        color: new T.Color(color).convertSRGBToLinear(),
        roughness: .86,
        flatShading: true,
      }));
    }
    const item = new T.Mesh(geometry, materials.get(color));
    item.position.set(x, y, z);
    item.castShadow = item.receiveShadow = true;
    parent.add(item);
    return item;
  }
  const box = (p, w, h, d, c, x, y, z) => mesh(p, new T.BoxGeometry(w, h, d), c, x, y, z);
  const cylinder = (p, r1, r2, h, c, x, y, z, sides = 24) =>
    mesh(p, new T.CylinderGeometry(r1, r2, h, sides), c, x, y, z);
  const stone = (p, r, c, x, y, z) => mesh(p, new T.IcosahedronGeometry(r, 1), c, x, y, z);
  const flatRing = (p, r, tube, c, x, y, z) => {
    const ring = mesh(p, new T.TorusGeometry(r, tube, 6, 46), c, x, y, z);
    ring.rotation.x = -Math.PI / 2;
    return ring;
  };

  const island = group(scene);
  for (const [radius, top, depth, color] of [
    [10.25, -1.06, .66, colors.earth],
    [10.0, -.64, .42, colors.sand],
    [9.55, 0, .64, colors.grass],
  ]) {
    const layer = cylinder(island, radius, radius + .25, depth, color, 0, top - depth / 2, 0, 32);
    const vertices = layer.geometry.attributes.position;
    for (let i = 0; i < vertices.count; i++) {
      const x = vertices.getX(i);
      const z = vertices.getZ(i);
      const angle = Math.atan2(z, x);
      const curve = 1 + .035 * Math.sin(angle * 3 + .6) + .022 * Math.sin(angle * 5);
      vertices.setX(i, x * curve * 1.13);
      vertices.setZ(i, z * curve * .89);
    }
    layer.geometry.computeVertexNormals();
  }

  function tree(parent, x, z, size, kind = 0) {
    cylinder(parent, .13 * size, .22 * size, 1.45 * size, colors.wood, x, .7 * size, z, 7);
    for (const [dx, y, dz, r, color] of [
      [0, 2.05, 0, .82, kind ? colors.spring : colors.leaf],
      [-.51, 1.73, .09, .63, colors.leaf],
      [.48, 1.77, -.1, .61, kind ? colors.leaf : colors.pine],
    ]) stone(parent, r * size, color, x + dx * size, y * size, z + dz * size);
  }

  for (const [x, z, s, kind] of [
    [-7.4, -4.4, 1.2, 0], [-3.8, -6.4, .85, 1], [3.75, -6.75, .8, 0], [7.4, -4.2, 1.15, 1],
    [9, -.1, 1.15, 0], [-9.1, .7, 1.2, 0], [7.8, 4.2, .85, 1], [-7.4, 4.5, .8, 1],
  ]) tree(island, x, z, s, kind);

  let seed = 44;
  const random = () => {
    seed = (Math.imul(1664525, seed) + 1013904223) >>> 0;
    return seed / 4294967296;
  };
  for (let i = 0; i < 40; i++) {
    const angle = i / 40 * Math.PI * 2;
    if (Math.abs(Math.cos(angle)) < .16) continue;
    const radius = 8.5 + random() * .40;
    const color = i % 3 === 0 ? colors.spring : colors.pine;
    stone(island, .13 + random() * .22, color, Math.cos(angle) * radius * 1.12, .17, Math.sin(angle) * radius * .88);
  }

  // The paths connect the dock, the plaza and all four game landmarks.
  const locations = [
    ['apple', -4.85, 3.35, colors.coral, 3.12],
    ['exercise', -5.15, -3.28, colors.mint, 3.55],
    ['dodge', 4.95, 3.13, colors.gold, 2.55],
    ['blink', 5.1, -3.45, colors.lavender, 3.55],
  ];
  cylinder(island, 1.65, 1.7, .10, colors.path, 0, .055, 0, 32);
  for (const [, x, z] of locations) {
    const path = box(island, 1.08, .07, Math.hypot(x, z), colors.path, x / 2, .045, z / 2);
    path.rotation.y = Math.atan2(x, z);
  }

  for (let i = 0; i < 12; i++) {
    box(island, 2.2, .15, .27, i % 2 === 0 ? 0xc19264 : 0xdbad7c, 0, .08, 6.2 + i * .28);
  }
  for (const x of [-1.05, 1.05]) {
    for (const z of [6.4, 7.85, 9.15]) cylinder(island, .095, .11, .86, colors.wood, x, .26, z, 9);
    box(island, .08, .09, 2.75, colors.wood, x, .64, 7.8);
  }
  box(island, 1, .06, 6.5, colors.path, 0, .02, 3.05);

  // A small fountain in the center of the paths.
  cylinder(island, .55, .60, .23, colors.cream, 0, .17, 0);
  cylinder(island, .43, .43, .055, colors.lake, 0, .30, 0);
  cylinder(island, .08, .16, .60, colors.cream, 0, .48, 0, 10);
  stone(island, .15, 0xc5e7d5, 0, .86, 0);

  const stations = new Map(locations.map(([id, x, z, color, pinHeight]) => {
    const model = group(island, x, 0, z);
    cylinder(model, 2.2, 2.26, .19, colors.cream, 0, .10, 0, 24);
    const ring = flatRing(island, 2.33, .048, color, x, .13, z);
    ring.visible = false;
    return [id, { model, ring, anchor: new T.Vector3(x, pinHeight+.68, z) }];
  }));

  const orchard = stations.get('apple').model;
  tree(orchard, -.83, -.45, .92, 1);
  const apple = stone(orchard, .83, colors.coral, .62, 1.02, .25);
  apple.scale.set(1.04, 1, .94);
  const exercise = stations.get('exercise').model;
  box(exercise, 2.25, .14, 1.5, colors.mint, 0, .25, .42);
  box(exercise, 1.80, 2.02, .20, colors.wood, 0, 1.28, -.45);
  box(exercise, 1.53, 1.73, .08, 0xb4dad3, 0, 1.28, -.31);
  const reflection = box(exercise, .19, 1.45, .014, 0xe9f3db, .25, 1.30, -.258);
  reflection.rotation.z = -.37;
  for (const x of [-1.11, 1.11]) {
    box(exercise, .18, 1.08, .19, colors.wood, x, .74, -.47);
    stone(exercise, .27, colors.leaf, x * 1.2, .47, .67);
  }

  const racing = stations.get('dodge').model;
  const track = flatRing(racing, 1.30, .32, colors.road, 0, .26, 0);
  track.scale.set(1.1, .88, .41);
  for (let i = 0; i < 12; i++) {
    const angle = i * Math.PI / 6;
    const line = box(racing, .29, .018, .075, colors.cream, 1.43 * Math.cos(angle), .403, 1.14 * Math.sin(angle));
    line.rotation.y = -angle - Math.PI / 2;
  }
  const car = group(racing, .49, .42, .99);
  car.rotation.y = -.55;
  box(car, .68, .23, .91, colors.coral, 0, .18, 0);
  box(car, .49, .25, .49, colors.gold, 0, .39, -.05);
  for (const x of [-.33, .33]) {
    for (const z of [-.28, .28]) {
      const wheel = cylinder(car, .15, .15, .095, colors.pine, x, .13, z, 12);
      wheel.rotation.z = Math.PI / 2;
    }
  }
  cylinder(racing, .037, .048, 1.69, colors.wood, -.92, 1.05, -.88, 9);
  box(racing, .64, .36, .05, colors.gold, -.60, 1.76, -.88);

  const blink = stations.get('blink').model;
  const board = group(blink, 0, 1.19, -.32);
  board.rotation.x = -.16;
  box(board, 2.16, 1.94, .23, colors.lavender, 0, 0, 0);
  for (let i = 0; i < 9; i++) {
    const x = (i % 3 - 1) * .60;
    const y = (1 - Math.floor(i / 3)) * .54;
    box(board, .49, .43, .055, colors.cream, x, y, .13);
    const bean = stone(board, .13, i === 4 || i === 7 ? colors.gold : 0xb6a5d2, x, y, .19);
    bean.scale.y = .73;
  }

  return decorateFair({T, island, stations, colors, group, box, stone, cylinder, flatRing, mesh, car, board, apple});
}

// The moving parts stay in their own groups; station hit tests include the props.
function decorateFair({T, island, stations, colors:c, group, box, stone, cylinder, flatRing, mesh, car, board, apple}) {
  const bulb = 0xffd573;
  const palette = [c.coral, c.gold, c.mint, c.lavender];
  const moving = [];
  function pole(p, start, end, width, color) {
    const a = new T.Vector3(...start), b = new T.Vector3(...end);
    const mid = a.clone().lerp(b,.5);
    const rod = box(p,width,a.distanceTo(b),width,color,...mid.toArray());
    rod.quaternion.setFromUnitVectors(new T.Vector3(0,1,0),b.sub(a).normalize());
  }
  function flags(x1,z1,x2,z2) {
    const at = t => [x1+(x2-x1)*t,2.25-.36*Math.sin(t*Math.PI),z1+(z2-z1)*t];
    for (const t of [0,1]) {
      const [x,y,z] = at(t);
      cylinder(island,.04,.06,y,c.wood,x,y/2,z,6);
      stone(island,.13,bulb,x,y,z);
    }
    for(let i=0;i<9;i++) {
      pole(island,at(i/9),at((i+1)/9),.025,c.wood);
      const [x,y,z] = at((i+.5)/9);
      const flag=cylinder(island,.18,0,.34,palette[i%4],x,y-.17,z,4);
      flag.rotation.y=Math.atan2(x2-x1,z2-z1);
    }
  }
  flags(-9,-1.9,-7.15,1.6);
  flags(7.15,1.6,9,-1.9);
  flags(-3.6,5.8,-1.45,7.2);
  flags(1.45,7.2,3.6,5.8);
  // Small rest areas on either side of the landing.
  for(const side of [-1,1]){
    const bench=group(island,side*3.85,0,5.55);
    bench.rotation.y=side*.5;
    for(const z of [-.18,0,.18])box(bench,1.55,.09,.16,0xbb7950,0,.43,z);
    for(const dx of [-.57,.57]){
      box(bench,.09,.87,.09,c.wood,dx,.44,-.19);
      box(bench,.09,.43,.09,c.wood,dx,.215,.19);
    }
    box(bench,1.55,.26,.1,0xbb7950,0,.75,-.2);
    for(const z of [6.4,9.15]){
      cylinder(island,.105,.105,.22,bulb,side*1.05,.81,z,8);
      cylinder(island,0,.17,.14,c.wood,side*1.05,.99,z,8);
    }
  }

  // Ferris wheel with independently hanging cabins.
  const wheelBase=group(island,0,0,-5.48);
  box(wheelBase,4.25,.24,1.9,c.wood,0,.15,0);
  for (const z of [-.51,.51]) {
    for (const x of [-1.58,1.58]) pole(wheelBase,[x,.24,z],[0,2.86,z],.17,c.coral);
  }
  const wheel=group(wheelBase,0,2.86,0);
  const cabins=[];
  for(const z of [-.30,.30]){
    mesh(wheel,new T.TorusGeometry(2.2,.078,6,44),c.cream,0,0,z);
    mesh(wheel,new T.TorusGeometry(1.88,.052,6,44),c.coral,0,0,z);
  }
  for(let i=0;i<10;i++){
    const a=i*Math.PI/5, x=Math.cos(a)*2.2, y=Math.sin(a)*2.2;
    pole(wheel,[0,0,.27],[x,y,.27],.052,c.cream);
    stone(wheel,.105,bulb,x,y,.35);
    const cabin=group(wheel,x,y,0);
    cabins.push(cabin);
    cylinder(cabin,.41,.30,.39,palette[i%4],0,-.26,0,8);
    cylinder(cabin,.18,.43,.16,palette[i%4],0,.23,0,8);
    for(const dx of [-.24,.24])box(cabin,.042,.48,.05,c.wood,dx,0,.16);
  }
  const hub=cylinder(wheel,.43,.43,1.35,c.coral,0,0,0);
  hub.rotation.x=Math.PI/2;
  stone(wheel,.24,bulb,0,0,.71);
  moving.push(t=>{wheel.rotation.z=t*.22;for(const cabin of cabins)cabin.rotation.z=-wheel.rotation.z});

  const fountain=group(island);
  flatRing(fountain,1.03,.14,c.cream,0,.26,0);
  cylinder(fountain,1,1,.13,0x53b8c8,0,.21,0);
  cylinder(fountain,.52,.24,.3,0x79d5cf,0,.82,0);
  for(let i=0;i<8;i++){
    const a=i*Math.PI/4, drop=stone(fountain,.09,0xbceff2,0,0,0);
    moving.push(t=>{
      const k=(t*1.2+i*.35)%1;
      drop.position.set(Math.cos(a)*k*.95,1.02+2*k-2.65*k*k,Math.sin(a)*k*.95);
    });
  }
  for(const x of [-8.65,8.65]){
    const bouquet=group(island,x,0,-2.55);
    for(let i=0;i<3;i++){
      const pos=[(i-1)*.52,3.75+(i%2)*.64,.25*(i%2)];
      stone(bouquet,.46,palette[(i+(x>0?1:0))%4],...pos).scale.y=1.22;
      pole(bouquet,[0,.25,0],pos,.024,c.cream);
    }
    moving.push(t=>{bouquet.rotation.z=.064*Math.sin(t*1.2+x)});
  }

  // Market awnings, lightbulbs, fruit crates and an illuminated bean board.
  function canopy(model, height, width, tint, depth) {
    for(const x of [-width*.45,width*.45]) cylinder(model,.06,.075,height,c.wood,x,height/2,-.72,7);
    for(let i=0;i<9;i++){
      const x=(i-4)*width/9, color=i%2?c.cream:tint;
      box(model,width/9+.005,.15,depth,color,x,height,-.52).rotation.x=.14;
      const edge=-.52+depth/2;
      box(model,width/9,.24,.12,color,x,height-.17,edge);
      stone(model,.064,bulb,x,height-.32,edge);
    }
  }
  const orchard=stations.get('apple').model;
  const gym=stations.get('exercise').model;
  const booth=stations.get('blink').model;
  const circuit=stations.get('dodge').model;
  canopy(gym,2.65,3.6,c.mint,2.1);
  canopy(booth,2.6,3.6,c.lavender,2.1);
  const market=group(orchard,1.35,0,-.16);
  canopy(market,2.4,1.96,c.coral,1.5);
  box(market,1.85,.75,1,c.wood,0,.63,-.12);
  for(let i=0;i<6;i++)box(market,.28,.61,.09,i%2?0xc58c5c:0xd8a370,(i-2.5)*.3,.66,.4);
  for(let i=0;i<8;i++)stone(market,.19,i%3?0xe84c36:c.spring,(i%4-1.5)*.4,1.13,Math.floor(i/4)*.4-.26);
  for(const [x,y,z] of [[-.94,1.97,.33],[-1.44,1.58,.11],[-.42,2.2,.14]]){
    stone(orchard,.19,0xd94a39,x,y,z);
  }
  apple.position.set(-.36,.72,1.04);
  apple.scale.setScalar(.51);
  const basket=group(orchard,-.36,0,1.04);
  cylinder(basket,.61,.47,.5,c.wood,0,.48,0,12);
  flatRing(basket,.59,.055,c.gold,0,.72,0);
  moving.push(t=>{
    const k=(t*.49)%1;
    apple.position.y=2.35-1.55*Math.min(1,k*k*2.2);
    apple.scale.setScalar(.51*Math.min(1,k*9,(1-k)*9));
    basket.rotation.z=Math.sin(k*Math.PI*8)*.08;
  });
  const beans=board.children.filter(obj=>obj.geometry.type==='IcosahedronGeometry');
  for(const bean of beans)bean.material=bean.material.clone();
  moving.push(t=>{
    beans.forEach((bean,i)=>{
      const active=Math.floor(t*2.3)%9===i;
      bean.material.emissive.set(active?0xffb340:0);
      bean.position.z=active?.4:.19;
    });
    car.position.set(1.43*Math.cos(t),.42,1.14*Math.sin(t));
    car.rotation.y=Math.atan2(-1.43*Math.sin(t),1.14*Math.cos(t));
  });
  for(const x of [-1.32,1.32])box(circuit,.09,1.65,.1,c.wood,x,1,-1.03);
  for(let i=0;i<10;i++)for(let j=0;j<2;j++){
    box(circuit,.286,.2,.1,(i+j)%2?c.cream:0x354348,(i-4.5)*.286,1.7+j*.2,-1.02);
  }

  // Four residents: bear, corgi, fox and rabbit.
  function resident(parent,x,z,kind){
    const pet=group(parent,x,.2,z);
    const fur=[0xa65d3c,0xe69a4a,0xe47545,0xfff5df][kind];
    for(const side of [-1,1]){
      cylinder(pet,.10,.12,.25,c.wood,.15*side,.12,0,7);
      const ear=stone(pet,.16,fur,side*.27,1.21,0);
      ear.scale.y=[1,1.7,1.6,2.55][kind]; ear.rotation.z=-side*.21;
      if(kind===3)ear.position.y+=.15;
    }
    stone(pet,.36,palette[kind],0,.46,0).scale.y=1.15;
    const head=group(pet,0,.98,0);
    stone(head,.47,fur,0,0,0).scale.y=.87;
    stone(head,.25,c.cream,0,-.12,.30).scale.set(1,.72,.65);
    stone(head,.069,0x382f30,0,-.05,.48);
    for(const side of [-1,1])stone(head,.056,0x242831,side*.19,.055,.408);
    const restX=pet.position.x;
    moving.push(t=>{
      head.rotation.z=Math.sin(t*2+kind)*.13;
      pet.position.x=restX+.19*Math.sin(t*1.5+kind);
      pet.position.y=.21+.048*Math.abs(Math.sin(t*3));
    });
    return pet;
  }
  resident(orchard,-1.34,.92,0);
  const coach=resident(gym,0,.95,1);
  const fox=resident(circuit,1.42,1.14,2);
  resident(booth,1.31,.89,3);
  moving.push(t=>{coach.rotation.y=.55*Math.sin(t*1.6);fox.rotation.y=-.55+.26*Math.cos(t*2)});
  const bulbs=stone(island,.155,bulb,0,1.24,0).material;
  bulbs.emissive.set(0xffaa39).convertSRGBToLinear();
  return {stations,bulbs,animate(t,beat){
    fountain.scale.y=beat==null ? 1 : 1+.55*(1-beat)**2;
    for(const action of moving)action(t);
  }};
}
