'use strict';
let extra=false,expanded=new Set(),detached=new Map();
const localMinute=()=>new Date(Date.now()-new Date().getTimezoneOffset()*60000).toISOString().slice(0,16);
const supports=(p,kind)=>p.kind==='both'||p.kind===(kind==='视频'?'video':'article');
const allowed=()=>channels().filter(p=>p.enabled&&supports(p,draft.kind));
function setAccount(t,id){
 let a=account(id);
 if(!a)return;
 t.accountId=id;t.account=accountName(a,t.p);t.group=a.group
}
function scheduleStart(tid){
 extra=!!tid;expanded=new Set(tid?[tid]:[]);detached.clear();
 if(!account(draft.accountId))draft.accountId=db.config.primary;
 if(!draft.when&&draft.id&&draft.tasks.length&&draft.tasks.every(t=>t.when===draft.tasks[0].when))draft.when=draft.tasks[0].when;
 for(let t of draft.tasks){
   if(!account(t.accountId)){
      let a=db.config.accounts.find(a=>accountName(a,t.p)===t.account);
      if(a&&!t.accountId){t.accountId=a.id;t.group=a.group}
      t.ownAccount=true
   }
   if(t.when!==draft.when)t.ownTime=true;
   if(t.accountId!==draft.accountId||accountName(account(t.accountId),t.p)!==t.account)t.ownAccount=true
 }
}
function freshTask(p,id=draft.accountId){
 let t={uid:newId(),p,when:draft.when,url:'',remote:'',done:false,body:'',title:'',video:'',cover:'',ownTime:false,ownAccount:id!==draft.accountId,coverMode:''};
 setAccount(t,id);
 return t
}
function choosePlatforms(ps){
 if(!ps.length)return;
 let remove=ps.every(p=>draft.tasks.some(t=>t.p===p));
 if(remove){
   for(let p of ps)detached.set(p,draft.tasks.filter(t=>t.p===p));
   draft.tasks=draft.tasks.filter(t=>!ps.includes(t.p))
 }else{
   for(let p of ps){
     if(draft.tasks.some(t=>t.p===p))continue;
     let all=detached.get(p)||[freshTask(p)];
     for(let t of all){
       if(!t.ownAccount&&!t.done)setAccount(t,draft.accountId);
       if(!t.ownTime&&!t.done)t.when=draft.when;
       draft.tasks.push(t)
     }
     detached.delete(p)
   }
 }
 chg();schedule()
}
function schedule(){
 let selected=new Map();
 for(let t of draft.tasks)selected.set(t.p,(selected.get(t.p)||0)+1);
 const ps=allowed();
 let all=ps.map(p=>p.id);
 let keep=channels().filter(p=>!all.includes(p.id)&&selected.has(p.id));
 let btns=[['cn','国内'],['global','海外'],['all','全部平台']].map(([area,name])=>{
  let group=ps.filter(p=>area==='all'||area===p.region),n=group.filter(p=>selected.has(p.id)).length,on=n&&n===group.length;
  return B('bulk',on?'check':'',name,(on?'selectedGroup ':'')+'sm',area,(on?'取消选择':'选择')+group.length+' 个平台',`aria-pressed="${!!on}" ${group.length?'':'disabled'}`)
 }).join('');
 const extras=draft.tasks.filter(t=>t.ownAccount||t.ownTime||t.done||t.body||t.title||t.cover||t.video||t.remote||t.url||t.coverMode).length;
 const label=`<span>${selected.size} 个平台 · ${draft.tasks.length} 条发布任务${extras?'，其中 '+extras+' 条有独立设置或记录':''}</span>`;
 const aopts=db.config.accounts.map(a=>[a.id,groupName(a)]);
 $('#schedule').innerHTML=`<div class="row wrap"><div class="line tight"><h3>发布平台</h3>${pill('已选 '+selected.size,'green')}</div><div class="line tight">${btns}</div></div>
 <div class="master">
  <label><span>${I('user-round')} 统一账号</span><select id="master-account" aria-label="统一账号">${options(aopts,draft.accountId)}</select></label>
  <label><span>${I('calendar-clock')} 统一发布时间</span><input type="datetime-local" id="master-time" value="${esc(draft.when)}" aria-label="统一发布时间"></label>
  ${B('clearWhen','','清空时间','link sm','','清空后为未排期')}
 </div>
 <div class="pgrid platforms">${[...ps,...keep].map(p=>{
  let n=selected.get(p.id)||0;
  return `<button type="button" data-a="platform" data-v="${p.id}" class="${n?'picked':''}" aria-pressed="${!!n}" title="${esc(p.name+' · '+areaName(p.region)+' · '+kindName(p.kind)+(n?'，再次点击取消':''))}">${mark(p.id)}<span class="ellipsis">${esc(p.name)}</span>${n>1?'×'+n:n?I('check'):''}</button>`
 }).join('')}</div>
 <div class="sub mt8"><span id="time-hint">${timeHint()}</span>　${ps.length?'按索引显示 '+ps.length+' 个支持'+draft.kind+'的平台。再次点击平台或已选分类即可取消。':'索引中暂时没有支持'+draft.kind+'的平台，可以保存草稿后在「账号与平台」调整。'}${keep.length?' 另保留了原有任务。':''}</div>
 ${draft.tasks.length?`<div class="row scheduleBottom"><div class="line sub">${I('list-checks')}${label}</div>${B('exceptions','settings-2',extra?'收起单独设置':'单独设置 / 多账号','link')}</div><div id="per-site" ${extra?'':'hidden'}>${extra?taskRows():''}</div>`:''}`;
 $('#master-time').oninput=e=>{draft.when=e.target.value;updateCommon('time')};
 $('#master-account').onchange=e=>{draft.accountId=e.target.value;updateCommon('account')};
}
function timeHint(){return draft.when?'本地时间 · '+date(draft.when):'未排期'}
function updateCommon(type){
 $('#time-hint').textContent=timeHint();
 for(let t of draft.tasks){
  if(t.done){if(type==='time')t.ownTime=true;else t.ownAccount=true;continue}
  if(type==='account'&&!t.ownAccount)setAccount(t,draft.accountId);
  if(type==='time'&&!t.ownTime)t.when=draft.when
 }
 chg();if(extra&&$('#per-site'))$('#per-site').innerHTML=taskRows()
}
function fileOptions(role,value,p){
 let list=draft.files.filter(f=>role==='封面'?isCover(f):f.role===role);
 let mode=channel(p)?.cover||'all';
 let label=role==='封面'?(draft.kind==='图文'?'默认图文封面':'按索引 · '+orientations.find(([id])=>id===mode)[1]):'默认 · 第一份视频';
 return options([['',label],...list.map(f=>[fkey(f),f.role+' · '+f.name])],value)
}
function taskRows(){
 let list=draft.tasks.map((t,i)=>{
  let more=expanded.has(t.uid);
  let id=t.uid;
  let baseAccount=account(t.accountId),old=t.ownAccount&&(!baseAccount||t.account!==accountName(baseAccount,t.p));
  let choices=[['','跟随统一账号'],...(old?[['keep','保留 · '+t.account]]:[]),...db.config.accounts.map(a=>[a.id,accountName(a,t.p)+(a.id===db.config.primary?' · 主号':'')])];
  const field=(key,hint)=>`<input data-task="${key}" type="text" placeholder="${esc(hint)}" value="${esc(t[key])}">`;
  let canAdd=db.config.accounts.some(a=>!draft.tasks.some(y=>y.p===t.p&&y.accountId===a.id));
  return `<div class="taskedit" data-ti="${i}" data-uid="${t.uid}">
  <div class="taskLine"><div>${plat(t.p)}</div><span class="sub ellipsis" title="${esc(t.account)}">${esc(t.account)}</span><span class="sub">${esc(date(t.when))}</span>${taskStatus(t)}${B('taskExpand','settings-2',more?'收起':'设置','sm',id)}${ico('dropTask','x','移除此条任务',id)}</div>
  ${more?`<div class="taskOptions">
  <div class="three">
    <label class="field">发布账号<select data-task="accountId">${options(choices,t.ownAccount?(old?'keep':t.accountId):'')}</select></label>
    <div class="field"><label class="line tiny"><input type="checkbox" data-task="ownTime" ${t.ownTime?'checked':''}>独立时间</label><input data-task="when" type="datetime-local" value="${esc(t.when)}" ${t.ownTime?'':'disabled'}></div>
    <label class="field">状态<select data-task="done">${options([['0','待发布'],['1','已发布']],t.done?'1':'0')}</select></label>
  </div>
  <div class="two">
   <label class="field">平台标题${field('title','留空沿用作品标题')}</label>
   <label class="field">平台作品 ID${field('remote','与立记对应，保留完整 ID')}</label>
   ${draft.kind==='视频'?`<label class="field">发布视频<select data-task="video">${fileOptions('视频',t.video,t.p)}</select></label>`:''}
   <label class="field">封面<select data-task="cover">${fileOptions('封面',t.cover,t.p)}</select></label>
   ${draft.kind==='图文'?`<label class="field">发布链接${field('url','选填')}</label>`:''}
  </div>
  ${draft.kind==='视频'?`<label class="field">发布链接${field('url','发布后可填写完整链接')}</label>`:''}
  <label class="field">${draft.kind==='视频'?'平台文案':'此平台的纯文字文案（不影响公众号排版）'}<textarea rows="2" placeholder="留空使用通用内容" data-task="body">${esc(t.body)}</textarea></label>
  <div class="row"><small>${esc(t.group?'立记分组 · '+t.group:'未指定立记分组')}</small>
  ${taskHome(t)?B('copyHome','copy','复制主页','link sm',taskHome(t)):''}
  ${canAdd?B('anotherAccount','user-round-plus','增加发布账号','sm',t.uid):'<small>可在「账号与平台」中添加更多账号</small>'}</div></div>`:''}</div>`
 });
 return list.join('')
}
function updateTask(el){
 let key=el.dataset.task;
 if(!key)return;
 let t=draft.tasks[+el.closest('[data-ti]').dataset.ti];
 if(key==='accountId'){
   if(el.value==='keep')return;
   t.ownAccount=!!el.value;setAccount(t,el.value||draft.accountId)
 }else if(key==='ownTime'){
   t.ownTime=el.checked;if(!el.checked)t.when=draft.when
 }else if(key==='done'){
   t.done=el.value==='1';if(t.done&&!t.when){t.when=localMinute();t.ownTime=true}
 }else{t[key]=el.value;if(key==='cover')t.coverMode=''}
 chg();if(['accountId','ownTime','done'].includes(key))schedule();
 if(key==='when')$('[data-uid="'+t.uid+'"] .taskLine span:nth-child(3)').textContent=date(t.when)
}
Object.assign(A,{
 bulk:area=>choosePlatforms(allowed().filter(p=>area==='all'||p.region===area).map(p=>p.id)),
 platform:p=>choosePlatforms([p]),
 clearWhen:()=>{draft.when='';$('#master-time').value='';updateCommon('time')},
 exceptions:()=>{extra=!extra;schedule();if(extra)$('#per-site .taskedit')?.scrollIntoView({block:'nearest'})},
 taskExpand:id=>{if(expanded.has(id))expanded.delete(id);else expanded.add(id);schedule();$('[data-uid="'+id+'"]').scrollIntoView({block:'nearest'})},
 dropTask:id=>{draft.tasks=draft.tasks.filter(t=>t.uid!==id);expanded.delete(id);chg();schedule()},
 anotherAccount:id=>{
   let i=draft.tasks.findIndex(t=>t.uid===id),p=draft.tasks[i].p;
   let account=db.config.accounts.find(a=>!draft.tasks.some(t=>t.p===p&&t.accountId===a.id));
   if(!account)return toast('当前所有账号都已使用');
   let t=freshTask(p,account.id);t.ownAccount=true;draft.tasks.splice(i+1,0,t);
   expanded.add(t.uid);expanded.delete(id);chg();schedule();$('[data-uid="'+t.uid+'"]').scrollIntoView({block:'nearest'})
 }
});
