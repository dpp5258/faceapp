// 休息区 · 柯基医生对话（侧边栏）
//
// 为什么单独一个文件：`enhance.py` 把所有模块拼进同一个 <script>，共享一个全局
// 作用域。这里只往外暴露 `openRestChat / closeRestChat` 两个函数，别的名字都待在
// 这个文件内部，避免和 districts.js / interior.js 的变量互相踩。
//
// 数据从哪来：**服务端**装配（`services/chat_service.build_context`）——只带当前
// 登录用户自己的最近 5 条记录。前端不把记录塞进请求体（不可信，也没必要），
// 开场白里的数字则来自已有的 `GET /api/assessments`，让用户能当场核对。

let restChatEl = null;          // 侧边栏容器
let restChatLog = null;         // 消息区
let restChatInput = null;       // 输入框
let restChatBusy = false;       // 正在等回答
let restChatHistory = [];       // 最近几轮对答（不落库）
let restChatGreeted = false;    // 开场白只发一次

const REST_CHAT_QUICK = [
  '我最近一次检测怎么样？',
  '这两周有变好吗？',
  '我现在最该注意什么？'
];

function restChatApi() {
  return window.SkinIsland && window.SkinIsland.detectApi;
}

function restChatNum(value) {
  return typeof value === 'number' && isFinite(value) ? value.toFixed(1) : '—';
}

/** 模型回复可能带 `**加粗**` / `- 列表`，交给 mdtext 渲染；没有该模块就退回纯文本。 */
function restChatRender(el, text, plain) {
  const md = window.SkinIsland && window.SkinIsland.mdtext;
  if (!md) { el.textContent = text; return; }
  if (plain) el.textContent = md.toPlain(text);
  else md.render(el, text);
}

function restChatBubble(role, text) {
  const bubble = document.createElement('div');
  bubble.className = 'rest-chat-msg rest-chat-msg-' + role;
  if (role === 'doctor') restChatRender(bubble, text);
  else bubble.textContent = text;
  restChatLog.appendChild(bubble);
  restChatLog.scrollTop = restChatLog.scrollHeight;
  return bubble;
}

function restChatState(text) {
  const status = restChatEl.querySelector('[data-rest-chat-scope]');
  if (status) status.textContent = text;
}

/** 开场白：用真实的最近记录说一句话，用户一眼就能核对它到底看到了什么。 */
function restChatGreeting() {
  const api = restChatApi();
  if (!api || !api.isLoggedIn()) {
    restChatBubble('doctor', '先登录，我才能看到你的检测记录。可以在「小岛医院 → 皮肤观察室」登录后再来找我。');
    restChatState('未登录 · 看不到你的检测记录');
    return;
  }
  restChatState('正在读取你的检测记录…');
  api.history(1, 5).then(function (page) {
    const items = (page && page.items) || [];
    if (!items.length) {
      restChatBubble('doctor', '我这边还没有你的检测记录。先去「皮肤观察室」做一次检测，再来找我聊。');
      restChatState('暂无检测记录');
      return;
    }
    const latest = items[0];
    restChatBubble('doctor',
      '我看了你最近的 ' + items.length + ' 条记录。最新一次（' + (latest.create_time || '时间未知') + '）：' +
      '综合 ' + restChatNum(latest.skin_score) + ' 分，痘痘 ' + restChatNum(latest.acne_score) +
      '、毛孔 ' + restChatNum(latest.pore_score) + '、泛红 ' + restChatNum(latest.redness_score) +
      '、均匀 ' + restChatNum(latest.uniform_score) + '。想问什么？');
    restChatState('已读取 ' + items.length + ' 条检测记录');
  }).catch(function (error) {
    restChatBubble('doctor', (api.friendly ? api.friendly(error) : '读取检测记录失败。'));
    restChatState('读取记录失败');
  });
}

function restChatSetBusy(busy) {
  restChatBusy = busy;
  const send = restChatEl.querySelector('.rest-chat-send');
  if (send) send.disabled = busy;
  if (restChatInput) restChatInput.disabled = busy;
  if (restChatEl) {
    restChatEl.querySelectorAll('[data-rest-ask]').forEach(function (b) { b.disabled = busy; });
  }
}

