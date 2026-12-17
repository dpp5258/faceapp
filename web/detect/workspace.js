(function () {
  'use strict';
  const api = window.SkinIsland.detectApi;
  const get = id => document.getElementById(id);
  const video = get('camera');
  const input = get('photo-input');
  const status = get('analysis-status');
  const preview = get('photo-preview');
  const source = new URLSearchParams(location.search).get('from');
  let mode = 'upload', stream, opening = false, busy = false, checking = false, capturing = false, files = [], previewUrl, key;
  let releaseCamera;
  let captured = 0;
  let revision = 0;

  function message(text, ok = false) {
    status.textContent = text;
    status.dataset.ok = String(ok);
    get('capture-feedback').hidden = !text;
  }

  function renderProgress() {
    const progress = get('burst-progress');
    progress.hidden = !capturing && !captured;
    Array.from(progress.children).forEach((step, index) => step.classList.toggle('is-captured', index < captured));
  }

  function showQuality(checks, native) {
    const list = get('quality-findings');
    list.replaceChildren();
    list.hidden = !checks;
    get('quality-empty').hidden = Boolean(checks);
    if (!checks) return;
    const rows = [
      ['人脸', checks.face && checks.face.count === 1, checks.face ? checks.face.count + ' 张' : '暂无'],
      ['清晰度', checks.sharpness?.ok, checks.sharpness?.ok ? '通过' : '需复核'],
      ['曝光', checks.exposure?.ok, checks.exposure?.ok ? '通过' : '需复核'],
    ];
    if (checks.tilt) rows.push(['面部姿态', checks.tilt.ok, checks.tilt.ok ? '通过' : '需复核']);
    if (native) {
      rows.push(['原照有效脸宽', native.face_width >= 550, native.face_width+' px']);
      rows.push(['光照均匀性', native.cheek_light_delta !== null && native.cheek_light_delta <= 24,
        native.cheek_light_delta === null ? '有效区域不足' : '两颊差 '+native.cheek_light_delta]);
      for (const [key,label] of [['acne','痘痘候选'],['pore','毛孔状特征'],['redness','相对红度'],['pigment','肤色不均']]) {
        rows.push([label, native[key].ok, native[key].ok ? '满足条件' : '暂不可分析']);
      }
    }
    for (const [label, ok, value] of rows) {
      const term = document.createElement('dt');
      term.textContent = label;
      const detail = document.createElement('dd');
      detail.textContent = value;
      detail.classList.toggle('is-warning', !ok);
      list.append(term, detail);
    }
  }

  function render() {
    const camera = mode === 'camera';
    get('upload-mode').setAttribute('aria-pressed', String(!camera));
    get('camera-mode').setAttribute('aria-pressed', String(camera));
    get('upload-empty').hidden = camera || files.length > 0;
    get('camera-empty').hidden = !camera || Boolean(stream) || files.length > 0;
    get('camera-live').hidden = !camera || !stream;
    get('open-camera').disabled = opening;
    get('retake').hidden = !files.length;
    get('retake').textContent = camera ? '重新拍摄' : '更换照片';
    get('check-photo').hidden = !files.length;
    get('check-photo').disabled = busy || checking;
    get('take-burst').hidden = !camera || !stream;
    get('capture-label').textContent = camera ? '辅助体验 · 提供传统参考结果' : 'JPG、PNG、WebP · 最大 24 MB';
    get('analyze').disabled = busy || checking || !files.length;
    get('analyze').textContent = busy && !capturing ? '正在检测…' : '开始检测';
    for (const control of ['upload-mode', 'camera-mode', 'retake', 'take-burst']) get(control).disabled = busy;
    get('capture-state').textContent = capturing ? '正在连拍' : busy ? '正在分析'
      : checking ? '正在检查质量' : files.length ? (camera ? '三张照片已拍摄' : '照片已就绪')
        : opening ? '等待摄像头权限' : stream ? '摄像头已开启' : camera ? '等待开启摄像头' : '等待照片';
    get('capture-indicator').dataset.state = busy || checking || opening ? 'active'
      : files.length || stream ? 'ready' : '';
    get('file-caption').hidden = !files.length;
    get('capture-feedback').setAttribute('aria-busy', String(busy || checking || opening));
    renderProgress();
  }

  function stopCamera() {
    stream?.getTracks().forEach(track => track.stop());
    stream = undefined;
    video.srcObject = null;
    releaseCamera?.();
    releaseCamera = null;
  }

  function clearSelection() {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    previewUrl = undefined;
    files = [];
    captured = 0;
    key = undefined;
    input.value = '';
    preview.hidden = true;
    preview.removeAttribute('src');
    get('file-caption').textContent = '';
    showQuality(null);
  }

  function switchMode(next) {
    if (busy || mode === next) return;
    revision++;
    opening = false;
    stopCamera();
    clearSelection();
    mode = next;
    message('');
    render();
  }

  async function selectFile(file) {
    if (!file || busy || mode !== 'upload') return;
    const current = ++revision;
    clearSelection();
    render();
    if (!/^image\/(jpeg|png|webp)$/.test(file.type) || file.size > 24 * 1024 * 1024 || !file.size) {
      message('请选择 24 MB 以内的 JPG、PNG 或 WebP 原照。');
      return;
    }
    const url = URL.createObjectURL(file);
    const image = new Image();
    image.src = url;
    try { await image.decode(); }
    catch (_) {
      URL.revokeObjectURL(url);
      if (current === revision) message('照片无法读取，请换一张图片。');
      return;
    }
    if (current !== revision) { URL.revokeObjectURL(url); return; }
    setPhotos([file], url);
    get('file-caption').textContent = file.name;
    message('');
  }

  function setPhotos(photos, url) {
    files = photos;
    key = api.uuid();
    previewUrl = url;
    preview.src = url;
    preview.hidden = false;
    render();
  }

  async function openCamera() {
    if (!navigator.mediaDevices?.getUserMedia) {
      message('当前地址无法使用摄像头。请改用照片上传，或从本机 localhost 或 HTTPS 打开。');
      return;
    }
    const current = ++revision;
    opening = true;
    message('等待摄像头权限…', true);
    render();
    try {
      releaseCamera = FaceCamera.claim('皮肤检测');
      const candidate = await navigator.mediaDevices.getUserMedia({video: {facingMode: 'user', width: {ideal: 1280}}, audio: false});
      if (current !== revision) { candidate.getTracks().forEach(track => track.stop()); return; }
      stream = candidate;
      stream.getVideoTracks()[0].addEventListener('ended', () => {
        if (stream !== candidate) return;
        revision++;
        opening = false;
        stopCamera();
        message('摄像头已断开，请重新连接。');
        render();
      }, {once:true});
      video.srcObject = stream;
      await video.play();
      if (current === revision) message('');
    } catch (error) {
      if (current !== revision) return;
      stopCamera();
      message(error.name === 'NotAllowedError' ? '摄像头权限未授予。允许访问后可重试，也可以上传照片。' : '无法打开摄像头，请确认设备可用或上传已有照片。');
    } finally {
      if (current === revision) { opening = false; render(); }
    }
  }

  async function capture() {
    if (!stream || busy || !video.videoWidth) return;
    busy = true;
    capturing = true;
    captured = 0;
    render();
    const current = revision;
    try {
      const canvas = document.createElement('canvas');
      const scale = Math.min(1, 1200 / Math.max(video.videoWidth, video.videoHeight));
      canvas.width = Math.round(video.videoWidth * scale);
      canvas.height = Math.round(video.videoHeight * scale);
      const context = canvas.getContext('2d');
      const photos = [];
      for (let index = 0; index < 3; index++) {
        if (current !== revision) return;
        context.drawImage(video, 0, 0, canvas.width, canvas.height);
        const blob = await new Promise(resolve => canvas.toBlob(resolve, 'image/jpeg', .94));
        if (!blob) throw new Error('无法读取摄像头画面，请重试。');
        photos.push(new File([blob], 'capture-' + (index + 1) + '.jpg', {type:'image/jpeg'}));
        captured = photos.length;
        renderProgress();
        message('已拍摄 ' + photos.length + ' / 3', true);
        if (index < 2) await new Promise(resolve => setTimeout(resolve, 280));
      }
      if (current !== revision) return;
      stopCamera();
      setPhotos(photos, URL.createObjectURL(photos[1]));
      get('file-caption').textContent = '已拍摄三张 · 当前预览为第二张';
      message('');
    } catch (error) {
      captured = 0;
      if (current === revision) message(error.message);
    } finally { capturing = false; busy = false; render(); }
  }

  function login() {
    const params = new URLSearchParams({return: 'detect'});
    if (source === 'clinic' || source === 'island') params.set('from', source);
    location.assign('../account/?' + params);
  }

  async function inspectPhoto() {
    if (!files.length || busy || checking) return;
    if (!api.isLoggedIn()) { login(); return; }
    const current = revision;
    const isBurst = files.length > 1;
    checking = true;
    render();
    message(isBurst ? '正在检查预览照片…' : '正在检查照片…', true);
    try {
      const result = await api.photoQuality(files[isBurst ? 1 : 0]);
      if (current !== revision) return;
      const {face, tilt, exposure, sharpness, resolution} = result.checks;
      showQuality(result.checks, isBurst ? null : result.native);
      const notices = [];
      if (!face?.count) notices.push('未找到清晰的人脸，请让整张脸入镜。');
      if (face?.count > 1) notices.push('画面有多张脸，请使用单人照片。');
      if (tilt && !tilt.ok) notices.push('头部倾斜，请正对镜头。');
      if (!sharpness.ok) notices.push('照片偏糊，建议重新对焦。');
      if (!exposure.ok) notices.push('曝光不均，建议在柔和自然光下重拍。');
      if (!resolution.ok) notices.push('照片尺寸偏小，建议使用清晰原图。');
      message((isBurst ? '预览照片 · ' : '') + (notices.join(' ') || '清晰度、曝光和面部姿态未提示明显异常。'), !notices.length);
    } catch (error) {
      if (current !== revision) return;
      if (error.status === 401) login(); else message(api.friendly(error));
    } finally { checking = false; render(); }
  }

  async function analyze() {
    if (!files.length || busy || checking) return;
    if (!api.isLoggedIn()) { login(); return; }
    busy = true;
    render();
    message('正在上传照片并分析，请稍候。', true);
    try {
      const options = {source: matchMedia('(pointer:coarse)').matches ? 'mobile' : 'pc', key};
      const response = files.length > 1 ? await api.burst(files, options) : await api.assess(files[0], options);
      const url = new URL(api.reportUrl(response.data.id), location.origin);
      if (source === 'clinic' || source === 'island') url.searchParams.set('from', source);
      location.assign(url);
    } catch (error) {
      if (error.status === 401) login();
      else message(api.friendly(error));
    } finally { busy = false; render(); }
  }

  const stage = get('drop-zone');
  stage.ondragover = event => {
    event.preventDefault();
    if (mode === 'upload' && !busy) stage.classList.add('dragging');
  };
  stage.ondragleave = () => stage.classList.remove('dragging');
  stage.ondrop = event => {
    event.preventDefault();
    stage.classList.remove('dragging');
    selectFile(event.dataTransfer.files[0]);
  };
  input.onchange = () => selectFile(input.files[0]);
  get('upload-mode').onclick = () => switchMode('upload');
  get('camera-mode').onclick = () => switchMode('camera');
  get('open-camera').onclick = openCamera;
  get('take-burst').onclick = capture;
  get('retake').onclick = () => {
    if (mode === 'upload') { input.click(); return; }
    clearSelection(); render(); openCamera();
  };
  get('analyze').onclick = analyze;
  get('check-photo').onclick = inspectPhoto;
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden || (!stream && !opening)) return;
    revision++;
    opening = false;
    stopCamera();
    message('页面已切到后台，摄像头已关闭。');
    render();
  });
  window.addEventListener('pagehide', () => { revision++; stopCamera(); if (previewUrl) URL.revokeObjectURL(previewUrl); });
  render();
})();
