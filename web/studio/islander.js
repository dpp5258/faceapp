import '../three.min.js';
import { neutralPose } from './motion.js';

const T = globalThis.THREE;
export const DEFAULT_CHARACTER = 'bear';

const portraitProfile = [
  [-1.20, .02, .04, .20], [-1.15, .40, .36, .17], [-1.04, .67, .57, .12],
  [-.85, .91, .76, .07], [-.52, 1.06, .91, .01], [-.18, 1.16, 1.005, -.03],
  [.18, 1.17, 1.013, -.06], [.57, 1.15, 1.015, -.08], [.83, 1.09, .97, -.10],
  [1.10, .96, .83, -.12], [1.36, .73, .63, -.12], [1.48, .44, .38, -.10],
  [1.54, .024, .027, -.09],
];

function material(color, roughness = .50, clearcoat = .1) {
  return new T.MeshPhysicalMaterial({
    color: new T.Color(color).convertSRGBToLinear(), roughness, clearcoat, clearcoatRoughness: .32,
  });
}

const sphere = new T.SphereGeometry(1, 40, 30);

function mesh(parent, geometry, surface, x = 0, y = 0, z = 0) {
  const object = new T.Mesh(geometry, surface);
  object.position.set(x, y, z);
  parent.add(object);
  return object;
}

function oval(parent, surface, position, scale, roll = 0) {
  const object = mesh(parent, sphere, surface, ...position);
  object.scale.set(...scale);
  object.rotation.z = roll;
  return object;
}

function curve(parent, points, radius, surface) {
  const center = new T.CatmullRomCurve3(points.map((point) => new T.Vector3(...point)));
  return mesh(parent, new T.TubeGeometry(center, 24, radius, 8), surface);
}

function shellGeometry(rows, columns, point) {
  const positions = [];
  const indices = [];
  for (let row = 0; row <= rows; row++) {
    for (let column = 0; column <= columns; column++) {
      positions.push(...point(row / rows, column / columns));
      if (row < rows && column < columns) {
        const start = row * (columns + 1) + column;
        const next = start + columns + 1;
        indices.push(start, start + 1, next, start + 1, next + 1, next);
      }
    }
  }
  const geometry = new T.BufferGeometry();
  geometry.setAttribute('position', new T.Float32BufferAttribute(positions, 3));
  geometry.setIndex(indices);
  geometry.computeVertexNormals();
  return geometry;
}

function portraitSection(y) {
  const upperIndex = portraitProfile.findIndex((section) => section[0] > y);
  if (upperIndex < 0) return portraitProfile.at(-1).slice(1);
  const lower = portraitProfile[upperIndex - 1];
  const upper = portraitProfile[upperIndex];
  const before = portraitProfile[Math.max(0, upperIndex - 2)];
  const after = portraitProfile[Math.min(portraitProfile.length - 1, upperIndex + 1)];
  const size = upper[0] - lower[0];
  const t = (y - lower[0]) / size;
  return lower.slice(1).map((value, index) => {
    const column = index + 1;
    const startSlope = (upper[column] - before[column]) / (upper[0] - before[0]);
    const endSlope = (after[column] - lower[column]) / (after[0] - lower[0]);
    return T.MathUtils.lerp(value, upper[column], t * t * (3 - 2 * t)) +
      t * (1 - t) * size * ((1 - t) * startSlope - t * endSlope);
  });
}

function portraitPoint(y, theta, offset = 0, narrowJaw = false) {
  const [width, depth, center] = portraitSection(y);
  const contour = narrowJaw ? .99 - .11 * Math.max(0, -y) : 1;
  return [(width * contour + offset) * Math.sin(theta), y, center + (depth + offset) * Math.cos(theta)];
}

function noseRelief(x, y) {
  const bridge = .113 * Math.exp(-((x / .155) ** 2 + ((y - .13) / .40) ** 2));
  const tip = .255 * Math.exp(-((x / .158) ** 2 + ((y + .205) / .155) ** 2));
  const wings = .075 * Math.exp(-(((Math.abs(x) - .127) / .082) ** 2 + ((y + .247) / .091) ** 2));
  return bridge + tip + wings;
}

function faceSurface(row, column, woman) {
  const angle = column * Math.PI * 2 - Math.PI;
  const y = T.MathUtils.lerp(-1.20, 1.54, row);
  const point = portraitPoint(y, angle, 0, woman);
  if (Math.abs(angle) < Math.PI / 2) {
    const x = point[0];
    const cheek = .061 * Math.exp(-(((Math.abs(x) - .63) / .30) ** 2 + ((y + .28) / .27) ** 2));
    point[2] += (woman ? .78 : 1) * noseRelief(x, y) + cheek;
  }
  return point;
}

