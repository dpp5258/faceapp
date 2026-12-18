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
    // 切换账号后不能继续复用上一账号的照片缓存。
    if (state.token !== token && imageCache) {
      Object.keys(imageCache).forEach(function (id) { URL.revokeObjectURL(imageCache[id]); });
      imageCache = {};
    }
    state.token = token || '';
    state.user = user || null;
    safeSet(sessionStorage, TOKEN_KEY, state.token || null);
    safeSet(sessionStorage, USER_KEY, state.user ? JSON.stringify(state.user) : null);
    window.dispatchEvent(new Event('account-changed'));
    window.dispatchEvent(new Event('faceapp-session-change'));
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
    var requestToken = state.token;
    if (requestToken) headers.Authorization = 'Bearer ' + requestToken;

    return fetch(state.base + path, {
      method: options.method || 'GET',
      keepalive: !!options.keepalive,
      headers: headers,
      body: options.body
    }).then(function (res) {
      if (res.status === 401 && requestToken === state.token && path !== '/api/user/login' && path !== '/api/user/password') clearSession();
      if (!res.ok) {
        return res.text().then(function (text) {
          var detail = null;
          try { detail = JSON.parse(text).detail; } catch (e) { detail = null; }
          if (typeof detail === 'string') detail = { code: 'ERROR', message: detail };
          var code = (detail && detail.code) || ('HTTP_' + res.status);
          if (res.status === 401 && requestToken === state.token && code === 'UNAUTHORIZED') clearSession();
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
    // 先发出带原令牌的请求，再清本地会话，否则服务端无法注销。
    var pending = token ? request('/api/user/logout', { method: 'POST', keepalive: true }) : Promise.resolve({ ok: true });
    clearSession();
    return pending.catch(function () { return { ok: false }; });
  }

  function register(username, password) {
    return request('/api/user/register', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username: username, password: password })
    }).then(function (r) { setSession(r.data.token, r.data.user); return r.data; });
  }

  function profile() {
    return request('/api/user/profile').then(function (r) {
      setSession(state.token, r.data.user);
      return r.data;
    });
  }

  function updateUsername(username) {
    return request('/api/user/profile', {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username: username })
    }).then(function (r) { setSession(state.token, r.data.user); return r.data; });
  }

  function changePassword(oldPassword, newPassword) {
    return request('/api/user/password', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ old_password: oldPassword, new_password: newPassword })
    }).then(function (r) { setSession(r.data.token, state.user); return r.data; });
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
    if (opts.gender) fd.append('gender', opts.gender);
    fd.append('source', opts.source === 'mobile' ? 'mobile' : 'pc');
    return request('/api/assessments', {
      method: 'POST',
      body: fd,
      headers: { 'Idempotency-Key': opts.key || uuid() }
    }).then(function (r) {
      return { data: r.data, processTime: r.headers.get('X-Process-Time') || '' };
    });
  }

  function burst(files, opts) {
    var fd = new FormData();
    files.forEach(function (file) { fd.append('images', file, file.name); });
    fd.append('source', opts.source);
    return request('/api/assessments/burst', {
      method: 'POST', body: fd, headers: { 'Idempotency-Key': opts.key || uuid() }
    }).then(function (r) { return { data: r.data }; });
  }

  /** 我的历史记录（分页）。 */
  function history(page, size, days, date) {
    var query = new URLSearchParams({page: page || 1, size: size || 20});
    if (days) query.set('days', days);
    if (date) query.set('date', date);
    return request('/api/assessments?' + query).then(function (r) { return r.data; });
  }

  function trend(version, days) {
    var query = new URLSearchParams();
    if (version) query.set('algorithm_version', version);
    if (days) query.set('days', days);
    return request('/api/trend?' + query).then(function (r) { return r.data; });
  }

  function assessment(recordId) {
    return request('/api/assessments/' + encodeURIComponent(recordId)).then(function (r) {
      // 早期报告可能只有图层尺寸，没有可渲染的测量结果。两种报告都保留可用的基础信息。
      const visuals = r.data.visuals;
      const native = visuals?.native;
      if (native && (!native.regions?.all || !native.quality?.texture ||
          !Array.isArray(native.image_size) || native.image_size.length !== 2 ||
          typeof native.acne?.method !== 'string')) {
        delete visuals.native;
      }
      return r.data;
    });
  }

  /** 解析一个 SSE 事件块 → {event, data}；心跳注释行（`: ping`）返回 null。 */
  function parseSseEvent(block) {
    var name = '';
    var dataLines = [];
    var lines = block.split(/\r?\n/);
    for (var i = 0; i < lines.length; i++) {
      var line = lines[i];
      if (!line || line.charAt(0) === ':') continue;      // 空行 / SSE 注释（保活心跳）
      var colon = line.indexOf(':');
      var field = colon === -1 ? line : line.slice(0, colon);
      var value = colon === -1 ? '' : line.slice(colon + 1);
      if (value.charAt(0) === ' ') value = value.slice(1);
      if (field === 'event') name = value;
      else if (field === 'data') dataLines.push(value);
    }
    if (!name && !dataLines.length) return null;
    var payload = null;
    if (dataLines.length) {
      try { payload = JSON.parse(dataLines.join('\n')); } catch (e) { payload = null; }
    }
    return { event: name || 'message', data: payload };
  }

  /**
   * 读一个 SSE 响应，按 `event:` 分发，返回 `done` 事件的数据。
   *
   * 为什么不用 EventSource：它不能带 `Authorization` 头，而本项目的流式接口都要
   * Bearer 令牌。所以用 fetch + `response.body.getReader()` 自己拆帧。
   * 「柯基医生建议」和「休息区对话」共用这一份拆帧逻辑。
   */
  async function readSse(response, handlers, incompleteCode, incompleteMessage) {
    const opts = handlers || {};
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let pending = '';
    try {
      while (true) {
        const { value, done } = await reader.read();
        pending += decoder.decode(value, { stream: !done });
        // SSE 以空行分隔事件；最后一段可能是半个事件，留到下一轮再拼
        const blocks = pending.split(/\r?\n\r?\n/);
        pending = blocks.pop();
        for (const block of blocks) {
          const message = parseSseEvent(block);
          if (!message) continue;
          if (message.event === 'meta') {
            if (typeof opts.onMeta === 'function') opts.onMeta(message.data || {});
            continue;
          }
          if (message.event === 'chunk') {
            if (typeof opts.onChunk === 'function' && message.data && message.data.text) {
              opts.onChunk(message.data.text);
            }
            continue;
          }
          if (message.event === 'done') return message.data || {};
        }
        if (done) {
          // 收尾：末尾若还留着完整的一帧（没有尾随空行），也别丢掉
          const tail = pending.trim() ? parseSseEvent(pending) : null;
          if (tail && tail.event === 'done') return tail.data || {};
          throw new ApiError(0, incompleteCode, incompleteMessage);
        }
      }
    } finally {
      await reader.cancel().catch(() => {});
      reader.releaseLock();
    }
  }

  /**
   * 生成柯基医生建议（SSE 流式；后端仍是「护肤建议」那条链路）。
   *
   * @param {number|string} recordId
   * @param {{onMeta?:Function, onChunk?:Function, force?:boolean}} [options]
   *   onMeta(meta)   —— 首帧 `meta`：provider / model / ai_enabled / cached
   *   onChunk(text)  —— 生成过程中的增量文本，**是未经解析的原始 LLM 输出**
   *                     （前面还有 `## core_summary` 等小节），调用方自行取舍
   *   force          —— `true` 时带 `?force=1`：**忽略已保存的建议，重新调一次模型**。
   *                     不带这个参数时后端是幂等的（`cached: true` 直接回放旧文本），
   *                     所以「重新生成」按钮必须传它，否则点了等于没点。
   * @returns {Promise<object>} `done` 事件的数据 —— 落库后的权威结果
   */
  async function generateAdvice(recordId, options) {
    const opts = options || {};
    const path = '/api/assessments/' + encodeURIComponent(recordId) + '/ai'
      + (opts.force ? '?force=1' : '');
    const { data: response } = await request(path, { method: 'POST' });
    return readSse(response, opts, 'ADVICE_INCOMPLETE', '建议生成中断，请重试。');
  }

  /**
   * 休息区对话：问柯基医生（SSE 流式）。
   *
   * 服务端自己装配「最近几次检测」的上下文，前端只负责把问句和历史发过去 ——
   * 不要把记录数据塞进请求体，那既不可信也没必要。
   *
   * @param {string} message 本次问句
   * @param {Array<{role:string, content:string}>} history 最近几轮对答（role 只允许 user/assistant）
   * @param {{onMeta?:Function, onChunk?:Function}} [options]
   * @returns {Promise<object>} done 数据：{ reply, source, ai_enabled, records, ai_error }
   */
  async function chat(message, history, options) {
    const opts = options || {};
    const { data: response } = await request('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: message || '', history: history || [], focus_record: opts.focusRecord || undefined })
    });
    return readSse(response, opts, 'CHAT_INCOMPLETE', '回答中断了，请再问一次。');
  }

  function summaryUrl(recordId, source) {
    const query = new URLSearchParams({record: recordId});
    if (source) query.set('from', source);
    return '/web/analysis.html?' + query;
  }

  function reportUrl(recordId, source) {
    const prefix = '/web/report/?id=' + encodeURIComponent(recordId);
    const context = source === true ? 'clinic-records' : source;
    return ['plan', 'care', 'clinic-records', 'clinic-trend'].includes(context) ? prefix + '&from=' + context : prefix;
  }

  function careOverview(limit = 20, before = null) {
    const params = new URLSearchParams({ limit: String(limit) });
    if (before !== null) params.set('before', String(before));
    return request('/api/care?' + params).then(result => result.data);
  }

  function saveCare(path, method, payload) {
    return request('/api/care/' + path, {
      method,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    }).then(result => result.data);
  }

  function addCottageEntry(payload, photo) {
    if (!photo) return saveCare('diary', 'POST', payload);
    const body = new FormData();
    body.append('payload', JSON.stringify(payload));
    body.append('image', photo);
    return request('/api/care/diary/with-image', { method: 'POST', body }).then(result => result.data);
  }
  /**
   * 取原图。**必须带 Bearer**，所以不能直接 <img src>，得先 fetch 成 blob。
   * 已取过的 id 缓存 blob URL，避免重复下载。
   */
  var imageCache = {};
  function imageUrl(recordId, kind) {
    return privateImage('/api/assessments/' + recordId + (kind ? '/visuals/' + kind : '/image'));
  }
  function privateImage(path) {
    if (imageCache[path]) return Promise.resolve(imageCache[path]);
    if (!state.base) return Promise.reject(new ApiError(0, 'NO_BASE', '没有可用的后端地址'));
    var token = state.token;
    var headers = token ? { Authorization: 'Bearer ' + token } : {};
    return fetch(state.base + path, { headers: headers })
      .then(function (res) {
        if (res.status === 401 && state.token === token) clearSession();
        if (!res.ok) throw new ApiError(res.status, 'IMAGE_FAIL',
          '报告图片加载失败（HTTP ' + res.status + '）');
        return res.blob();
      })
      .then(function (blob) {
        if (state.token !== token) throw new ApiError(401, 'UNAUTHORIZED', '请重新登录。');
        if (imageCache[path]) return imageCache[path];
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
    USER_NOT_FOUND: '账号不存在，请先注册，或检查用户名是否正确。',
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
    DECODE_FAILED: '图片无法解码，可能已损坏。',
    ASSESSMENT_ERROR: '分析过程出错，请重试或换一张照片。',
    // 上传校验（assessment 路由）
    BAD_EXT: '只支持 JPG / PNG / WebP。',
    EMPTY_FILE: '文件是空的。',
    IMAGE_TOO_LARGE: '图片体积超过上传上限。',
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

  function office(path = '', method = 'GET', body) {
    return request('/api/office' + path, {
      method, keepalive: path === '/events',
      headers: {'Content-Type':'application/json'}, body:JSON.stringify(body)
    }).then(result => result.data);
  }

  function clearPhotos() {
    Object.values(imageCache).forEach(url => URL.revokeObjectURL(url));
    imageCache = {};
  }

  async function deleteAssessment(id) {
    const path = '/api/assessments/' + encodeURIComponent(id);
    await request(path, {method:'DELETE'});
    for (const key of Object.keys(imageCache)) {
      if (!key.startsWith(path + '/')) continue;
      URL.revokeObjectURL(imageCache[key]);
      delete imageCache[key];
    }
  }

  window.SkinIsland = window.SkinIsland || {};
  window.SkinIsland.detectApi = {
    ApiError: ApiError,
    setBase: setBase,
    getBase: getBase,
    getUser: getUser,
    isLoggedIn: isLoggedIn,
    login: login,
    register: register,
    profile: profile,
    updateUsername: updateUsername,
    changePassword: changePassword,
    office,
    officeEvent: kind => {
      if (isLoggedIn()) office('/events', 'POST', {kind}).catch(() => {});
    },
    clearPhotos,
    deleteAssessment,
    closeAccount: async password => {
      await office('/close', 'POST', {password, confirm:'注销我的账号'});
      clearSession();
    },
    editContact: async values => {
      const r = await request('/api/user/profile', {method:'PATCH', headers:{'Content-Type':'application/json'}, body:JSON.stringify(values)});
      setSession(state.token, r.data.user);
    },
    logout: logout,
    assess: assess,
    burst: burst,
    photoQuality: function (file) {
      var form = new FormData();
      form.append('image', file, file.name);
      return request('/api/assessments/quality', { method: 'POST', body: form }).then(function (r) { return r.data; });
    },
    history: history,
    trend: trend,
    assessment: assessment,
    reanalyze: function (id) {
      return request('/api/assessments/' + encodeURIComponent(id) + '/reanalyze', { method: 'POST' })
        .then(function (r) { return r.data; });
    },
    generateAdvice: generateAdvice,
    chat: chat,
    lighthouseSettings: () => request('/api/lighthouse/settings').then(r => r.data),
    saveLighthouseSettings: values => request('/api/lighthouse/settings', {
      method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(values)
    }).then(r => r.data),
    unlockLighthouse: password => request('/api/lighthouse/unlock', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ password })
    }).then(r => r.data),

    reportUrl: reportUrl,
    summaryUrl: summaryUrl,
    removeAssessment: function (id) { return request('/api/assessments/' + encodeURIComponent(id), { method: 'DELETE' }); },
    compare: function (first, second) { return request('/api/assessments/compare?' + new URLSearchParams({
      first: first, second: second
    })).then(function (r) { return r.data; }); },
    spatialCompare: function (first, second) { return request('/api/assessments/spatial-compare?' + new URLSearchParams({
      first: first, second: second
    })).then(function (r) { return r.data; }); },
    careOverview,
    skinProfile: () => request('/api/care/profile').then(result => result.data),
    saveSkinProfile: payload => saveCare('profile', 'PUT', payload),
    addCottageEntry,
    weeklyCarePlan: week => request('/api/care/plan?week_start=' + encodeURIComponent(week)).then(result => result.data),
    pastCareWeeks: week => request('/api/care/plan/weeks?before=' + encodeURIComponent(week)).then(result => result.data),
    copyCareTask: (id, week) => saveCare('plan/' + encodeURIComponent(id) + '/copy', 'POST', {week_start: week}),
    addCareTask: payload => saveCare('plan', 'POST', payload),
    updateCareTask: (id, payload) => saveCare('plan/' + encodeURIComponent(id), 'PUT', payload),
    careImageUrl: id => privateImage('/api/care/diary/' + encodeURIComponent(id) + '/image'),
    exportData: function () { return request('/api/export').then(function (r) { return r.data; }); },
    care: function (page, size) { return request('/api/user/care?' + new URLSearchParams({
      page: page || 1, size: size || 20
    })).then(function (r) { return r.data; }); },
    saveSkin: function (data) { return request('/api/user/care/profile', {
      method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data)
    }).then(function (r) { return r.data; }); },
    addCareEntry: function (data) { return request('/api/user/care/diary', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data)
    }).then(function (r) { return r.data; }); },
    imageUrl: imageUrl,
    friendly: friendly,
    uuid: uuid
  };
})();