async function restChatSend(text) {
  const api = restChatApi();
  const question = String(text || '').trim();
  if (!question || restChatBusy) return;
  if (!api || !api.isLoggedIn()) {
    restChatBubble('doctor', '需要先登录才能对话。');
    return;
  }
  restChatInput.value = '';
  restChatBubble('user', question);
  const reply = restChatBubble('doctor', '…');
  restChatSetBusy(true);
  restChatState('柯基医生正在想…');
  let streamed = '';
  try {
    const result = await api.chat(question, restChatHistory.slice(-6), {
      onMeta(meta) {
        if (meta && meta.ai_enabled === false) {
          restChatState('在线模型未配置');
        }
      },
      onChunk(chunk) {
        streamed += chunk;
        // 流式阶段走纯文本：`**` 还没配对时别先闪出星号
        restChatRender(reply, streamed, true);
        restChatLog.scrollTop = restChatLog.scrollHeight;
      }
    });
    const answer = (result.reply || streamed || '').trim();
    if (result.source === 'ai' && answer) {
      restChatRender(reply, answer);
      restChatHistory.push({ role: 'user', content: question });
      restChatHistory.push({ role: 'assistant', content: answer });
      restChatHistory = restChatHistory.slice(-6);
      restChatState('柯基医生看的是你最近 5 条检测记录');
      return;
    }
    // 没配 Key / 调用失败：如实说出来，不用一句编的回复糊过去
    reply.textContent = result.ai_error || '柯基医生这次没答上来，稍后再试。';
    reply.classList.add('rest-chat-msg-error');
    restChatState('这次没答上来');
  } catch (error) {
    reply.textContent = api.friendly ? api.friendly(error) : '对话失败，请稍后再试。';
    reply.classList.add('rest-chat-msg-error');
    restChatState('对话中断');
  } finally {
    restChatSetBusy(false);
    if (restChatInput && restChatEl && !restChatEl.hidden) restChatInput.focus();
  }
}

function ensureRestChat() {
  if (restChatEl) return restChatEl;
  const aside = document.createElement('aside');
  aside.className = 'rest-chat';
  aside.hidden = true;
  aside.setAttribute('aria-label', '休息区 · 柯基医生');
  aside.innerHTML =
    '<header class="rest-chat-top">' +
      '<div class="rest-chat-who"><span class="rest-chat-face" aria-hidden="true">🐕</span>' +
      '<div><b>柯基医生</b><small data-rest-chat-scope>正在读取你的检测记录…</small></div></div>' +
      '<button type="button" class="rest-chat-close" aria-label="关闭对话">关闭</button>' +
    '</header>' +
    '<div class="rest-chat-log" role="log" aria-live="polite"></div>' +
    '<div class="rest-chat-quick" role="group" aria-label="快捷提问">' +
      REST_CHAT_QUICK.map(function (q) {
        return '<button type="button" data-rest-ask="' + q + '">' + q + '</button>';
      }).join('') +
    '</div>' +
    '<form class="rest-chat-form">' +
      '<input class="rest-chat-input" type="text" maxlength="500" ' +
      'placeholder="问柯基医生…" aria-label="问柯基医生">' +
      '<button type="submit" class="rest-chat-send">发送</button>' +
    '</form>' +
    '<p class="rest-chat-note">柯基医生是岛上的卡通角色；回答由在线模型根据你的检测记录生成，不是医学诊断。</p>';
  root.appendChild(aside);

  restChatEl = aside;
  restChatLog = aside.querySelector('.rest-chat-log');
  restChatInput = aside.querySelector('.rest-chat-input');

  aside.querySelector('.rest-chat-close').onclick = closeRestChat;
  aside.querySelectorAll('[data-rest-ask]').forEach(function (button) {
    button.onclick = function () { restChatSend(button.dataset.restAsk); };
  });
  aside.querySelector('.rest-chat-form').onsubmit = function (event) {
    event.preventDefault();
    restChatSend(restChatInput.value);
  };
  return aside;
}

function openRestChat() {
  ensureRestChat();
  restChatEl.hidden = false;
  root.dataset.restChat = 'true';
  if (!restChatGreeted) {
    restChatGreeted = true;
    restChatGreeting();
  }
  if (restChatInput) restChatInput.focus();
}

function closeRestChat() {
  if (!restChatEl) return;
  restChatEl.hidden = true;
  delete root.dataset.restChat;
}