function portraitDepth(x, y, narrowJaw = false) {
  const [width, depth, center] = portraitSection(y);
  const contour = narrowJaw ? .99 - .11 * Math.max(0, -y) : 1;
  return center + depth * Math.sqrt(1 - (x / (width * contour)) ** 2);
}

function makeupTexture() {
  const canvas = document.createElement('canvas');
  canvas.width = 48;
  canvas.height = 48;
  const ctx = canvas.getContext('2d');
  const wash = ctx.createRadialGradient(24, 24, 0, 24, 24, 24);
  wash.addColorStop(0, '#ffffffc0');
  wash.addColorStop(.59, '#ffffff65');
  wash.addColorStop(1, '#ffffff00');
  ctx.fillStyle = wash;
  ctx.fillRect(0, 0, 48, 48);
  return new T.CanvasTexture(canvas);
}

function faceMaterials(iris, brow, lash, lip) {
  const blush = new T.MeshBasicMaterial({
    color: new T.Color(lip).convertSRGBToLinear(), map: makeupTexture(),
    transparent: true, opacity: .36, depthWrite: false,
  });
  return {
    iris: material(iris, .30, .48), brow: material(brow, .75),
    lash: material(lash, .60), lip: material(lip, .56), blush,
    white: material('#fff7e8', .32, .36), pupil: material('#191416', .19, .58),
    glint: new T.MeshBasicMaterial({ color: '#fffcf3', toneMapped: false }),
    mouth: material('#421d2d', .62), teeth: material('#fff3dd', .42), tongue: material('#ea8b91', .56),
  };
}

function makeEye(parent, face, side, settings) {
  const {
    x, y, z, width = .223, height = .168, tilt = .06, azimuth = .29, irisSize = 1, pupilWidth = .53,
    plush = false, portrait = false,
  } = settings;
  const group = new T.Group();
  group.position.set(side * x, y, z);
  group.rotation.set(0, side * azimuth, side * tilt);
  parent.add(group);

  const open = new T.Group();
  group.add(open);
  if (!portrait) oval(open, face.lash, [0, 0, -.011], [width * 1.038, height * 1.055, plush ? .086 : .10]);
  if (!plush) oval(open, face.white, [0, 0, 0], [width, height, .108]);
  if (portrait) curve(open, [
    [-width * .94, .008, .041], [-width * .57, height * .78, .059],
    [0, height * .98, .043], [width * .53, height * .81, .059], [width * .965, .02, .036],
  ], .016, face.lash);
  const iris = new T.Group();
  iris.position.z = plush ? .057 : .100;
  open.add(iris);
  const radius = height * (plush ? .68 : .75) * irisSize;
  if (!portrait) oval(iris, face.lash, [0, 0, -.016], [radius * .94, radius, .038]);
  oval(iris, face.iris, [0, 0, 0], [radius * .85, radius * .92, .041]);
  oval(iris, face.pupil, [0, 0, .027], [radius * pupilWidth, radius * (plush ? .78 : .59), .022]);
  oval(iris, face.glint, [-radius * .29, radius * .41, .043], [radius * .20, radius * .18, .009]);
  if (!portrait) oval(iris, face.glint, [radius * .28, -radius * .25, .047], [radius * .064, radius * .07, .004]);
  const closed = curve(group, [
    [-width*.89, .02, .035], [-width*.49, -.007, .088], [0, -.028, .110],
    [width*.47, -.006, .087], [width*.91, .025, .038],
  ], .020, face.lash);

  const eyebrow = curve(parent, [
    [-width*.84, -.028, -.030], [-width*.46, .016, .019], [0, .033, .026],
    [width*.42, .013, .012], [width*.83, -.024, -.029],
  ], settings.browThickness || .041, face.brow);
  eyebrow.position.set(side*x, y + height + .097, z + .014);
  eyebrow.rotation.y = side * azimuth;

  return (blink, lift, gazeX, gazeY) => {
    open.visible = blink < .88;
    open.scale.y = Math.max(.045, 1 - .96 * blink);
    closed.visible = blink > .75;
    eyebrow.position.y = y + height + .097 + .185 * lift;
    eyebrow.rotation.z = side * (tilt + .12 * lift);
    iris.position.x = (plush ? .034 : .065) * gazeX;
    iris.position.y = (plush ? .024 : .038) * gazeY;
  };
}

