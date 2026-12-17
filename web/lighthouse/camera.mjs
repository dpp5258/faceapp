// Dedicated low-rate detector. The studio and games retain their single-face models.
export async function watchFaces(signal, onCount, onFailure) {
  if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
    throw Error('摄像头需要安全连接。请在本机用 localhost、127.0.0.1 或 HTTPS 打开。');
  }
  const video = document.createElement('video');
  video.muted = true;
  video.playsInline = true;
  let detector, timer, watchdog;
  function cleanup() {
    clearInterval(timer);
    clearTimeout(watchdog);
    video.srcObject?.getTracks().forEach(track => track.stop());
    video.srcObject = null;
    detector?.close();
    detector = null;
  }
  signal.addEventListener('abort', cleanup, { once: true });
  // Permission prompts can remain unanswered indefinitely. In particular, do not
  // leave an already covered page waiting forever when a browser asks again.
  watchdog = setTimeout(() => {
    if (!signal.aborted) onFailure('等待摄像头授权超时，请确认权限后重试。');
  }, 30000);
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: false, video: { facingMode: 'user', width: { ideal: 640 }, height: { ideal: 480 },
      frameRate: { ideal: 8, max: 15 } }
  });
  clearTimeout(watchdog);
  if (signal.aborted) {
    stream.getTracks().forEach(track => track.stop());
    return;
  }
  video.srcObject = stream;
  const interrupted = () => {
    if (!signal.aborted) onFailure('摄像头画面已中断，守护已暂停。请检查设备后重试。');
  };
  stream.getVideoTracks()[0].addEventListener('ended', interrupted, { signal });
  watchdog = setTimeout(interrupted, 30000);
  await video.play();
  signal.throwIfAborted();
  const { FaceLandmarker, FilesetResolver } = await import('../studio/vendor/mediapipe/vision_bundle.mjs');
  const files = await FilesetResolver.forVisionTasks(new URL('../studio/vendor/mediapipe', import.meta.url).href);
  signal.throwIfAborted();
  detector = await FaceLandmarker.createFromOptions(files, {
    baseOptions: { modelAssetPath: new URL('../studio/face_landmarker.task', import.meta.url).href, delegate: 'CPU' },
    runningMode: 'VIDEO', numFaces: 4
  });
  if (signal.aborted) return cleanup();
  let lastFrame = -1;
  timer = setInterval(() => {
    if (video.readyState < 2 || video.currentTime === lastFrame) return;
    lastFrame = video.currentTime;
    let count;
    try {
      count = detector.detectForVideo(video, performance.now()).faceLandmarks.length;
    } catch {
      return interrupted();
    }
    clearTimeout(watchdog);
    watchdog = setTimeout(interrupted, 5000);
    onCount(count);
  }, 400);
}
