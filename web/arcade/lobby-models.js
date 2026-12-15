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

  const sea = box(scene, 200, .1, 200, colors.lake, 0, -1.62, 0);
  sea.castShadow = false;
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

  for (const [radius, depth, color] of [[10.25, .065, 0xbce5d5], [11.1, .026, 0x91cfbc]]) {
    const surf = flatRing(scene, radius, depth, color, 0, -1.555, 0);
    surf.scale.set(1.17, .94, 1);
    surf.castShadow = false;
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
    [-7.4, -4.4, 1.2, 0], [-2, -6.4, 1.04, 1], [1, -6.75, 1.15, 0], [7.4, -4.2, 1.15, 1],
    [9, -.1, 1.15, 0], [-9.1, .7, 1.2, 0], [7.8, 4.2, .85, 1], [-7.4, 4.5, .8, 1],
  ]) tree(island, x, z, s, kind);

  let seed = 44;
  const random = () => {
    seed = (Math.imul(1664525, seed) + 1013904223) >>> 0;
    return seed / 4294967296;
  };
  for (let i = 0; i < 40; i++) {
    const angle = i / 40 * Math.PI * 2;
    const radius = 8.5 + random() * .40;
    const color = i % 3 === 0 ? colors.spring : colors.pine;
    stone(island, .13 + random() * .22, color, Math.cos(angle) * radius * 1.12, .17, Math.sin(angle) * radius * .88);
  }

  // The paths connect the dock, the plaza and all four game landmarks.
  const locations = [
    ['apple', -4.85, 3.35, colors.coral, 2.65],
    ['exercise', -4.4, -3.28, colors.mint, 2.56],
    ['dodge', 4.95, 3.13, colors.gold, 2.68],
    ['blink', 4.65, -3.45, colors.lavender, 2.52],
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
    return [id, { model, ring, anchor: new T.Vector3(x, pinHeight, z + .26) }];
  }));

  const orchard = stations.get('apple').model;
  tree(orchard, -.83, -.45, .92, 1);
  const apple = stone(orchard, .83, colors.coral, .62, 1.02, .25);
  apple.scale.set(1.04, 1, .94);
  const stem = cylinder(orchard, .06, .09, .31, colors.wood, .63, 1.90, .25, 7);
  stem.rotation.z = -.23;
  const leaf = stone(orchard, .32, colors.pine, .91, 1.96, .23);
  leaf.scale.set(1.22, .29, .57);
  leaf.rotation.z = .28;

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

  return stations;
}