function makeMouth(parent, face, { y, z, width, openness, softSmile = .018 }) {
  const mount = new T.Group();
  mount.position.set(0, y, z);
  parent.add(mount);

  const segments = 48;
  const insidePositions = new Float32Array((segments + 1) * 3);
  const lipPositions = new Float32Array(segments * 2 * 3);
  const insideIndices = [];
  const lipIndices = [];
  for (let i = 0; i < segments; i++) {
    const next = (i + 1) % segments;
    insideIndices.push(0, i + 1, next + 1);
    lipIndices.push(i, next, i + segments, next, next + segments, i + segments);
  }
  const cavity = new T.BufferGeometry();
  cavity.setAttribute('position', new T.BufferAttribute(insidePositions, 3));
  cavity.setIndex(insideIndices);
  const lips = new T.BufferGeometry();
  lips.setAttribute('position', new T.BufferAttribute(lipPositions, 3));
  lips.setIndex(lipIndices);
  for (const [geometry, surface] of [[cavity, face.mouth], [lips, face.lip]]) {
    surface.side = T.DoubleSide;
    const moving = mesh(mount, geometry, surface);
    moving.frustumCulled = false;
  }
  const teeth = oval(mount, face.teeth, [0, 0, .040], [.1, .03, .015]);
  const tongue = oval(mount, face.tongue, [0, 0, .036], [.1, .04, .017]);
  let previousJaw = -1;
  let previousSmile = -1;

  return (jaw, smile) => {
    if (jaw === previousJaw && smile === previousSmile) return;
    previousJaw = jaw;
    previousSmile = smile;

    const halfWidth = width + .10 * smile - .036 * jaw;
    const height = .014 + openness * jaw + .027 * smile;
    const corners = softSmile + .13 * smile;
    insidePositions.set([0, -.18 * height, -.009], 0);
    for (let i = 0; i < segments; i++) {
      const angle = i / segments * Math.PI * 2;
      const along = Math.cos(angle);
      const rise = Math.sin(angle);
      const bend = along * along * corners;
      const innerZ = .019 - along ** 2 * .037;
      insidePositions.set([halfWidth * along, height * rise + bend, innerZ], (i + 1) * 3);
      lipPositions.set([(halfWidth + .017) * along, (height + .025) * rise + bend, innerZ], i * 3);
      lipPositions.set([halfWidth * along, height * rise + bend, innerZ + .013], (i + segments) * 3);
    }
    for (const geometry of [cavity, lips]) {
      geometry.attributes.position.needsUpdate = true;
      geometry.computeVertexNormals();
    }
    teeth.visible = height > .055;
    teeth.scale.set(halfWidth * .72, Math.min(height * .30, .055), .014);
    teeth.position.y = height * .49;
    tongue.visible = jaw > .30;
    tongue.scale.set(halfWidth * .57, height * .23, .016);
    tongue.position.y = -.57 * height;
  };
}

function portraitHair(head, woman) {
  const hair = material(woman ? '#493037' : '#30242a', .55, .10);
  const high = material(woman ? '#553740' : '#3a2a2d', .56, .09);
  mesh(head, shellGeometry(44, 88, (height, direction) => {
    const angle = direction * Math.PI * 2 - Math.PI;
    const frontal = Math.max(0, Math.cos(angle));
    const part = (woman ? -.25 : .035) * Math.sin(angle * 2) * frontal;
    const hairline = (woman ? -.88 : -.39) + (woman ? 1.77 : 1.28) * frontal + part;
    const y = T.MathUtils.lerp(hairline, 1.54, height);
    const bump = .059 + .091 * Math.sin(height * 2.45);
    const point = portraitPoint(y, angle, bump, woman);
    point[1] += .102 * height ** 2;
    return point;
  }), hair);

  if (woman) {
    oval(head, hair, [0, -.28, -.62], [1.14, 1.05, .62], .02);
    oval(head, hair, [.89, -.34, -.255], [.43, 1.08, .631], -.13);
    oval(head, high, [-.954, -.38, .025], [.334, .99, .472], .095);
    oval(head, high, [-.46, 1.067, .543], [.647, .239, .34], .49);
    oval(head, hair, [-.58, .879, .582], [.502, .168, .27], .57);
    const clip = material('#e6b77c', .37, .24);
    curve(head, [[.887, .552, .727], [1.013, .602, .699], [1.094, .632, .611]], .027, clip);
    return;
  }

  const curls = [
    [-.96, .80, .41, .249], [-.84, 1.07, .52, .303], [-.59, 1.27, .55, .326],
    [-.30, 1.37, .59, .324], [.012, 1.39, .54, .347], [.34, 1.31, .54, .341],
    [.64, 1.16, .53, .307], [.895, .93, .447, .27], [1.03, .70, .25, .235],
    [-.77, 1.02, .67, .225], [-.50, 1.105, .751, .251], [-.20, 1.161, .771, .245],
    [.095, 1.158, .756, .24], [.39, 1.115, .687, .25], [.68, .975, .617, .22],
    [-.58, 1.40, .19, .356], [-.21, 1.52, .10, .329], [.15, 1.54, .067, .335],
    [.52, 1.40, .114, .35], [.69, 1.26, -.23, .316], [-.67, 1.23, -.396, .319],
    [-.27, 1.45, -.387, .334], [.16, 1.47, -.407, .318], [.50, 1.30, -.388, .297],
  ];
  for (const [index, [x, y, z, width]] of curls.entries()) {
    oval(head, index % 4 === 2 ? high : hair, [x, y, z], [width, width * .87, width * .89], x * .4);
  }
}

