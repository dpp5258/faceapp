import { buildFair } from './lobby-models.js';

export function mountLobby({ view, status, markers, tools, reset, games, onSelect }) {
  const T = window.THREE;
  if (!T) return null;

  let renderer;
  try {
    renderer = new T.WebGLRenderer({ antialias: true, alpha: false });
  } catch {
    return null;
  }
  renderer.outputEncoding = T.sRGBEncoding;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFSoftShadowMap;
  renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 1.5));

  const scene = new T.Scene();
  scene.background = new T.Color(0x94cbc1).convertSRGBToLinear();
  scene.add(new T.HemisphereLight(0xfff6e4, 0x759986, .94));
  const sunlight = new T.DirectionalLight(0xffedcc, 1.02);
  sunlight.position.set(-9, 18, 9);
  sunlight.castShadow = true;
  Object.assign(sunlight.shadow.camera, { left: -14, right: 14, top: 13, bottom: -13, near: 1, far: 46 });
  sunlight.shadow.mapSize.set(1024, 1024);
  sunlight.shadow.normalBias = .04;
  scene.add(sunlight);

  const stations = buildFair(T, scene);
  const camera = new T.OrthographicCamera(-1, 1, 1, -1, .1, 100);
  const ray = new T.Raycaster();
  const point = new T.Vector2();
  const canvas = renderer.domElement;
  canvas.setAttribute('aria-hidden', 'true');
  view.prepend(canvas);

  const pins = new Map();
  for (const game of games) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'lobby-marker';
    button.textContent = game.name;
    button.addEventListener('click', () => onSelect(game.id));
    markers.append(button);
    pins.set(game.id, button);
  }

  const defaultYaw = -.12;
  let yaw = defaultYaw;
  let pointer = null;
  let width = 0;
  let height = 0;
  let available = false;

  function render() {
    if (!available || !width || !height) return;
    camera.position.set(Math.sin(yaw) * 21, 17, Math.cos(yaw) * 21);
    camera.lookAt(0, .48, .05);
    camera.updateMatrixWorld();
    renderer.render(scene, camera);

    for (const [id, station] of stations) {
      const pin = pins.get(id);
      const projected = station.anchor.clone().project(camera);
      pin.style.left = `${(projected.x + 1) * 50}%`;
      pin.style.top = `${(1 - projected.y) * 50}%`;
    }
  }

  function resize() {
    width = view.clientWidth;
    height = view.clientHeight;
    if (!width || !height) return;
    const aspect = width / height;
    const horizontal = Math.max(25, 15.8 * aspect) / 2;
    Object.assign(camera, {
      left: -horizontal, right: horizontal, top: horizontal / aspect, bottom: -horizontal / aspect,
    });
    camera.updateProjectionMatrix();
    renderer.setSize(width, height, false);
    render();
  }

  function setAvailable(ready) {
    available = ready;
    view.hidden = !ready;
    status.hidden = ready;
    markers.hidden = !ready;
    tools.hidden = !ready;
  }

  function chooseAt(event) {
    const bounds = canvas.getBoundingClientRect();
    point.set((event.clientX - bounds.left) * 2 / bounds.width - 1,
      1 - (event.clientY - bounds.top) * 2 / bounds.height);
    ray.setFromCamera(point, camera);
    const models = Array.from(stations.values(), station => station.model);
    const hit = ray.intersectObjects(models, true)[0];
    if (!hit) return;
    for (let node = hit.object; node; node = node.parent) {
      for (const [id, station] of stations) {
        if (station.model === node) {
          onSelect(id);
          return;
        }
      }
    }
  }

  canvas.addEventListener('pointerdown', event => {
    if (!event.isPrimary || event.button !== 0) return;
    pointer = { id: event.pointerId, x: event.clientX, y: event.clientY, yaw, moved: false };
    canvas.setPointerCapture(event.pointerId);
  });
  canvas.addEventListener('pointermove', event => {
    if (pointer?.id !== event.pointerId) return;
    const dx = event.clientX - pointer.x;
    const dy = event.clientY - pointer.y;
    pointer.moved ||= Math.hypot(dx, dy) > 6;
    if (!pointer.moved) return;
    yaw = T.MathUtils.clamp(pointer.yaw - dx * .006, -.82, .82);
    render();
  });
  canvas.addEventListener('pointerup', event => {
    if (pointer?.id !== event.pointerId) return;
    if (!pointer.moved) chooseAt(event);
    pointer = null;
  });
  canvas.addEventListener('lostpointercapture', () => { pointer = null; });
  reset.addEventListener('click', () => {
    yaw = defaultYaw;
    render();
  });
  canvas.addEventListener('webglcontextlost', event => {
    event.preventDefault();
    setAvailable(false);
  });
  canvas.addEventListener('webglcontextrestored', () => {
    setAvailable(true);
    resize();
  });

  const observer = new ResizeObserver(resize);
  observer.observe(view);
  setAvailable(true);
  resize();

  return {
    select(id) {
      for (const [key, station] of stations) {
        station.ring.visible = key === id;
        pins.get(key).setAttribute('aria-pressed', String(key === id));
      }
      render();
    },
  };
}
