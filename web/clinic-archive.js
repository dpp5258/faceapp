// Fetch summaries only. Photos are requested for the visible rows, never for the full archive.
function createClinicArchive(api,choose,valid,focus){
  const owner=api.getUser();
  const pageSize=5;
  let records=[],loading=null,day='',page=0,pair=[];
  const owned=()=>valid()&&owner===api.getUser();
  async function load(){
    const rows=[];
    for(let n=1;owned();n++){
      const batch=await api.history(n,100);
      if(!owned())return;
      rows.push(...batch.items);
      if(rows.length>=batch.total||!batch.items.length)break;
    }
    if(!owned())return;
    records=Array.from(new Map(rows.map(r=>[r.id,r])).values());
    hospitalRecords=records;
    const at=records.findIndex(r=>String(r.id)===focus);
    if(at>=0)page=Math.floor(at/pageSize);
  }
  const score=(r,k='skin_score')=>clinicNumber(r?.[k]);
  const stamp=r=>String(r.create_time||'').slice(0,19).replace('T',' ');
  const before=r=>records.slice(records.indexOf(r)+1).find(b=>clinicComparable(r,b));
  function fillPhoto(box,r){
    box.innerHTML=clinicIcon('photo');
    if(!r.image_path)return;
    api.imageUrl(r.id).then(url=>{
      if(!owned()||!box.isConnected)return;
      const img=new Image();img.alt='检测照片';img.src=url;
      box.replaceChildren(img);
    }).catch(()=>{});
  }
  function summary(body){
    const a=records[0],b=before(a);
    body.innerHTML=`<div class="records-summary">
      <div><span>最新综合分</span><strong>${score(a)}</strong></div>
      <div><span>累计检测</span><strong>${records.length} <small>次</small></strong></div>
      <div><span>较上次同条件检测</span><strong>${b?clinicDiff(a.skin_score,b.skin_score):'—'}</strong></div>
      <button class="clinic-primary">${clinicIcon('scan')}去检测</button></div>`;
    body.querySelector('button').onclick=()=>choose('observe');
  }
  function list(body,active){
    summary(body);
    const filtered=records.filter(r=>!day||stamp(r).startsWith(day));
    const pages=Math.max(1,Math.ceil(filtered.length/pageSize));
    page=Math.max(0,Math.min(page,pages-1));
    body.insertAdjacentHTML('beforeend',`<div class="archive-heading"><h2>检测记录</h2>
        <label>筛选日期 <input type="date" aria-label="筛选日期" value="${day}"></label>
        <button data-clear>全部日期</button><button data-pair>两次对比</button></div>
      <div class="archive-list"></div>
      <footer class="archive-pages"><span>共 ${filtered.length} 条</span><button data-prev>上一页</button>
      ${page+1} / ${pages}<button data-next>下一页</button></footer>`);
    const q=s=>body.querySelector(s),area=q('.archive-list');
    const redraw=()=>{if(active()){list(body,active);body.scrollTop=0}};
    q('input').onchange=e=>{day=e.target.value;page=0;redraw()};
    q('[data-clear]').onclick=()=>{day='';page=0;redraw()};
    q('[data-prev]').disabled=!page;q('[data-next]').disabled=page>=pages-1;
    q('[data-prev]').onclick=()=>{page--;redraw()};
    q('[data-next]').onclick=()=>{page++;redraw()};
    q('[data-pair]').onclick=()=>choose('compare');
    function selected(){
      q('[data-pair]').textContent=pair.length?'对比已选（'+pair.length+'/2）':'两次对比';
      for(const b of area.querySelectorAll('[data-compare-id]')){
        b.checked=pair.includes(Number(b.dataset.compareId));
        b.disabled=!b.checked&&pair.length===2;
      }
    }
    if(!filtered.length){
      area.innerHTML=`<div class="archive-empty">${clinicIcon('profile')}<h3>${day?'当天没有检测记录':'还没有检测记录'}</h3>
        <p>${day?'换个日期试试，或查看全部日期。':'完成首次检测后，可以在这里查看报告和分数变化。'}</p></div>`;
    }
    let month='';
    for(const r of filtered.slice(page*pageSize,(page+1)*pageSize)){
      const date=stamp(r),key=date.slice(0,7);
      if(key!==month){
        const h=document.createElement('h4');h.textContent=key.replace('-',' 年 ')+' 月';
        area.append(h);month=key;
      }
      const row=document.createElement('article');row.className='archive-row';
      row.innerHTML=`<input type="checkbox"><div class="archive-thumb"></div>
        <div class="archive-date"><b></b><small></small></div>${clinicScores(r)}
        <div class="archive-actions"><a data-report-record>查看报告 →</a><a data-advice>护理建议</a></div>
        <button class="archive-delete" title="删除检测记录" aria-label="删除检测记录">删除</button>`;
      const get=s=>row.querySelector(s);
      get('b').textContent=date.slice(5,10).replace('-',' 月 ')+' 日';
      get('small').textContent=date.slice(11,19);
      const check=get('input');
      check.setAttribute('aria-label','选择 '+date+' 对比');
      check.dataset.compareId=String(r.id);
      check.onchange=()=>{pair=check.checked?[...pair,r.id]:pair.filter(id=>id!==r.id);selected()};
      fillPhoto(get('.archive-thumb'),r);
      const report=get('[data-report-record]');report.href=api.reportUrl(r.id,true);
      report.dataset.reportRecord=String(r.id);
      get('[data-advice]').href=report.href+'#advice-title';
      get('.archive-delete').onclick=async e=>{
        if(!confirm('确定删除 '+date+' 的检测记录和原图吗？删除后无法恢复。'))return;
        const button=e.currentTarget;button.disabled=true;
        try{
          await api.deleteAssessment(r.id);
          if(!owned())return;
          records=records.filter(a=>a.id!==r.id);hospitalRecords=records;
          pair=pair.filter(id=>id!==r.id);
          root.dispatchEvent(new Event('skin-record-updated'));
          redraw();
        }catch(err){if(active()){button.disabled=false;alert(api.friendly(err))}}
      };
      area.append(row);
      if(String(r.id)===focus){
        focus=null;row.classList.add('focused');
        requestAnimationFrame(()=>{if(active())report.focus()});
      }
    }
    selected();
  }
  function compare(body){
    body.innerHTML='<div class="archive-heading"><h2>两次对比</h2><button>返回记录</button></div>';
    body.querySelector('button').onclick=()=>choose('records');
    if(records.length<2){
      body.insertAdjacentHTML('beforeend','<div class="archive-empty"><h3>还需要至少两次检测</h3><p>请尽量使用同一设备，在相近光线下拍摄。</p><button>去检测</button></div>');
      body.querySelector('.archive-empty button').onclick=()=>choose('observe');return;
    }
    const first=records.find(r=>r.id===pair[0])||records[0];
    const second=records.find(r=>r.id===pair[1])||before(first)||records.find(r=>r.id!==first.id);
    let chosen=[first,second];
    const panel=document.createElement('div');panel.className='clinic-compare';body.append(panel);
    function update(){
      chosen.sort((a,b)=>records.indexOf(b)-records.indexOf(a));
      const [a,b]=chosen,ok=clinicComparable(a,b);
      panel.innerHTML=`<div class="compare-pickers"></div>
        <a class="clinic-primary" href="/web/compare/?first=${a.id}&second=${b.id}&from=clinic-records">进入影像对比 ↗</a>
        <p class="comparison-note">${ok?'两条记录检测条件一致，右侧显示较早一次到较新一次的分数变化。':'两次检测条件不同或数据不完整，仅展示原始分数，不计算变化。'}</p>
        <table><thead><tr><th>指标</th><th>较早一次</th><th>较新一次</th><th>变化</th></tr></thead>
        <tbody>${clinicMetrics.map(([key,label])=>`<tr><th>${label}</th><td>${score(a,key)}</td>
          <td>${score(b,key)}</td><td>${ok?clinicDiff(b[key],a[key]):'—'}</td></tr>`).join('')}</tbody></table>`;
      chosen.forEach((r,i)=>{
        const pick=document.createElement('div');
        pick.innerHTML='<div class="archive-thumb"></div><select></select><a>查看报告 ↗</a>';
        const field=pick.querySelector('select');
        field.setAttribute('aria-label',i?'较新一次':'较早一次');
        for(const item of records)if(item!==chosen[1-i])field.add(new Option(stamp(item)+' · #'+item.id,item.id));
        field.value=String(r.id);
        pick.querySelector('a').href=api.reportUrl(r.id,true);
        fillPhoto(pick.firstElementChild,r);
        field.onchange=()=>{
          chosen[i]=records.find(item=>item.id===Number(field.value));
          pair=chosen.map(item=>item.id);update();
        };
        panel.firstElementChild.append(pick);
      });
    }
    update();
  }
  async function render(body,id,active){
    body.innerHTML='<p role="status">正在读取个人档案…</p>';
    try{
      if(!loading)loading=load();
      await loading;
      if(!active()||!owned())return;
      if(id==='compare')compare(body);else list(body,active);
    }catch(error){
      loading=null;
      if(!active())return;
      body.firstElementChild.textContent=api.friendly(error);
      const retry=document.createElement('button');retry.textContent='重试';
      retry.onclick=()=>choose(id);body.append(retry);
    }
  }
  return {render};
}
function clinicTrend(body,api,state){
  const panel=document.createElement('section');panel.className='clinic-trend';body.append(panel);
  const reportUrl=id=>{
    const query=new URLSearchParams({record:id,from:'trend',days:panel.querySelector('[data-period]').value,
      metric:panel.querySelector('[data-trend-metric]').value,version:panel.querySelector('[data-trend-version]').value});
    query.set('id',id);query.set('from','clinic-trend');query.delete('record');
    return '/web/report/?'+query;
  };
  window.SkinIsland.trend.render(panel,{...api,reportUrl},()=>{},{clinic:true,state});
}