function makePortrait(head, body, woman) {
  const skin = material(woman ? '#d89780' : '#a76649', .65, .065);
  const ears = material(woman ? '#c67c76' : '#95513f', .72);
  const face = woman
    ? faceMaterials('#6d7855', '#54353e', '#513444', '#ac5769')
    : faceMaterials('#67452e', '#3c2930', '#513039', '#8e474a');

  oval(body, skin, [0, -1.01, -.07], [.35, .54, .33]);
  const clothing = material(woman ? '#597b9c' : '#b77553', .82, .03);
  oval(body, clothing, [0, -1.63, -.18], [1.08, .45, .57]);
  const collar = mesh(body, new T.TorusGeometry(.354, .024, 10, 48),
    material(woman ? '#90afc1' : '#ebad81', .81, .03), 0, -1.37, -.068);
  collar.rotation.x = Math.PI / 2;
  collar.scale.y = .9;
  mesh(head, shellGeometry(75, 118, (row, column) => faceSurface(row, column, woman)), skin);
  portraitHair(head, woman);

  for (const side of [-1, 1]) {
    oval(head, skin, [side * 1.09, -.23, -.08], [.202, .252, .15], side * .12);
    oval(head, ears, [side * 1.17, -.22, .037], [.085, .134, .035], side * .15);
    const cheek = mesh(head, new T.PlaneGeometry(.42, .242), face.blush, side * .614, -.323, .920);
    cheek.rotation.y = side * .52;
    const x = side * .105;
    const y = -.292;
    const z = portraitDepth(x, y, woman) + (woman ? .78 : 1) * noseRelief(x, y);
    const shadow = oval(head, ears, [x, y, z - .008], [.042, .016, .022], side * .23);
    shadow.rotation.x = .55;
  }
  if (woman) {
    const pearl = material('#f3d8b9', .43, .25);
    oval(head, pearl, [1.186, -.405, .16], [.064, .074, .052]);
  }
  const eyeX = woman ? .451 : .433;
  const eyeY = woman ? .162 : .151;
  const eyes = [-1, 1].map((side) => makeEye(head, face, side, {
    x: eyeX, y: eyeY, z: portraitDepth(eyeX, eyeY, woman) - .012,
    width: woman ? .242 : .235, height: woman ? .165 : .152,
    tilt: woman ? .111 : .044, azimuth: .33, irisSize: 1.19, pupilWidth: .67,
    browThickness: woman ? .028 : .037, portrait: true,
  }));
  const mouth = makeMouth(head, face, {
    y: -.553, z: portraitDepth(0, -.553, woman) + .035, width: woman ? .251 : .284,
    openness: .177, softSmile: woman ? .061 : .048,
  });
  return { eyes, mouth };
}

function makeOtter(head) {
  const fur = material('#835541', .72);
  const sideFur = material('#a97554', .70);
  const innerEar = material('#d49975', .65);
  const cream = material('#f0cd9a', .70);
  const nose = material('#442f31', .29, .45);
  const face = faceMaterials('#6a4333', '#6d4434', '#412a27', '#a46a5a');
  oval(head, fur, [0, .01, -.16], [1.23, 1.14, 1.035]);
  oval(head, sideFur, [0, -.44, .06], [1.19, .70, .946]);
  for (const side of [-1, 1]) {
    oval(head, fur, [side * 1.02, .68, -.16], [.35, .386, .265], side * -.19);
    oval(head, innerEar, [side * 1.092, .72, .032], [.202, .234, .090], side * -.23);
    oval(head, cream, [side * .356, -.50, .745], [.606, .512, .292], side * -.21);
  }
  oval(head, cream, [0, -.655, .776], [.657, .388, .216]);
  oval(head, nose, [0, -.221, 1.053], [.246, .16, .193]);
  oval(head, sideFur, [-.064, -.169, 1.224], [.083, .030, .018], -.143);
  const whisker = material('#a67559', .76);
  for (const side of [-1, 1]) {
    for (const [x, y, z] of [[.47, -.416, 1.031], [.58, -.444, 1.012], [.53, -.513, 1.006]]) {
      oval(head, whisker, [side*x, y, z], [.026, .025, .014]);
    }
  }
  const eyes = [-1, 1].map((side) => makeEye(head, face, side, {
    x: .465, y: .167, z: .805, width: .143, height: .153, tilt: -.035,
    pupilWidth: .68, browThickness: .030, plush: true,
  }));
  const mouth = makeMouth(head, face, {
    y: -.692, z: 1.001, width: .205, openness: .180,
  });
  return { eyes, mouth };
}

