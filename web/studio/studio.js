import { createIslander, DEFAULT_CHARACTER } from './islander.js';
import { calibrate, mapPose, neutralPose, readFace, sampleClip, smoothPose } from './motion.js';
import { suggestCaption } from './caption.js';

const DURATION = 3000;
const SAMPLE_INTERVAL = 1000 / 32;
const FACE_GRACE = 280;
const CALIBRATION_FRAMES = 10;
const get = (id) => document.getElementById(id);
const video = get('camera');
const viewfinder = get('viewfinder');
const placeholder = get('camera-placeholder');
const cameraStateTag = get('camera-state');
const cameraButton = get('camera-button');
const recordButton = get('record');
const replayButton = get('replay');
const timeline = get('timeline');
const stageMode = get('stage-mode');
const stage = get('stage');
const avatar = get('islander');
const characterButtons = [...get('characters').querySelectorAll('button[data-character]')];
const captionInput = get('sticker-caption');
const suggestionButton = get('use-suggestion');
const stickerButton = get('make-sticker');
const stickerStatus = get('sticker-status');
const stickerPreview = get('sticker-preview');
const stickerImage = get('sticker-image');
const downloadLink = get('download-sticker');
let chosenCharacter = DEFAULT_CHARACTER;
let islander;
try {
  islander = createIslander(avatar);
} catch (error) {
  console.error('3D stage initialization failed', error);
  get('stage-fallback').hidden = false;
  cameraButton.disabled = true;
  characterButtons.forEach((button) => { button.disabled = true; });
}
const draw = (nextPose) => islander?.draw(nextPose);

const cameraStates = {
  off: ['未开启', 'idle', '开启摄像头后，请正对镜头完成校准。'],
  opening: ['正在开启', 'idle', '请在浏览器提示中允许使用摄像头。'],
  loading: ['加载模型', 'idle', '正在加载本机动作捕捉模型。'],
  finding: ['寻找人脸', 'warning', '把脸移入画面，正对镜头。'],
  calibrating: ['校准中', 'idle', '看向镜头，放松表情。'],
  live: ['跟动中', 'live', '准备好了。试试歪头或单眼眨一下。'],
  lost: ['人脸离开', 'warning', '请回到画面中，让镜头看清你的脸。'],
  error: ['无法开启', 'warning', '摄像头或动作捕捉暂时无法使用。'],
};

let cameraState = 'off';
let notice = '';
let stream = null;
let detector = null;
let detectorLoad = null;
let cameraRequest = 0;
let frame = 0;
let videoTime = -1;
let sampledAt = -Infinity;
let lastFaceAt = -Infinity;
let calibrationSamples = [];
let baseline = null;
let pose = neutralPose;
let recording = null;
let clip = null;
let playback = null;
let suggestion = null;
let captionEdited = false;
let stickerUrl = null;
let exporting = false;

function updateControls() {
  const [label, tone, message] = cameraStates[cameraState];
  cameraStateTag.textContent = label;
  cameraStateTag.dataset.tone = tone;
  cameraButton.dataset.active = String(Boolean(stream) || cameraState === 'opening');
  cameraButton.textContent = stream ? '关闭摄像头' : cameraState === 'opening' ? '取消开启' : '开启摄像头';
  get('status').textContent = notice || message;
  recordButton.disabled = cameraState !== 'live' || Boolean(recording || playback || exporting);
  get('record-label').textContent = recording ? '录制中…' : '录制 3 秒';
  replayButton.disabled = !clip || Boolean(recording);
  replayButton.dataset.playing = String(Boolean(playback));
  get('replay-label').textContent = playback ? '停止回放' : '回放';
  stageMode.hidden = !(recording || playback);
  stageMode.dataset.mode = recording ? 'recording' : 'playback';
  stageMode.textContent = recording ? '录制中' : '回放中';
  stage.dataset.follow = String(Boolean(playback || cameraState === 'live' || cameraState === 'lost'));
  captionInput.disabled = !clip || Boolean(recording || exporting);
  suggestionButton.disabled = captionInput.disabled;
  stickerButton.disabled = !clip || Boolean(recording || exporting);
  stickerButton.textContent = exporting ? '生成中…' : '生成 GIF';
  for (const button of characterButtons) button.disabled = !islander || exporting;
  updateCaption();
}

