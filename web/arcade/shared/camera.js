// 共享摄像头层：摄像头 + MediaPipe 模型 + 校准 + 12 动作通道
//
// 从 web/studio/studio.js 抽出（不改 studio.js）。只保留游戏需要的东西：
//   openCamera({ video, onState }) -> controller
//     controller.state      当前状态（off/opening/loading/finding/calibrating/live/lost/error）
//     controller.ready      Boolean —— 已校准且 live
//     controller.channels() 当前 12 通道的平滑值（直接复用 motion.js 的 mapPose/smoothPose）
//     controller.close()
//   onState(state, message) 状态变化回调（文案沿用工作室的 8 个状态，一字不改）
//
// 模型/资源零新增：web/studio/vendor/mediapipe/* + GET /web/studio/face_landmarker.task

import { calibrate, mapPose, neutralPose, readFace, smoothPose } from '../../studio/motion.js';

const SAMPLE_INTERVAL = 1000 / 32;   // 与 studio.js 一致
const CALIBRATION_FRAMES = 10;
const FACE_GRACE = 280;

export const CAMERA_STATES = {
  off: ['未开启', 'idle', '开启摄像头后，请正对镜头完成校准。'],
  opening: ['正在开启', 'idle', '请在浏览器提示中允许使用摄像头。'],
  loading: ['加载模型', 'idle', '正在加载本机动作捕捉模型。'],
  finding: ['寻找人脸', 'warning', '把脸移入画面，正对镜头。'],
  calibrating: ['校准中', 'idle', '看向镜头，放松表情。'],
  live: ['跟动中', 'live', '准备好了。'],
  lost: ['人脸离开', 'warning', '请回到画面中，让镜头看清你的脸。'],
  error: ['无法开启', 'warning', '摄像头或动作捕捉暂时无法使用。'],
};

export const SECURE_HINT = '摄像头需要安全网页。请在本机通过 localhost 打开，或使用 HTTPS。';

function cameraError(error) {
  switch (error && error.name) {
    case 'NotAllowedError':
    case 'SecurityError':
      return '摄像头权限未开启。请允许此页面使用摄像头，再试一次。';
    case 'NotFoundError':
      return '没有找到摄像头。连接摄像头后再试一次。';
    case 'NotReadableError':
    case 'AbortError':
      return '摄像头暂时无法打开。请关闭正在使用它的应用，再试一次。';
    default:
      return '摄像头初始化失败。请重新开启，或用 Chrome、Edge 打开本页。';
  }
}

/**
 * 打开摄像头并开始逐帧识别（含自动校准）。
 * 抛错时页面应回退到键盘模式。
 */