function makeBear(head, body) {
  const fleece = material('#bc815c', .88, .015);
  const cream = material('#f1cca0', .84, .01);
  const earFelt = material('#96644f', .92);
  const button = material('#533336', .55, .14);
  const mint = material('#6b9f86', .87);
  const mintLight = material('#8fbe9b', .82);
  const face = faceMaterials('#67412e', '#724c35', '#432c29', '#995e52');
  oval(head, fleece, [0, -.01, -.14], [1.20, 1.04, .95]);
  for (const side of [-1, 1]) {
    oval(head, fleece, [side * .88, .71, -.18], [.363, .37, .25], -side * .23);
    oval(head, earFelt, [side * .915, .734, .004], [.244, .251, .086], -side * .23);
  }
  oval(head, cream, [0, -.47, .715], [.509, .344, .217]);
  oval(head, button, [0, -.313, .922], [.146, .089, .080]);
  oval(head, material('#e0aa85', .86), [-.036, -.287, .987], [.033, .014, .013]);
  const blush = face.blush.clone();
  blush.opacity = .50;
  for (const side of [-1, 1]) {
    const cheek = mesh(head, new T.PlaneGeometry(.34, .23), blush, side * .65, -.30, .708);
    cheek.rotation.y = side * .54;
  }
  oval(body, fleece, [0, -1.26, -.13], [.81, .64, .57]);
  oval(body, mint, [0, -.969, -.03], [.65, .163, .53]);
  oval(body, mintLight, [.353, -1.076, .430], [.203, .165, .080], -.11);
  oval(body, mint, [.414, -1.276, .458], [.123, .224, .045], .20);
  const eyes = [-1, 1].map((side) => makeEye(head, face, side, {
    x: .452, y: .076, z: .736, width: .139, height: .146, azimuth: .26,
    tilt: .015, pupilWidth: .75, browThickness: .025, plush: true,
  }));
  const mouth = makeMouth(head, face, {
    y: -.528, z: .916, width: .134, openness: .145, softSmile: .038,
  });
  return { eyes, mouth };
}

function catEar(width, height, depth) {
  const shape = new T.Shape();
  shape.moveTo(-width, 0);
  shape.quadraticCurveTo(-width * .66, height * .48, -width * .18, height * .93);
  shape.quadraticCurveTo(0, height * 1.05, width * .19, height * .88);
  shape.quadraticCurveTo(width * .77, height * .49, width, 0);
  shape.quadraticCurveTo(0, -height * .29, -width, 0);
  return new T.ExtrudeGeometry(shape, {
    depth, bevelEnabled: true, bevelThickness: .055, bevelSize: .056, bevelSegments: 4, curveSegments: 14,
  });
}

function makeCat(head) {
  const fur = material('#dd925b', .78);
  const markings = material('#ab5c44', .78);
  const cream = material('#f5d6aa', .78);
  const pink = material('#bc7b79', .67);
  const nose = material('#99505b', .38, .19);
  const face = faceMaterials('#596c41', '#9f5c45', '#463130', '#ab685f');
  oval(head, fur, [0, -.075, -.15], [1.22, 1.01, .98]);
  oval(head, fur, [0, -.36, .13], [1.22, .68, .83]);
  const earShell = catEar(.306, .65, .16);
  const earCenter = catEar(.203, .42, .032);
  for (const side of [-1, 1]) {
    const ear = new T.Group();
    ear.position.set(side * .79, .52, -.23);
    ear.rotation.set(-.045, side * .34, -side * .36);
    head.add(ear);
    mesh(ear, earShell, fur);
    mesh(ear, earCenter, pink, 0, .106, .182);
    oval(head, cream, [side * .30, -.535, .761], [.475, .329, .217]);
    for (let index = 0; index < 2; index++) {
      const y = -.11 - index * .15;
      curve(head, [[side * 1.155, y + .04, .18], [side * 1.092, y, .403],
        [side * .995, y - .045, .558]], .027, markings);
    }
    for (let index = 0; index < 2; index++) {
      const y = -.405 - index * .115;
      const spread = .06 - .12 * index;
      curve(head, [[side * .62, y, .903], [side * .92, y + spread, .887],
        [side * 1.23, y + spread * 2.05, .787]], .013, cream);
    }
  }
  oval(head, cream, [0, -.714, .765], [.404, .225, .147]);
  curve(head, [[0, .853, .212], [0, .754, .432], [0, .595, .600]], .041, markings);
  for (const side of [-1, 1]) {
    curve(head, [[side * .298, .823, .222], [side * .278, .712, .466],
      [side * .208, .631, .535]], .028, markings);
  }
  const noseTip = mesh(head, beakGeometry(.144, .101, .067), nose, 0, -.368, .944);
  noseTip.rotation.x = -.06;
  const eyes = [-1, 1].map((side) => makeEye(head, face, side, {
    x: .474, y: .127, z: .729, width: .159, height: .153,
    azimuth: .31, tilt: .125, pupilWidth: .42, browThickness: .029, plush: true,
  }));
  const mouth = makeMouth(head, face, {
    y: -.635, z: .965, width: .189, openness: .154, softSmile: .045,
  });
  return { eyes, mouth };
}