function updateCaption() {
  const caption = captionInput.value.trim();
  const stageCaption = get('stage-caption');
  stageCaption.textContent = caption;
  stageCaption.hidden = !clip || !caption || Boolean(recording);
  get('caption-count').textContent = captionInput.value.length + ' / ' + captionInput.maxLength;
  suggestionButton.hidden = !suggestion || caption === suggestion.text;
}

function clearSticker() {
  if (stickerUrl) URL.revokeObjectURL(stickerUrl);
  stickerUrl = null;
  stickerPreview.hidden = true;
  stickerImage.removeAttribute('src');
  downloadLink.removeAttribute('href');
  stickerStatus.textContent = '';
}

function setCameraState(state, message = '') {
  if (state === cameraState && message === notice) return;
  cameraState = state;
  notice = message;
  updateControls();
}

function setProgress(milliseconds) {
  const seconds = Math.min(milliseconds, DURATION) / 1000;
  timeline.value = seconds;
  const code = `${seconds.toFixed(1)} / 3.0 秒`;
  const display = get('timecode');
  if (display.textContent !== code) display.textContent = code;
}

async function loadDetector() {
  if (detector) return detector;
  if (!detectorLoad) {
    detectorLoad = (async () => {
      const { FaceLandmarker, FilesetResolver } = await import('./vendor/mediapipe/vision_bundle.mjs');
      const files = await FilesetResolver.forVisionTasks(new URL('./vendor/mediapipe', import.meta.url).href);
      return FaceLandmarker.createFromOptions(files, {
        baseOptions: {
          modelAssetPath: new URL('./face_landmarker.task', import.meta.url).href,
          delegate: 'CPU',
        },
        runningMode: 'VIDEO',
        numFaces: 1,
        outputFaceBlendshapes: true,
        outputFacialTransformationMatrixes: true,
      });
    })();
  }
  try {
    detector = await detectorLoad;
    return detector;
  } finally {
    detectorLoad = null;
  }
}

function cancelRecording(message) {
  recording = null;
  notice = message;
  setProgress(clip ? DURATION : 0);
  updateControls();
}

function stopCamera(state = 'off', message = '') {
  cameraRequest++;
  const wasRecording = Boolean(recording);
  if (stream) stream.getTracks().forEach((track) => track.stop());
  stream = null;
  video.srcObject = null;
  viewfinder.dataset.active = 'false';
  placeholder.hidden = false;
  if (wasRecording) {
    recording = null;
    setProgress(clip ? DURATION : 0);
  }
  cameraState = state;
  notice = message || (wasRecording ? '摄像头已关闭，本次录制未保存。' : '');
  pose = neutralPose;
  if (!playback) draw(pose);
  updateControls();
}