export async function openCamera({ video, signal, onState = () => {} }) {
  if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
    onState('error', SECURE_HINT);
    throw new Error('insecure-context');
  }

  let currentState = 'off';
  const setState = (state, message = '') => {
    currentState = state;
    onState(state, message);
  };

  let stream = null;
  let detector = null;
  let stopped = false;
  let raf = 0;
  let baseline = null;
  let calibrationSamples = [];
  let pose = { ...neutralPose };
  let videoTime = -1;
  let sampledAt = -Infinity;
  let lastFaceAt = -Infinity;
  let mouth = null;   // 嘴角：MediaPipe 61 / 291 号点位，归一化 0..1（未镜像）

  function close() {
    stopped = true;
    cancelAnimationFrame(raf);
    stream?.getTracks().forEach(track => track.stop());
    if (stream && video.srcObject === stream) video.srcObject = null;
    stream = null;
    detector?.close();
    detector = null;
    signal?.removeEventListener('abort', close);
  }

  function checkAbort() {
    if (!signal?.aborted) return;
    close();
    signal.throwIfAborted();
  }

  signal?.addEventListener('abort', close, { once: true });
  setState('opening');
  try {
    if ('BroadcastChannel' in window) {
      const priority = new BroadcastChannel('faceapp.camera.priority');
      priority.postMessage('arcade');
      priority.close();
    }
    stream = await navigator.mediaDevices.getUserMedia({
      audio: false,
      video: {
        facingMode: 'user',
        width: { ideal: 640 },
        height: { ideal: 480 },
        frameRate: { ideal: 30, max: 30 },
      },
    });
  } catch (error) {
    close();
    setState('error', cameraError(error));
    throw error;
  }

  checkAbort();
  video.srcObject = stream;
  video.muted = true;
  video.playsInline = true;
  video.autoplay = true;

  // 摄像头被拔掉 / 系统收回权限 → 如实报错（由 session 决定是否切键盘）
  stream.getVideoTracks().forEach((track) => {
    track.addEventListener('ended', () => {
      if (stopped) return;
      setState('error', '摄像头已断开。连接后可以重新开启。');
    }, { once: true });
  });

  setState('loading');

  try {
    await video.play();
  } catch (error) {
    close();
    setState('error', cameraError(error));
    throw error;
  }

  try {
    // 每次重试加时间戳：动态 import 失败会被浏览器按 URL 缓存，换了服务器 MIME 后不加参数会一直失败
    const bundleUrl = new URL('../../studio/vendor/mediapipe/vision_bundle.mjs', import.meta.url);
    bundleUrl.searchParams.set('t', String(Date.now()));
    const { FaceLandmarker, FilesetResolver } = await import(bundleUrl.href);
    const files = await FilesetResolver.forVisionTasks(new URL('../../studio/vendor/mediapipe', import.meta.url).href);
    detector = await FaceLandmarker.createFromOptions(files, {
      baseOptions: {
        modelAssetPath: new URL('../../studio/face_landmarker.task', import.meta.url).href,
        delegate: 'CPU',
      },
      runningMode: 'VIDEO',
      numFaces: 1,
      outputFaceBlendshapes: true,
      outputFacialTransformationMatrixes: true,
    });
  } catch (error) {
    close();
    setState('error', '动作捕捉模型加载失败' + (error && error.message ? '（' + error.message + '）' : '') + '。请重新开启摄像头，或换用最新版 Chrome、Edge。');
    throw error;
  }

  checkAbort();
  setState('finding');

  function tick(now) {
    if (stopped) return;
    raf = requestAnimationFrame(tick);

    if (video.readyState < 2 || videoTime === video.currentTime) return;
    if (now - sampledAt < SAMPLE_INTERVAL) return;

    videoTime = video.currentTime;
    const delta = Math.min(90, now - sampledAt);
    sampledAt = now;

    let face = null;
    try {
      const result = detector.detectForVideo(video, now);
      face = readFace(result);
      const lm = face && result && result.faceLandmarks && result.faceLandmarks[0];
      mouth = (lm && lm.length > 291)
        ? { left: { x: lm[61].x, y: lm[61].y }, right: { x: lm[291].x, y: lm[291].y } }
        : null;
    } catch (e) {
      console.warn('detectForVideo failed', e);
      return;
    }

    if (!face) {
      if (!baseline) {
        if (calibrationSamples.length) calibrationSamples = [];
        if (currentState !== 'finding') setState('finding');
      } else if (now - lastFaceAt >= FACE_GRACE) {
        if (currentState !== 'lost') setState('lost');
        pose = smoothPose(pose, neutralPose, delta, true);
      }
      return;
    }

    lastFaceAt = now;

    if (!baseline) {
      if (currentState !== 'calibrating') setState('calibrating');
      calibrationSamples.push(face);
      if (calibrationSamples.length < CALIBRATION_FRAMES) return;
      baseline = calibrate(calibrationSamples);
      calibrationSamples = [];
    }

    if (currentState !== 'live') setState('live');
    pose = smoothPose(pose, mapPose(face, baseline), delta);
  }

  raf = requestAnimationFrame(tick);

  return {
    get state() { return currentState; },
    get ready() { return Boolean(baseline) && currentState === 'live'; },
    channels() { return pose; },
    mouth() { return mouth; },
    close,
  };
}