function makeRabbit(head) {
  const fur = material('#e2cdd7', .78);
  const nose = material('#b57994', .54, .16);
  const cream = material('#fff0df', .74);
  const earInside = material('#cb93a9', .70);
  const face = faceMaterials('#6e4f71', '#9b6882', '#523845', '#a76884');
  oval(head, fur, [0, .03, -.14], [1.15, 1.01, .963]);
  oval(head, fur, [0, -.392, .09], [1.085, .63, .846]);
  const ears = [];
  for (const side of [-1, 1]) {
    const ear = new T.Group();
    ear.position.set(side * .83, .78, -.07);
    const angle = side === -1 ? -.43 : .66;
    ear.rotation.z = angle;
    head.add(ear);
    oval(ear, fur, [side * .16, -.44, 0], [.31, .76, .23]);
    oval(ear, earInside, [side * .17, -.43, .16], [.182, .514, .075]);
    oval(ear, fur, [side * .04, -.001, .019], [.273, .31, .231]);
    ears.push({ ear, side, angle });
    oval(head, cream, [side * .29, -.486, .725], [.478, .352, .204], side * -.08);
  }
  oval(head, cream, [0, -.635, .77], [.40, .244, .171]);
  mesh(head, beakGeometry(.131, .096, .055), nose, 0, -.326, .926);
  const eyes = [-1, 1].map((side) => makeEye(head, face, side, {
    x: .445, y: .131, z: .735, width: .140, height: .168,
    azimuth: .32, tilt: .03, pupilWidth: .70, browThickness: .030, plush: true,
  }));
  const mouth = makeMouth(head, face, {
    y: -.592, z: .949, width: .145, openness: .148, softSmile: .048,
  });
  const tooth = material('#fff4df', .53);
  const incisors = [-1, 1].map((side) =>
    oval(head, tooth, [side * .032, -.611, .980], [.036, .054, .025]),
  );
  return {
    eyes,
    mouth(jaw, smile) {
      mouth(jaw, smile);
      for (const incisor of incisors) incisor.position.y = -.611 + .07 * jaw;
    },
    animate({ leftBrow, rightBrow, roll }) {
      for (const { ear, side, angle } of ears) {
        const lift = side < 0 ? leftBrow : rightBrow;
        ear.rotation.z = angle - side * lift * .23 - roll * .3;
        ear.rotation.x = lift * .16;
      }
    },
  };
}

function beakGeometry(width, length, depth) {
  const outline = new T.Shape();
  outline.moveTo(-width, 0);
  outline.quadraticCurveTo(-width * .80, length * .37, 0, length * .33);
  outline.quadraticCurveTo(width * .80, length * .37, width, 0);
  outline.quadraticCurveTo(width * .69, -.75 * length, .019, -length);
  outline.quadraticCurveTo(-width * .53, -.89 * length, -width, 0);
  return new T.ExtrudeGeometry(outline, {
    depth, bevelEnabled: true, bevelThickness: .038, bevelSize: .031, bevelSegments: 4, curveSegments: 14,
  });
}

