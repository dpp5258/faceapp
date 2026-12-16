import { buildFair } from './lobby-models.js';
import { fountainMusic } from './shared/fountain.js';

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
  renderer.setPixelRatio(Math.min(window.IsleSettings.pixelRatio(), 1.5));
  renderer.shadowMap.enabled = window.IsleSettings.settings.quality !== 'low';

  const scene = new T.Scene();
  scene.background = new T.Color(0x94cbc1).convertSRGBToLinear();
  const fill = new T.HemisphereLight(0xfff6e4, 0x9cbabf, .68);
  scene.add(fill);
  renderer.toneMapping = T.ACESFilmicToneMapping;
  const sunlight = new T.DirectionalLight(0xffedcc, 1.02);
  sunlight.position.set(-9, 18, 9);
  sunlight.castShadow = true;
  Object.assign(sunlight.shadow.camera, { left: -14, right: 14, top: 13, bottom: -13, near: 1, far: 46 });
  sunlight.shadow.mapSize.set(1024, 1024);
  sunlight.shadow.normalBias = .04;
  scene.add(sunlight);

  const { stations, animate, bulbs } = buildFair(T, scene);
  const beat = fountainMusic(document.getElementById('fountain-music'));
  const stallLights = [];
  for (const { model } of stations.values()) {
    const light = new T.PointLight(0xffce8b, 0, 4.4, 2);
    light.position.set(0, 2.15, 1);
    model.add(light);
    stallLights.push(light);
  }
  const sea = new T.Mesh(new T.PlaneGeometry(), new T.MeshBasicMaterial());
  sea.position.y = -1.5;
  sea.rotation.x = -Math.PI / 2;
  scene.add(sea);
  const ocean = window.createIslandOcean(T, sea, 1.75, 1.95);
  const skies = window.createIslandSky(T, ocean);
  const storm = window.createIslandStorm(T, scene, ocean);
  let current = 0;
  let automatic = true;
  try {
    const setting = window.islandClimateId(localStorage.getItem('faceapp.island.climate.v1'));
    automatic = !skies.some(p => p.id === setting);
    const name = automatic ? sessionStorage.getItem('faceapp.climate.current') : setting;
    current = Math.max(0, skies.findIndex(p => p.id === window.islandClimateId(name)));
  } catch {}
  function applyWeather(index) {
    const sky = skies[index];
    ocean.uMix.value.set(0,0,0,0).setComponent(index,1);
    storm.update(0,ocean.uMix.value.y,false);
    ocean.uDeep.value.copy(sky.deep);
    ocean.uShallow.value.copy(sky.shallow);
    ocean.uReflection.value.copy(sky.waterLight);
    ocean.uSky.value.copy(sky.haze).convertSRGBToLinear();
    ocean.uHeight.value = sky.height;
    ocean.uGlint.value = sky.glint;
    ocean.uFoam.value = sky.foam;
    sunlight.color.copy(sky.sunlight);
    sunlight.intensity = sky.sunPower;
    fill.color.copy(sky.ambient);
    fill.intensity = sky.fill;
    renderer.toneMappingExposure = sky.exposure;
    bulbs.emissiveIntensity = sky.windows * 2.4 + .18;
    for (const lamp of stallLights) lamp.intensity = sky.windows * 1.65;
    view.dataset.climate = sky.id;
    try { sessionStorage.setItem('faceapp.climate.current', sky.id); } catch {}
  }
  applyWeather(current);
  renderer.shadowMap.autoUpdate = false;
  renderer.shadowMap.needsUpdate = true;
  const camera = new T.OrthographicCamera(-1, 1, 1, -1, .1, 100);
  const ray = new T.Raycaster();
  const point = new T.Vector2();
  const point3 = new T.Vector3();
  const canvas = renderer.domElement;
  canvas.setAttribute('aria-hidden', 'true');
  view.prepend(canvas);

  const pins = new Map();
  for (const game of games) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'lobby-marker';
    button.textContent = game.name;
    button.title = game.place + ' · ' + game.tagline;
    button.onpointerenter = button.onfocus = () => select(game.id);
    button.onpointerleave = button.onblur = () => select(null);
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
    camera.lookAt(0, .38, .05);
    camera.updateMatrixWorld();
    renderer.render(scene, camera);

    for (const [id, station] of stations) {
      const pin = pins.get(id);
      const projected = point3.copy(station.anchor).project(camera);
      pin.style.left = `${(projected.x + 1) * 50}%`;
      pin.style.top = `${(1 - projected.y) * 50}%`;
    }
  }

  function resize() {
    width = view.clientWidth;
    height = view.clientHeight;
    if (!width || !height) return;
    const aspect = width / height;
    const horizontal = Math.max(26, 20.8 * aspect) / 2;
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

  function select(id) {
    for (const [key, station] of stations) {
      station.ring.visible = key === id;
      pins.get(key).classList.toggle('selected', key === id);
    }
    render();
  }

  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  let last = 0, time = 0, weatherTime = 0;
  function tick(now) {
    if (!view.isConnected) return;
    requestAnimationFrame(tick);
    if (!available || document.hidden || now - last < 33) return;
    const dt = Math.min(.15, (now-last)/1000);
    last = now;
    weatherTime += dt;
    if (automatic && weatherTime >= window.IsleSettings.settings.interval) {
      current = (current + 1 + Math.floor(Math.random() * (skies.length-1))) % skies.length;
      applyWeather(current);
      weatherTime = 0;
      render();
    }
    const moving=!reduced.matches && window.IsleSettings.settings.motion;
    const flash=storm.update(dt,ocean.uMix.value.y,moving);
    sunlight.intensity=skies[current].sunPower+flash*.48;
    fill.intensity=skies[current].fill+flash*.29;
    if (!moving) return;
    time += dt;
    ocean.uTime.value += dt * skies[current].speed;
    animate(time,beat());
    render();
  }
  requestAnimationFrame(tick);
  return { select };
}
