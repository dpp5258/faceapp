/* 检测专用后端接口层 — web/detect/api.js
 *
 * 为什么单独一个文件：
 *   web/ 里其他模块共享同一个全局作用域（enhance.py 把它们拼进同一个 <script>），
 *   变量互相踩是迟早的事。这里用 IIFE 包起来，只往 window.SkinIsland 挂一个入口，
 *   不和 districts.js / interior.js 的全局变量产生任何交集。
 *
 * 为什么默认同源：
 *   页面由后端自己在 /web 提供服务，所以 fetch('/api/...') 是同源请求 —— 不需要
 *   CORS。想用 python -m http.server 8765 单独预览时才需要手动 setBase 到
 *   后端地址（此时浏览器会因同源策略拦截，需要后端加 CORS，暂不支持）。
 */
(function () {
  'use strict';

  var TOKEN_KEY = 'faceapp.token';
  var USER_KEY = 'faceapp.user';

  var state = {
    base: '',
    token: '',
    user: null
  };

  function safeGet(storage, key) {
    try { return storage.getItem(key); } catch (e) { return null; }
  }
  function safeSet(storage, key, val) {
    try { if (val === null) storage.removeItem(key); else storage.setItem(key, val); } catch (e) { /* 隐私模式下忽略 */ }
  }

  function defaultBase() {
    if (location.protocol === 'http:' || location.protocol === 'https:') return location.origin;
    return '';                       // file:// 打开时没有同源后端可言
  }

  state.base = defaultBase();
  state.token = safeGet(sessionStorage, TOKEN_KEY) || '';
  try { state.user = JSON.parse(safeGet(sessionStorage, USER_KEY) || 'null'); } catch (e) { state.user = null; }

  function ApiError(status, code, message) {
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.message = message;
  }
  ApiError.prototype = Object.create(Error.prototype);
  ApiError.prototype.constructor = ApiError;

  function uuid() {
    if (window.crypto && typeof window.crypto.randomUUID === 'function') {
      return window.crypto.randomUUID();
    }
    return 'k-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 12);
  }

  function setBase(base) {
    state.base = String(base || '').replace(/\/+$/, '');
    return state.base;
  }

  function getBase() { return state.base; }
  function getUser() { return state.user; }
  function isLoggedIn() { return !!state.token; }

  function setSession(token, user) {
    state.token = token || '';
    state.user = user || null;
    safeSet(sessionStorage, TOKEN_KEY, state.token || null);
    safeSet(sessionStorage, USER_KEY, state.user ? JSON.stringify(state.user) : null);
  }

  function clearSession() { setSession('', null); }

  /** 统一请求：401 自动清会话；错误统一成 ApiError（后端错误体是 {detail:{code,message}}）。 */
  function request(path, options) {
    options = options || {};
    if (!state.base) {
      return Promise.reject(new ApiError(0, 'NO_BASE',
        '没有可用的后端地址。请通过 http://<电脑IP>:8000/web/ 打开本页。'));
    }
    var headers = {};
    var extra = options.headers || {};
    for (var k in extra) { if (Object.prototype.hasOwnProperty.call(extra, k)) headers[k] = extra[k]; }
    if (state.token) headers.Authorization = 'Bearer ' + state.token;

    return fetch(state.base + path, {
      method: options.method || 'GET',
      headers: headers,
      body: options.body
    }).then(function (res) {
      if (res.status === 401) clearSession();
      if (!res.ok) {
        return res.text().then(function (text) {
          var detail = null;
          try { detail = JSON.parse(text).detail; } catch (e) { detail = null; }
          if (typeof detail === 'string') detail = { code: 'ERROR', message: detail };
          var code = (detail && detail.code) || ('HTTP_' + res.status);
          var msg = (detail && detail.message) || ('请求失败（HTTP ' + res.status + '）');
          throw new ApiError(res.status, code, msg);
        });
      }
      var ctype = res.headers.get('content-type') || '';
      if (ctype.indexOf('application/json') !== -1) {
        return res.json().then(function (data) {
          return { data: data, headers: res.headers };
        });
      }
      return { data: res, headers: res.headers };
    });
  }

  /** 登录。后端在 /api/user/login（注意不是 /api/auth/login）。 */
  function login(username, password) {
    return request('/api/user/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username: username, password: password })
    }).then(function (r) {
      setSession(r.data.token, r.data.user);
      return r.data;
    });
  }

  function logout() {
    var token = state.token;
    clearSession();
    if (!token) return Promise.resolve({ ok: true });
    // 尽力通知后端撤销；失败也不影响本地已登出
    return request('/api/user/logout', { method: 'POST' }).catch(function () { return { ok: false }; });
  }

  /**
   * 上传一张照片做真实检测。
   * @param {File} file
   * @param {{gender?:string, source?:string}} opts
   * @returns {Promise<{data:object, processTime:string}>}
   */
  function assess(file, opts) {
    opts = opts || {};
    var fd = new FormData();
    fd.append('image', file, file.name || 'photo.jpg');
    fd.append('gender', opts.gender === 'male' ? 'male' : 'female');
    fd.append('source', opts.source === 'mobile' ? 'mobile' : 'pc');
    return request('/api/assessments', {
      method: 'POST',
      body: fd,
      headers: { 'Idempotency-Key': uuid() }
    }).then(function (r) {
      return { data: r.data, processTime: r.headers.get('X-Process-Time') || '' };
    });
  }

  /** 我的历史记录（分页）。 */
  function history(page, size) {
    var q = '/api/assessments?page=' + (page || 1) + '&size=' + (size || 20);
    return request(q).then(function (r) { return r.data; });
  }

  function trend(version) {
    var query = version ? '?algorithm_version=' + encodeURIComponent(version) : '';
    return request('/api/trend' + query).then(function (r) { return r.data; });
  }

  function assessment(recordId) {
    return request('/api/assessments/' + recordId).then(function (r) { return r.data; });
  }

  function reportUrl(recordId) {
    return '/web/analysis.html?record=' + encodeURIComponent(recordId);
  }

  /**
   * 取原图。**必须带 Bearer**，所以不能直接 <img src>，得先 fetch 成 blob。
   * 已取过的 id 缓存 blob URL，避免重复下载。
   */
  var imageCache = {};
  function imageUrl(recordId, kind) {
    var path = '/api/assessments/' + recordId + (kind ? '/visuals/' + kind : '/image');
    if (imageCache[path]) return Promise.resolve(imageCache[path]);
    if (!state.base) return Promise.reject(new ApiError(0, 'NO_BASE', '没有可用的后端地址'));
    var headers = state.token ? { Authorization: 'Bearer ' + state.token } : {};
    return fetch(state.base + path, { headers: headers })
      .then(function (res) {
        if (!res.ok) throw new ApiError(res.status, 'IMAGE_FAIL',
          '报告图片加载失败（HTTP ' + res.status + '）');
        return res.blob();
      })
      .then(function (blob) {
        var url = URL.createObjectURL(blob);
        imageCache[path] = url;
        return url;
      });
  }

  /** 把后端错误码翻译成能看懂的话（不认识的码原样透出，便于排查）。 */
  var MESSAGES = {
    // 鉴权（auth_service.AuthError + auth 路由）
    UNAUTHORIZED: '登录已过期，请重新登录。',
    MISSING_CREDENTIALS: '请输入用户名和密码。',
    USER_NOT_FOUND: '账号不存在。',
    BAD_PASSWORD: '密码错误。',
    ACCOUNT_DISABLED: '账号已被禁用，请联系管理员。',
    ACCOUNT_NOT_APPROVED: '账号尚未通过审核。',
    BAD_USERNAME: '用户名长度应为 1-6 个字符。',
    BAD_PASSWORD_LENGTH: '密码长度应为 6-20 位。',
    USERNAME_TAKEN: '用户名已被占用。',
    ADMIN_LOCAL_ONLY: '管理员账号不能从网页登录。',
    // 检测（assessment_service）
    NO_FACE: '照片里没有检测到人脸，换一张正脸、光线均匀的照片试试。',
    MULTIPLE_FACES: '检测到多个人脸。皮肤检测需要单人照。',
    REGION_TOO_SMALL: '脸部占比太小，拍近一点、让脸占画面一半以上。',
    LOW_QUALITY: '照片质量不达标（过曝/模糊/倾斜），请重拍。',
    DECODE_FAILED: '图片无法解码，可能已损坏。',
    ASSESSMENT_ERROR: '分析过程出错，请重试或换一张照片。',
    // 上传校验（assessment 路由）
    BAD_EXT: '只支持 JPG / PNG / WebP。',
    EMPTY_FILE: '文件是空的。',
    IMAGE_TOO_LARGE: '图片体积超过上限（8 MB）。',
    IMAGE_TOO_LARGE_DIM: '图片像素过大（长边上限 8000）。',
    NO_IMAGES: '至少需要一张图片。',
    TOO_MANY_IMAGES: '一次最多 8 帧。',
    IDEMPOTENCY_CONFLICT: '上一次同样的请求还在处理，请稍等再试。',
    // 通用
    VALIDATION_ERROR: '请求参数不合法。',
    NOT_FOUND: '记录不存在，或不属于当前账号。',
    FILE_MISSING: '原始图片文件已丢失。',
    INTERNAL: '服务端内部错误，请查看后端日志。'
  };

  function friendly(err) {
    if (!err) return '发生未知错误。';
    if (err instanceof ApiError) return MESSAGES[err.code] || (err.message + '（' + err.code + '）');
    if (err.name === 'TypeError' || /Failed to fetch|NetworkError/.test(String(err.message))) {
      return '连不上后端服务。确认服务已启动、地址正确，且在同一局域网内。';
    }
    return err.message || String(err);
  }

  window.SkinIsland = window.SkinIsland || {};
  window.SkinIsland.detectApi = {
    ApiError: ApiError,
    setBase: setBase,
    getBase: getBase,
    getUser: getUser,
    isLoggedIn: isLoggedIn,
    login: login,
    logout: logout,
    assess: assess,
    history: history,
    trend: trend,
    assessment: assessment,
    reportUrl: reportUrl,
    imageUrl: imageUrl,
    friendly: friendly,
    uuid: uuid
  };
})();