function makeOwl(head) {
  const feather = material('#dedce0', .69);
  const facialDisc = material('#fff1da', .68);
  const browFeather = material('#d7c7bf', .67);
  const markings = material('#8c7d85', .65);
  const beak = material('#88614d', .39, .25);
  const face = faceMaterials('#ddb054', '#96807d', '#483b42', '#997c68');
  oval(head, feather, [0, .01, -.16], [1.25, 1.23, 1.08]);
  oval(head, facialDisc, [0, -.47, .25], [1.13, .697, .741]);
  for (const side of [-1, 1]) {
    oval(head, browFeather, [side * .49, .135, .688], [.593, .725, .344], side * -.12);
    oval(head, facialDisc, [side * .49, .125, .774], [.545, .63, .306], side * -.13);
    oval(head, feather, [side * 1.015, -.38, .035], [.24, .36, .202], side * -.36);
    for (const [x, y, z, tilt] of [
      [.46, .91, .473, .24], [.63, .81, .46, .42], [.55, .75, .58, .33],
      [.93, -.50, .64, -.28], [.82, -.64, .689, -.34],
    ]) {
      oval(head, markings, [side*x, y, z], [.075, .024, .039], side * tilt);
    }
  }
  const eyes = [-1, 1].map((side) => makeEye(head, face, side, {
    x: .49, y: .15, z: 1.058, width: .192, height: .202,
    tilt: -.12, azimuth: .15, irisSize: 1.24, pupilWidth: .62, browThickness: .038, plush: true,
  }));
  const base = new T.Group();
  base.position.set(0, -.176, 1.012);
  head.add(base);
  const lower = mesh(base, beakGeometry(.128, .180, .105), beak, 0, -.174, .038);
  const shadow = oval(base, face.mouth, [0, -.211, .072], [.148, .068, .060]);
  mesh(base, beakGeometry(.153, .265, .19), beak);
  return {
    eyes,
    mouth(jaw, smile) {
      lower.position.y = -.114 - jaw * .23 - .055 * smile;
      lower.rotation.x = jaw * .49;
      shadow.position.y = -.207 - jaw * .11;
      shadow.scale.y = .039 + jaw * .136;
    },
  };
}

function makeCharacter(key) {
  const model = new T.Group();
  const head = new T.Group();
  head.rotation.order = 'YXZ';
  model.add(head);
  const build = {
    bear: () => makeBear(head, model),
    islander: () => makePortrait(head, model, false),
    'islander-woman': () => makePortrait(head, model, true),
    cat: () => makeCat(head),
    rabbit: () => makeRabbit(head),
    otter: () => makeOtter(head),
    owl: () => makeOwl(head),
  };
  const { eyes, mouth, animate } = build[key]();
  return {
    model, head,
    animate(pose) {
      eyes[0](pose.leftBlink, pose.leftBrow, pose.gazeX, pose.gazeY);
      eyes[1](pose.rightBlink, pose.rightBrow, pose.gazeX, pose.gazeY);
      mouth(pose.jaw, pose.smile);
      animate?.(pose);
    },
  };
}

function lightStage(renderer, scene) {
  const room = new T.Scene();
  room.background = new T.Color('#766e72');
  const panels = [
    [[-4, 3, 3.3], [2.1, 4.8, .24], [1.9, 1.72, 1.53]],
    [[4.5, .9, 3.1], [1.4, 3.9, .26], [.80, 1.08, 1.62]],
    [[.4, 5.7, -1], [5.8, .35, 3.1], [1.79, 1.75, 1.70]],
  ];
  const block = new T.BoxGeometry();
  for (const [position, size, rgb] of panels) {
    const lamp = mesh(room, block, new T.MeshBasicMaterial({ color: new T.Color(...rgb) }), ...position);
    lamp.scale.set(...size);
    lamp.lookAt(0, 0, 0);
  }
  const generator = new T.PMREMGenerator(renderer);
  const environment = generator.fromScene(room, .032);
  scene.environment = environment.texture;
  generator.dispose();
  block.dispose();
  room.children.forEach((lamp) => lamp.material.dispose());

  scene.add(new T.HemisphereLight('#d8e3ff', '#867899', .49));
  for (const [color, intensity, position] of [
    ['#fff2da', 1.29, [-3.3, 4.2, 4.9]],
    ['#a0baff', .57, [4.1, 1.2, 3.0]],
    ['#d4c0ff', .82, [2.6, 2.7, -3.7]],
  ]) {
    const light = new T.DirectionalLight(color, intensity);
    light.position.set(...position);
    scene.add(light);
  }
  return environment;
}

function backdrop(scene) {
  const detail = new T.MeshBasicMaterial({ color: '#8398b9', transparent: true, opacity: .26 });
  const orbit = new T.Group();
  orbit.position.y = -1.48;
  scene.add(orbit);
  for (const radius of [1.67, 1.92]) {
    const ring = mesh(orbit, new T.TorusGeometry(radius, .009, 6, 100), detail);
    ring.rotation.x = Math.PI / 2;
  }
}

function createRenderer(canvas) {
  const renderer = new T.WebGLRenderer({ canvas, antialias: true, alpha: true });
  renderer.outputEncoding = T.sRGBEncoding;
  renderer.toneMapping = T.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.09;
  return renderer;
}

function applyPose(rig, pose, glanceX = 0, glanceY = 0, bob = 0) {
  rig.head.rotation.set(.67 * pose.pitch + glanceY, .85 * pose.yaw + glanceX, -pose.roll);
  rig.head.position.y = .23 + bob;
  rig.animate(pose);
}

