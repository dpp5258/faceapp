// Keep conversation turns in memory, scoped to the account and set of reports.
let restSession=null;
function closeRestChat(){
  if(restSession)restSession.panel.hidden=true;
  delete root.dataset.restChat;
}
function discardRestChat(){
  closeRestChat();restSession?.panel.remove();restSession=null;
}
window.addEventListener('faceapp-session-change',discardRestChat);
root.addEventListener('skin-record-updated',discardRestChat);

function doctorPortrait(){
  return `<svg viewBox="0 0 84 84" width="58" height="58" aria-hidden="true">
    <circle cx="42" cy="42" r="41" fill="#c0e9dc"/>
    <path fill="#fffdf3" d="M14 71Q42 40 70 71Q42 94 14 71"/>
    <path fill="none" stroke="#2e6866" stroke-width="3" d="M28 56q0 23 13 19t10-19"/>
    <path fill="#d7863f" d="M14 37Q4 3 16 8L32 20Q42 16 52 20L68 8Q80 3 70 37Q78 64 42 66Q6 64 14 37"/>
    <path fill="#ffbe97" d="M16 28l-2-14 12 10M68 28l2-14-12 10"/>
    <path fill="#fff2d4" d="M13 46Q31 51 42 20Q53 51 71 46Q68 66 42 66Q16 66 13 46"/>
    <g fill="none" stroke="#193e42" stroke-width="2.6"><circle cx="28" cy="39" r="11"/><circle cx="56" cy="39" r="11"/>
      <path d="M39 39h6M34 54Q38 60 42 54Q46 60 50 54"/></g>
    <g fill="#263f40"><circle cx="29" cy="39" r="3"/><circle cx="55" cy="39" r="3"/><ellipse cx="42" cy="49" rx="5" ry="4"/></g>
    <path stroke="#e86057" stroke-width="3" d="M60 63v10m-5-5h10"/></svg>`;
}
function restQuestions(items){
  const [latest]=items;
  const lowest=clinicMetrics.slice(1).filter(([key])=>Number.isFinite(latest[key]))
    .sort(([a],[b])=>latest[a]-latest[b])[0];
  const questions=['这份报告说明了什么？'];
  if(lowest)questions.push('如何理解'+lowest[1]+'得分？');
  if(items.slice(1).some(r=>clinicComparable(latest,r)))questions.push('和上次同条件检测相比，有哪些变化？');
  else questions.push('下次拍照要注意什么？');
  return questions;
}
async function openRestChat(focusRecord=null){
  const api=detectApi();
  if(restSession?.id===focusRecord){
    restSession.panel.hidden=false;root.dataset.restChat='true';
    restSession.panel.querySelector('input').focus();return;
  }
  discardRestChat();
  const panel=document.createElement('aside');
  const session={id:focusRecord,panel,history:[],busy:false};
  restSession=session;
  const active=()=>restSession===session;
  const q=selector=>panel.querySelector(selector);
  panel.className='rest-chat';panel.setAttribute('aria-label','休息区 · 柯基医生');
  panel.innerHTML=`<header class="rest-chat-top">${doctorPortrait()}<div><b>柯基医生</b><small>AI 护肤助手 · 休息区</small></div>
    <button type="button" class="rest-chat-close" aria-label="关闭对话">×</button></header>
    <div class="rest-chat-log" role="log" aria-live="polite"></div>
    <div class="rest-chat-quick"></div><form class="rest-chat-form" hidden>
      <input required maxlength="500" aria-label="问柯基医生" placeholder="问问这次的检测结果…">
      <button type="submit" class="rest-chat-send">发送</button></form>
    <small class="rest-chat-note">提问时会将相关检测摘要和最近对话发送给在线模型。回答仅供日常护理参考。</small>`;
  root.appendChild(panel);root.dataset.restChat='true';
  const log=q('.rest-chat-log'),quick=q('.rest-chat-quick'),form=q('form'),input=q('input');
  q('.rest-chat-close').onclick=closeRestChat;
  panel.onkeydown=e=>{if(e.key==='Escape')closeRestChat()};
  function bubble(role,text){
    const node=document.createElement('div');node.className='rest-chat-msg rest-chat-msg-'+role;
    node.textContent=text;log.append(node);log.scrollTop=log.scrollHeight;return node;
  }
  function action(label,handler){
    const button=document.createElement('button');button.type='button';button.textContent=label;
    button.onclick=handler;quick.append(button);
  }
  function empty(message,button,handler){
    log.innerHTML=`<div class="rest-invite">${doctorPortrait()}<h3>坐下来，聊聊最近的皮肤状态</h3><p></p><button></button></div>`;
    q('.rest-invite p').textContent=message;
    q('.rest-invite button').textContent=button;q('.rest-invite button').onclick=handler;
  }
  if(!api.isLoggedIn()){
    empty('登录后，我可以陪你看检测报告，解释每项分数。','登录并继续',()=>openHospital({afterLogin:()=>openRestChat(focusRecord)}));
    return;
  }
  form.onsubmit=e=>{e.preventDefault();send(input.value)};
  log.textContent='正在准备你的报告…';
  try{
    const items=focusRecord?[await api.assessment(focusRecord)]:(await api.history(1,5)).items;
    if(!active())return;
    if(!items.length){
      empty('可以先问问拍摄准备，或完成首次检测后再来解读分数。','前往皮肤检测台',()=>openHospital());
      form.hidden=false;input.placeholder='想了解什么？';
      for(const question of ['第一次检测怎么拍照？','检测会看哪些指标？'])action(question,()=>send(question));
      return;
    }
    const latest=items[0];
    log.innerHTML=`<article class="rest-report"><div><b>${focusRecord?'正在解读':'最近一次检测'}</b><time></time></div>
      ${clinicScores(latest)}<a>查看完整报告 →</a></article>`;
    q('time').textContent=String(latest.create_time||'').slice(0,16);
    q('a').href=api.summaryUrl(latest.id,'rest');
    bubble('doctor',focusRecord?'这次我们只看你选中的这份报告。想先了解哪一项？':
      '欢迎回来！我看到了你最近的 '+items.length+' 份报告。想先聊聊哪一项？');
    form.hidden=false;
    for(const question of restQuestions(items))action(question,()=>send(question));
    if(focusRecord)action('查看最近几次记录',()=>openRestChat());
    api.weeklyCarePlan(careWeek().key).then(plan=>{
      if(!active()||!plan.items.length)return;
      const link=document.createElement('a');
      link.className='rest-plan';link.href='/web/island.html?care=plan';
      link.textContent='本周护理已完成 '+plan.items.filter(t=>t.completed).length+'/'+plan.items.length+'　回顾计划 ↗';
      q('.rest-report').append(link);
    }).catch(()=>{});
    input.focus();
  }catch(error){
    if(active())empty(api.friendly(error),'重新读取',()=>{discardRestChat();openRestChat(focusRecord)});
  }
  async function send(value){
    const question=value.trim();
    if(!question||session.busy||!active())return;
    session.busy=true;input.value='';quick.hidden=true;
    input.disabled=q('.rest-chat-send').disabled=true;
    bubble('user',question);
    const answer=bubble('doctor','正在整理回答…'),md=window.SkinIsland.mdtext;
    let streamed='';
    try{
      const result=await api.chat(question,session.history,{focusRecord,onMeta(meta){
        if(focusRecord&&meta.focus_record!==focusRecord)throw new Error('服务尚未支持指定报告，请更新服务后重试。');
      },onChunk(text){
        if(!active())return;
        streamed+=text;answer.textContent=md?md.toPlain(streamed):streamed;log.scrollTop=log.scrollHeight;
      }});
      if(!active())return;
      const reply=(result.reply||streamed).trim();
      if(result.source==='ai'&&reply){
        if(md)md.render(answer,reply);else answer.textContent=reply;
        session.history.push({role:'user',content:question},{role:'assistant',content:reply});
        session.history=session.history.slice(-6);
      }else{
        answer.textContent=result.ai_enabled===false?'暂未配置在线模型，可以先查看完整报告。':'这次没有收到完整回复，请稍后重试。';
        input.value=question;
      }
    }catch(error){if(active()){answer.textContent=api.friendly(error);input.value=question}}
    finally{
      if(active()){
        session.busy=false;input.disabled=q('.rest-chat-send').disabled=false;
        quick.hidden=false;log.scrollTop=log.scrollHeight;
        if(!panel.hidden)input.focus();
      }
    }
  }
}