function cameraError(error) {
  switch (error.name) {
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

async function startCamera() {
  if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
    setCameraState('error', '摄像头需要安全网页。请在本机通过 localhost 打开，或使用 HTTPS。');
    return;
  }
  const request = ++cameraRequest;
  setCameraState('opening');
  let acquired;
  try {
    if ('BroadcastChannel' in window) {
      const priority = new BroadcastChannel('faceapp.camera.priority');
      priority.postMessage('studio');
      priority.close();
    }
    acquired = await navigator.mediaDevices.getUserMedia({
      audio: false,
      video: {
        facingMode: 'user',
        width: { ideal: 640 },
        height: { ideal: 480 },
        frameRate: { ideal: 30, max: 30 },
      },
    });
    if (request !== cameraRequest) {
      acquired.getTracks().forEach((track) => track.stop());
      return;
    }
    stream = acquired;
    video.srcObject = stream;
    stream.getVideoTracks().forEach((track) => track.addEventListener('ended', () => {
      if (stream === acquired) stopCamera('error', '摄像头已断开。连接后可以重新开启。');
    }, { once: true }));
    setCameraState('loading');
    await video.play();
    if (request !== cameraRequest) return;
    viewfinder.dataset.active = 'true';
    placeholder.hidden = true;
  } catch (error) {
    if (request === cameraRequest) stopCamera('error', cameraError(error));
    return;
  }

  try {
    await loadDetector();
  } catch (error) {
    if (request === cameraRequest) {
      console.error('FaceLandmarker initialization failed', error);
      stopCamera('error', '动作捕捉模型加载失败。请重新开启摄像头，或换用最新版 Chrome、Edge。');
    }
    return;
  }
  if (request !== cameraRequest) return;
  videoTime = -1;
  sampledAt = -Infinity;
  lastFaceAt = -Infinity;
  calibrationSamples = [];
  baseline = null;
  setCameraState('finding');
  requestFrame();
}

function startRecording() {
  if (cameraState !== 'live' || recording || playback || exporting) return;
  recording = { start: performance.now(), samples: [{ time: 0, pose }] };
  notice = '正在录制，你的表情会同步到 3D 岛民。';
  setProgress(0);
  updateControls();
}

function finishRecording() {
  recording.samples.push({ time: DURATION, pose });
  clip = recording.samples;
  recording = null;
  clearSticker();
  suggestion = suggestCaption(clip);
  if (!captionEdited) captionInput.value = suggestion?.text ?? '';
  get('caption-suggestion').textContent = suggestion
    ? '根据' + suggestion.gesture + '推荐「' + suggestion.text + '」'
    : '没有匹配到明显动作，可以自己填台词。';
  notice = '录制完成。可以换角色、改台词，再生成 GIF。';
  setProgress(DURATION);
  updateControls();
}

function selectCharacter(button) {
  const key = button.dataset.character;
  if (!islander || exporting || key === chosenCharacter) return;
  islander.selectCharacter(key);
  chosenCharacter = key;
  clearSticker();
  stage.dataset.character = key;
  avatar.setAttribute('aria-label', '3D 岛民 ' + button.textContent.trim());
  for (const option of characterButtons) {
    option.setAttribute('aria-pressed', String(option === button));
  }
  if (clip && !recording && !playback) {
    notice = '已换角色。可以回放刚才的表演。';
    updateControls();
  }
}

function togglePlayback() {
  if (playback) {
    endPlayback();
    draw(pose);
    return;
  }
  if (!clip || recording) return;
  playback = { start: performance.now() };
  notice = '正在回放刚才的表演。';
  setProgress(0);
  updateControls();
  requestFrame();
}

function endPlayback() {
  playback = null;
  notice = '可以再次回放，或录制一段新表演。';
  setProgress(DURATION);
  updateControls();
}

function playFrame(now) {
  const elapsed = Math.min(DURATION, Math.max(0, now - playback.start));
  draw(sampleClip(clip, elapsed));
  setProgress(elapsed);
  if (elapsed >= DURATION) endPlayback();
}

async function exportSticker() {
  if (!clip || recording || exporting) return;
  exporting = true;
  clearSticker();
  stickerStatus.textContent = '正在生成动图…';
  updateControls();
  try {
    const { makeSticker } = await import('./sticker.js');
    const selected = characterButtons.find((button) => button.dataset.character === chosenCharacter);
    const blob = await makeSticker({
      clip,
      character: chosenCharacter,
      caption: captionInput.value.trim(),
      background: getComputedStyle(stage).getPropertyValue('--stage-center').trim(),
      progress(value) {
        const message = '正在生成动图 ' + Math.floor(value * 100) + '%';
        if (stickerStatus.textContent !== message) stickerStatus.textContent = message;
      },
    });
    stickerUrl = URL.createObjectURL(blob);
    stickerImage.src = stickerUrl;
    downloadLink.href = stickerUrl;
    downloadLink.download = '岛民表情包-' + selected.textContent.trim() + '.gif';
    stickerPreview.hidden = false;
    stickerStatus.textContent = '动图已生成，可以预览和下载。';
  } catch (error) {
    console.error('Sticker GIF export failed', error);
    stickerStatus.textContent = '生成失败。请再试一次。';
  } finally {
    exporting = false;
    updateControls();
  }
}

function trackFrame(now) {
  if (video.readyState < HTMLMediaElement.HAVE_CURRENT_DATA || videoTime === video.currentTime ||
      now - sampledAt < SAMPLE_INTERVAL) return;

  videoTime = video.currentTime;
  const delta = Math.min(90, now - sampledAt);
  sampledAt = now;
  const face = readFace(detector.detectForVideo(video, now));
  if (!face) {
    if (!baseline) {
      calibrationSamples = [];
      setCameraState('finding');
    } else if (now - lastFaceAt >= FACE_GRACE) {
      if (cameraState !== 'lost') setCameraState('lost');
      pose = smoothPose(pose, neutralPose, delta, true);
      draw(pose);
    }
    return;
  }

  lastFaceAt = now;
  if (!baseline) {
    setCameraState('calibrating');
    calibrationSamples.push(face);
    if (calibrationSamples.length < CALIBRATION_FRAMES) return;
    baseline = calibrate(calibrationSamples);
    calibrationSamples = [];
  }
  if (cameraState !== 'live') setCameraState('live');
  pose = smoothPose(pose, mapPose(face, baseline), delta);
  draw(pose);
  if (recording) {
    const elapsed = now - recording.start;
    if (elapsed > 0 && elapsed < DURATION) recording.samples.push({ time: elapsed, pose });
  }
}

function cameraIsTracking() {
  return Boolean(stream && detector && ['finding', 'calibrating', 'live', 'lost'].includes(cameraState));
}

function requestFrame() {
  if (!frame) frame = requestAnimationFrame(tick);
}

function tick(now) {
  frame = 0;
  if (playback) {
    playFrame(now);
  } else if (cameraIsTracking()) {
    try {
      trackFrame(now);
      if (recording) {
        const elapsed = now - recording.start;
        if (now - lastFaceAt >= FACE_GRACE) {
          cancelRecording('人脸离开画面，本次录制未保存。回到镜头前可以重录。');
        } else if (elapsed >= DURATION) {
          finishRecording();
        } else {
          setProgress(Math.max(0, elapsed));
        }
      }
    } catch (error) {
      console.error('FaceLandmarker tracking failed', error);
      stopCamera('error', '动作捕捉已中断。请重新开启摄像头。');
    }
  }
  if (playback || cameraIsTracking()) requestFrame();
}

cameraButton.addEventListener('click', () => {
  if (stream || cameraState === 'opening') stopCamera();
  else startCamera();
});
recordButton.addEventListener('click', startRecording);
replayButton.addEventListener('click', togglePlayback);
captionInput.addEventListener('input', () => {
  captionEdited = true;
  clearSticker();
  updateCaption();
});
suggestionButton.addEventListener('click', () => {
  if (!suggestion) return;
  captionEdited = false;
  captionInput.value = suggestion.text;
  clearSticker();
  updateCaption();
  captionInput.focus();
});
stickerButton.addEventListener('click', exportSticker);
characterButtons.forEach((button) => button.addEventListener('click', () => selectCharacter(button)));
document.addEventListener('visibilitychange', () => {
  if (document.hidden && recording) cancelRecording('页面已切换，本次录制未保存。');
});
window.addEventListener('pagehide', (event) => {
  if (frame) cancelAnimationFrame(frame);
  frame = 0;
  playback = null;
  stopCamera();
  detector?.close();
  detector = null;
  if (!event.persisted && stickerUrl) URL.revokeObjectURL(stickerUrl);
});

draw(pose);
updateControls();