export function createStickerRenderer(character, width, height) {
  const canvas = document.createElement('canvas');
  const renderer = createRenderer(canvas);
  const scene = new T.Scene();
  const camera = new T.PerspectiveCamera(33, width / height, .1, 50);
  const environment = lightStage(renderer, scene);
  const rig = makeCharacter(character);
  scene.add(rig.model);
  const bust = character === 'bear' || character.startsWith('islander');
  camera.position.set(0, .61, bust ? 7.64 : 6.48);
  camera.lookAt(0, bust ? .10 : .21, 0);
  renderer.setSize(width, height, false);

  return {
    render(pose, ctx) {
      applyPose(rig, pose);
      renderer.render(scene, camera);
      ctx.drawImage(canvas, 0, 0);
    },
    dispose() {
      const materials = new Set();
      const geometries = new Set();
      rig.model.traverse((object) => {
        if (!object.isMesh) return;
        if (object.geometry !== sphere) geometries.add(object.geometry);
        materials.add(object.material);
      });
      for (const geometry of geometries) geometry.dispose();
      for (const material of materials) {
        material.map?.dispose();
        material.dispose();
      }
      environment.dispose();
      renderer.dispose();
      renderer.forceContextLoss();
    },
  };
}

export function createIslander(canvas) {
  const renderer = createRenderer(canvas);
  renderer.setPixelRatio(Math.min(1.65, window.devicePixelRatio || 1));

  const stage = canvas.parentElement;
  const scene = new T.Scene();
  const camera = new T.PerspectiveCamera(33, 1, .1, 50);
  lightStage(renderer, scene);
  backdrop(scene);

  const rigs = new Map();
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const pointer = new T.Vector2();
  let currentRig;
  let pose = neutralPose;
  let lastDraw = -Infinity;
  let needsDraw = true;
  let pointerOnStage = false;
  let glanceX = 0;
  let glanceY = 0;

  function selectCharacter(key) {
    if (!rigs.has(key)) rigs.set(key, makeCharacter(key));
    if (currentRig) scene.remove(currentRig.model);
    currentRig = rigs.get(key);
    scene.add(currentRig.model);
    needsDraw = true;
  }
  selectCharacter(DEFAULT_CHARACTER);

  function resize() {
    const { width, height } = canvas.getBoundingClientRect();
    if (!width || !height) return;
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
    camera.position.set(0, .71, 7.78 * Math.max(1, .89 / camera.aspect));
    camera.lookAt(0, .12, 0);
    camera.updateProjectionMatrix();
    needsDraw = true;
  }
  new ResizeObserver(resize).observe(canvas);
  resize();

  stage.addEventListener('pointermove', (event) => {
    if (event.pointerType !== 'mouse' || reduced.matches) return;
    const bounds = stage.getBoundingClientRect();
    pointer.set(
      (event.clientX - bounds.left) / bounds.width * 2 - 1,
      (event.clientY - bounds.top) / bounds.height * 2 - 1,
    );
    pointerOnStage = true;
  });
  stage.addEventListener('pointerleave', () => { pointerOnStage = false; });

  renderer.setAnimationLoop((now) => {
    const following = stage.dataset.follow === 'true';
    if ((reduced.matches && !needsDraw) || now - lastDraw < (following ? 14 : 28)) return;
    lastDraw = now;
    needsDraw = false;

    const seconds = now / 1000;
    const idle = !following && !reduced.matches;
    const idleYaw = pointerOnStage ? pointer.x * .38 : Math.sin(seconds * .57) * .24;
    const idlePitch = pointerOnStage ? pointer.y * .16 : Math.cos(seconds * .49) * .07;
    glanceX = T.MathUtils.lerp(glanceX, idle ? idleYaw : 0, .14);
    glanceY = T.MathUtils.lerp(glanceY, idle ? idlePitch : 0, .14);
    // The neutral preview blinks. Captured and replayed frames keep the performer's timing.
    const blink = idle ? Math.max(0, 1 - Math.abs(seconds % 4.8 - 4.38) / .11) : 0;
    const previewPose = blink ? { ...pose, leftBlink: blink, rightBlink: blink } : pose;
    const bob = idle ? Math.sin(seconds * .85) * .065 : 0;
    applyPose(currentRig, previewPose, glanceX, glanceY, bob);
    const { head } = currentRig;
    stage.style.setProperty('--view-x', (head.rotation.y * 18).toFixed(2) + 'px');
    stage.style.setProperty('--view-y', (head.rotation.x * 20).toFixed(2) + 'px');
    renderer.render(scene, camera);
  });

  return {
    selectCharacter,
    draw(nextPose) {
      pose = nextPose;
      needsDraw = true;
    },
  };
}
