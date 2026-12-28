'use strict';
const newId=()=>crypto.randomUUID().replaceAll('-','');
const kinds=[['both','视频和图文'],['video','视频'],['article','图文']];
const regions=[['cn','国内'],['global','海外']];
const orientations=[['wide','优先横屏'],['tall','优先竖屏'],['all','全部封面']];
const accountName=(a,p)=>a?.profiles[p]?.nick||a?.name||'主号';
const groupName=(a,conf=db.config)=>a.name+(a.id===conf.primary?' · 主号':'');
const mainAccount=()=>db.config.accounts.find(a=>a.id===db.config.primary);
const channels=()=>db.config.platforms;
const channel=p=>channels().find(q=>q.id===p);
const account=id=>db.config.accounts.find(a=>a.id===id);
const taskHome=t=>account(t.accountId)?.profiles[t.p]?.home||channel(t.p)?.home||'';
const kindName=k=>kinds.find(([id])=>id===k)?.[1]||'';
const areaName=k=>k==='cn'?'国内':'海外';
const platformIcon=(p)=>p.id.startsWith('custom_')?`<span class="pmark" style="--p:#507585">${esc(p.name[0]||'自')}</span>`:mark(p.id);
let setup=null;
function startConfig(){
 setup={model:structuredClone(db.config||db.suggested),step:0,changed:false,first:!db.config,profile:'',expand:new Set()};
 setup.profile=setup.model.primary;dirty(false);configureView()
}
function indexChanged(){setup.changed=true;dirty(true)}
function configureView(){
 const s=setup,m=s.model;
 let steps=['设置账号','设置平台','账号主页'];
 root.innerHTML=`<div id="index-setup">
 <header class="setupHead"><div class="row">${brand}<div class="line setupHint">${I('hard-drive')}<span class="ellipsis" title="${esc(db.path)}">${esc(libraryName(db.path))}</span></div></div></header>
 <div class="setupFlow"><div class="setupInner">
 <div class="row setupTitle"><div><h1>${s.first?'设置账号与平台':'编辑账号与平台'}</h1><p class="sub">${['给作品指定默认的主号，也可以添加其他账号。','启用常用平台，调整主页和内容类型。平台属性随素材库一起迁移。','可选填各平台使用的昵称和个人主页。留空时沿用账号名称和平台主页。'][s.step]}</p></div>
 <div class="steps">${steps.map((t,i)=>`<div class="step ${s.step===i?'current':''} ${i<s.step?'done':''}"><i>${i<s.step?I('check'):i+1}</i>${t}</div>`).join('')}</div></div>
 ${s.step===0&&db.converted&&s.first?'<div class="note mb">旧版库已建立单独的立传索引，原数据库仍保留。请核对预填账号，然后继续。</div>':''}
 <div id="indexRows"></div>
 </div></div>
 <footer class="setupFoot"><div class="row"><div class="line">${B('indexCancel',s.first?'folder-open':'x',s.first?'选择其他库':'取消修改','basic')}<span class="sub" id="indexHint"></span></div><div class="line">${s.step?B('stepBack','arrow-left','上一步'):''}${s.step<2?B('stepNext','arrow-right','下一步','primary large'):B('saveIndex','check',s.first?'完成设置，进入立传':'保存索引','primary large')} </div></div></footer></div>`;
 const el=$('#index-setup');
 el.addEventListener('input',indexInput);
 el.addEventListener('change',indexChange);
 indexRows();
 if(!s.step&&s.first&&!m.accounts[0].name)$('[data-acct=name]')?.focus()
}
function indexRows(){
 const {step,model:m,profile}=setup;
 const selected=m.accounts.find(a=>a.id===profile)||m.accounts[0];
 const areas=(p,attr)=>`<select data-chan="${attr}" aria-label="${esc(p.name+' '+attr)}">${options(attr==='region'?regions:attr==='kind'?kinds:orientations,p[attr])}</select>`;
 const input=(k,v,attr,ph,max=160)=>`<input type="text" data-${k} value="${esc(v)}" maxlength="${max}" placeholder="${esc(ph)}" aria-label="${esc(attr)}">`;
 let markup='';
 if(step===0){
   markup=`<section class="panel setupPanel">
   <div class="row sectionHeading"><div><h2>发布账号</h2><small>新建作品默认使用主号，选择多个平台也只需设置一次。</small></div>${B('addAccount','user-round-plus','添加账号')}</div>
   <div class="acctHeader"><span>默认主号</span><span>账号名称 <em>*</em></span><span>对应的立记分组 <small>选填</small></span><span></span></div>
   ${m.accounts.map((a,j)=>`<div data-acid="${a.id}" class="acctRow ${m.primary===a.id?'isPrimary':''}">
     <label class="line"><input type="radio" name="primary" value="${a.id}" ${m.primary===a.id?'checked':''}>${m.primary===a.id?'主号':'设为主号'}</label>
     ${input('acct="name"',a.name,'账号名称 '+(j+1),j?'例如，工作室英文号':'例如，山川摄影工作室')}
     ${input('acct="group"',a.group,'对应的立记分组','与立记中的分组名称保持一致')}
     ${ico('dropAccount','trash-2','从索引移除账号',a.id,m.accounts.length===1||m.primary===a.id?'disabled':'')}</div>`).join('')}
   <div class="note mt line start">${I('link-2')}<span>立记 Excel 里，一个作品可以来自不同的分组。填写对应的分组名后，立传会结合平台、分组和作品 ID 匹配数据。留空时只匹配唯一的作品 ID。</span></div>
   </section>
   <div class="two setupShortcuts"><div class="line">${tile('calendar-clock')}<div><h3>一份排期</h3><p class="sub">默认使用统一发布时间，也可单独调整。</p></div></div><div class="line">${tile('shield-check')}<div><h3>账号信息只保存在本机</h3><p class="sub">仅记录名称和主页，不需要登录或填写密码。</p></div></div></div>`
 }else if(step===1){
   markup=`<div class="panel setupPanel">
   <div class="row sectionHeading"><div class="line"><h2>发布平台</h2>${pill('已启用 '+m.platforms.filter(p=>p.enabled).length,'green')}</div>
   <div class="line">${[['cn','国内'],['global','海外'],['all','全部平台']].map(([key,t])=>B('indexBulk','',t,'sm',key)).join('')}${B('addPlatform','plus','添加平台')}</div></div>
   <div class="sub mb">以下是可修改的预设。视频和图文同时适用的平台会在两个板块中显示。选中的平台需填写主页链接。</div>
   <div class="channelRow channelHeader"><span>启用</span><span>平台名称</span><span>地区</span><span>平台属性</span><span>默认视频封面</span><span>平台主页链接</span><span></span></div>
   ${m.platforms.map(p=>`<div class="channelRow ${p.enabled?'':'inactive'}" data-site="${p.id}"><input type="checkbox" data-enable="${p.id}" aria-label="启用${esc(p.name)}" ${p.enabled?'checked':''}>
   <label class="line">${platformIcon(p)}${input('chan="name"',p.name,'平台名称','名称',80)}</label>${areas(p,'region')}${areas(p,'kind')}${p.kind==='article'?'<small>使用图文封面</small>':areas(p,'cover')}
   ${input('chan="home"',p.home,p.name+'的主页','https://',4096)}
   ${p.id.startsWith('custom_')?ico('dropPlatform','trash-2','移除此平台',p.id):ico('siteLink','copy','复制平台主页',p.id)}</div>`).join('')}
   </div>`
 }else{
   markup=`<div class="panel setupPanel">
   <div class="row sectionHeading"><div><h2>各账号的平台资料 <small>选填</small></h2><p class="sub">如果各平台都使用同一个账号名，可以直接完成设置。</p></div>
    <div class="line">当前账号<select id="whichProfile" aria-label="选择账号">${options(m.accounts.map(a=>[a.id,groupName(a,m)]),selected.id)}</select></div></div>
   <div class="profileRow channelHeader"><span>平台</span><span>此平台的昵称</span><span>此账号的个人主页链接</span></div>
   ${m.platforms.filter(p=>p.enabled).map(p=>`<div class="profileRow" data-site="${p.id}"><div class="line">${platformIcon(p)}<b class="ellipsis">${esc(p.name)}</b></div>
   ${input('prof="nick"',selected.profiles[p.id]?.nick||'','平台昵称',selected.name)}
   ${input('prof="home"',selected.profiles[p.id]?.home||'','个人主页链接',p.home,4096)}</div>`).join('')}</div>`
 }
 $('#indexRows').innerHTML=markup;
 $('#indexHint').textContent=step===0?'':m.accounts.length+' 个账号 · '+m.platforms.filter(p=>p.enabled).length+' 个平台'
}
function indexInput(e){
 const el=e.target,{acct,chan,prof}=el.dataset,m=setup.model;
 if(acct){m.accounts.find(a=>a.id===el.closest('[data-acid]').dataset.acid)[acct]=el.value;indexChanged()}
 if(chan||prof){
   let p=el.closest('[data-site]').dataset.site;
   if(chan)m.platforms.find(x=>x.id===p)[chan]=el.value;
   if(prof){let a=m.accounts.find(x=>x.id===setup.profile);(a.profiles[p]??={nick:'',home:''})[prof]=el.value}
   indexChanged()
 }
}
function indexChange(e){
 let el=e.target,m=setup.model;
 if(el.name==='primary'){m.primary=el.value;setup.profile=el.value;indexChanged();indexRows()}
 if(el.dataset.enable){m.platforms.find(p=>p.id===el.dataset.enable).enabled=el.checked;indexChanged();indexRows()}
 if(el.dataset.chan==='kind'){indexRows()}
 if(el.id==='whichProfile'){setup.profile=el.value;indexRows()}
}
function validateIndex(step){
 const m=setup.model,seen=new Set();
 const fail=(msg,el)=>{el?.scrollIntoView({block:'center'});el?.focus();toast(msg);return false};
 const okurl=v=>{try{let u=new URL(v);return /^https?:\/\//i.test(v)&&!u.password&&!u.username&&!/[\s\\<>"]/.test(v)}catch{return false}};
 if(!step){
  for(let a of m.accounts){
   a.name=a.name.trim();a.group=a.group.trim();let k=a.name.toLocaleLowerCase();
   if(!k||seen.has(k))return fail(!k?'请填写账号名称':'请使用不同的账号名称',$('[data-acid="'+a.id+'"] [data-acct=name]'));
   seen.add(k)
  }
 }else if(step===1){
   if(!m.platforms.some(p=>p.enabled))return fail('请至少启用一个平台');
   for(let p of m.platforms){
    p.name=p.name.trim();p.home=p.home.trim();
    let k=p.name.toLocaleLowerCase(),row=$('[data-site="'+p.id+'"]');
    if(!k||seen.has(k))return fail('平台名称不能为空或重复',$('[data-chan=name]',row));seen.add(k);
    if((p.enabled||p.home)&&!okurl(p.home))return fail('请填写完整的平台主页链接，以 https:// 或 http:// 开头',$('[data-chan=home]',row))
   }
 }else{
   for(let a of m.accounts)for(let [id,pr] of Object.entries(a.profiles)){
    pr.home=pr.home.trim();pr.nick=pr.nick.trim();
    if(pr.home&&!okurl(pr.home)){setup.profile=a.id;indexRows();return fail('请检查个人主页链接的格式',$('[data-site="'+id+'"] [data-prof=home]'))}
   }
 }
 return true
}
function addPlatform(){
 setup.model.platforms.push({id:'custom_'+newId(),name:'',region:'cn',kind:'both',enabled:true,cover:'all',home:''});indexChanged();indexRows();
 const el=$$('[data-chan=name]').at(-1);el.scrollIntoView({block:'center'});el.focus()
}
Object.assign(A,{
 editIndex:()=>startConfig(),
 addAccount:()=>{setup.model.accounts.push({id:newId(),name:'',group:'',profiles:{}});indexChanged();indexRows();$$('[data-acct=name]').at(-1).focus()},
 dropAccount:id=>{let m=setup.model;if(id===m.primary)return;
 let go=()=>{m.accounts=m.accounts.filter(a=>a.id!==id);if(setup.profile===id)setup.profile=m.primary;indexChanged();indexRows()};
 if(db.config?.accounts.some(a=>a.id===id))confirmBox('从账号索引移除？','历史发布任务会保留原有账号名称。此操作仅修改当前索引草稿。','移除',go);else go()},
 indexCancel:()=>{
   let back=()=>{dirty(false);let first=setup.first;setup=null;if(first){db=null;welcome()}else nav('catalog')};
   if(setup.changed)confirmBox('离开索引设置？','本次修改尚未保存。','放弃修改',back);else back()
 },
 stepBack:()=>{setup.step--;configureView()},
 stepNext:()=>{if(validateIndex(setup.step)){setup.step++;configureView()}},
 addPlatform,dropPlatform:id=>{
    if(db.works.some(w=>w.tasks.some(t=>t.p===id)))return toast('已有关联的发布任务，请取消勾选来停用');
    let m=setup.model;m.platforms=m.platforms.filter(p=>p.id!==id);for(let a of m.accounts)delete a.profiles[id];indexChanged();indexRows()
 },
 indexBulk:area=>{let ps=setup.model.platforms.filter(p=>area==='all'||area===p.region),yes=!ps.every(p=>p.enabled);for(let p of ps)p.enabled=yes;indexChanged();indexRows()},
 siteLink:id=>copy(setup.model.platforms.find(p=>p.id===id).home),
 saveIndex:async()=>{
   if(!validateIndex(2))return;
   let data=await call('catalog',setup.model,'正在建立索引');
   let first=setup.first;dirty(false);setup=null;setDb(data);nav(first?'works':'catalog');toast(first?'账号与平台已设置 · 默认使用主号':'索引已更新')
 }
});
function accountTools(){
 return '<div class="line"><span class="sub">查看账号</span>'+select('acct',db.config.accounts.map(a=>[a.id,groupName(a)]),filters.acct||db.config.primary)+'</div><span class="gap"></span>'+tabs('kind',[['','全部'],['cn','国内'],['global','海外']])+search('搜索平台或昵称')
}
function catalogView(){
 let current=account(filters.acct)||mainAccount();
 let rows=channels().filter(p=>(!filters.kind||p.region===filters.kind)&&match(filters.q,p.name,current.profiles[p.id]?.nick));
 if(!rows.length)return none();
 return `<div class="panel pad indexSummary line mb">${tile('user-round')}<div class="gap"><div class="line"><h2 class="ellipsis">${esc(current.name)}</h2>${current.id===db.config.primary?pill('主号','green'):pill('其他账号')}</div><p class="sub">立记分组　${esc(current.group||'未指定')}　·　修改索引会用于新任务，已有任务保留保存时的账号信息。</p></div></div>`+
  table(['平台','地区','内容类型','账号昵称','账号或平台主页','状态'],rows.map(p=>{
    let profile=current.profiles[p.id],url=profile?.home||p.home;
    return `<tr><td>${plat(p.id)}</td><td>${areaName(p.region)}</td><td>${kindName(p.kind)}</td><td class="break">${esc(accountName(current,p.id))}</td><td><div class="line"><span class="sub ellipsis" style="max-width:clamp(140px,17vw,340px)" title="${esc(url)}">${esc(url||'—')}</span>${url?ico('copyHome','copy','复制主页链接',url):''}</div></td><td>${p.enabled?pill('已启用','green'):pill('已停用')}</td></tr>`
  }))
}
A.copyHome=url=>copy(url);

const tagKey=t=>t.normalize('NFKC').toLocaleLowerCase();
function tokens(input){
 let seen=new Set(),out=[];
 for(let t of (Array.isArray(input)?input.join(' '):input||'').split(/[\s#＃,，、;；|｜\u200b\ufeff]+/u)){
  let k=tagKey(t);if(!k||seen.has(k))continue;seen.add(k);out.push(t)
 }
 return out
}
const tagString=arr=>tokens(arr).map(t=>'#'+t+' ').join('');
function tagView(){
 let rows=db.tagList.filter(t=>match(filters.q,t.name)&&(!filters.kind||(filters.kind==='pin'?t.pinned:!t.count)));
 if(!db.tagList.length)return empty('tags','建一个自己的标签库','保存作品后，使用过的标签会自动收录。也可以先输入一批常用词，用空格、井号或逗号分隔。',B('newTags','plus','批量添加','primary'));
 if(!rows.length)return none();
 return paginate(rows,items=>`<div class="tagCards">${items.map(t=>`<div class="panel tagItem">
 <div class="row"><button class="tagText" data-a="copyTag" data-v="${esc(t.name)}" title="复制 #${esc(t.name)} "><span class="ellipsis">#${esc(t.name)}</span>${I('copy')}</button>${ico('pinTag',t.pinned?'pin-off':'pin',t.pinned?'取消置顶':'置顶',t.name)}</div>
 <div class="row"><span class="sub">${t.count?'用于 '+t.count+' 条作品':'尚未使用'}</span>${t.pinned?pill('置顶','green'):''}${t.count?B('withTag','','查看作品','link sm',t.name):ico('forgetTag','trash-2','移除未用标签',t.name)}</div>
 </div>`).join('')}</div>`)
}
async function changeBank(mode,text){
 db.tagList=await call('tagBank',{mode,text});
 if(page==='tags')draw(true)
}
Object.assign(A,{
 copyTag:name=>copy(tagString(name)),
 withTag:name=>{nav('works');filters.onlyTag=name;tools();list()},
 clearTag:()=>{filters.onlyTag='';curpage=1;tools();list()},
 newTags:()=>{
  const d=modal('批量添加标签',`<label class="field">标签内容<textarea id="new-tags" rows="4" placeholder="输入或粘贴标签，空格、逗号、顿号和井号都可分隔"></textarea></label><div class="note mt break" id="tag-example"></div>`,`<span class="gap sub">重复标签会自动合并</span>${B('close','','取消')}${B('storeTags','plus','存入标签库','primary')}`,560);
  let input=$('#new-tags');input.focus();
  let render=()=>{$('#tag-example').textContent=tagString(input.value)||'例如，输入「户外 露营」将保存为「#户外 #露营 」'};
  input.oninput=render;render()
 },
 storeTags:async(v,b,d)=>{await changeBank('add',$('#new-tags').value);close(d);toast('标签库已更新')},
 pinTag:name=>changeBank('pin',name),
 forgetTag:name=>confirmBox('移除未使用的标签？','#'+name,'移除',()=>changeBank('remove',name))
});
let showAllTags=false;
function editTags(){
 return `<div class="tagEditor">
 <div class="row"><h4>${draft.kind==='视频'?'视频标签':'文章标签'} <small>选填</small></h4><div class="line tight">${B('flushCopy','hash','复制标签','link sm','tags')}${B('flushCopy','copy','标题＋标签','link sm','combined')}</div></div>
 <div class="tagBox" id="tagBox"><div id="takenTags" class="chips"></div><input id="tag-input" placeholder="输入内容，按空格或回车添加" autocomplete="off" aria-label="添加标签"></div>
 <div class="row mt8"><small>常用标签</small>${db.tagList.length>12?B('allTags','chevron-down','全部标签','link sm'):''}</div><div id="familiar" class="tagChips"></div></div>`
}
function refreshTags(){
 let tags=tokens(draft.tags),active=new Set(tags.map(tagKey));
 $('#takenTags').innerHTML=tags.map(t=>`<button class="tchip active" data-a="toggleTag" data-v="${esc(t)}" title="移除标签">#${esc(t)}${I('x')}</button>`).join('');
 let text=tagKey($('#tag-input').value.replace(/^[#＃]+/,'').trim()),matches=text?db.tagList.filter(t=>tagKey(t.name).includes(text)):db.tagList;
 let words=showAllTags?matches:matches.slice(0,12);
 $('#familiar').innerHTML=words.map(t=>`<button class="tchip ${active.has(tagKey(t.name))?'added':''}" data-a="toggleTag" data-v="${esc(t.name)}" title="用于 ${t.count} 条作品">${t.pinned?I('pin'):''}#${esc(t.name)}${active.has(tagKey(t.name))?I('check'):''}</button>`).join('')||(text?'<small>按回车添加这个标签，保存作品后会自动收录。</small>':'<small>保存后自动收录，常用的会排在前面。</small>');
 $('#familiar').classList.toggle('extended',showAllTags)
}
function flushTags(){
 const input=$('#tag-input');if(!input)return;
 if(input.value){
  draft.tags=tagString([draft.tags,input.value]);input.value='';refreshTags();chg()
 }
}
function bindTagInput(){
 refreshTags();
 let el=$('#tag-input');el.addEventListener('keydown',e=>{
   if(e.isComposing||e.keyCode===229)return;
   if(e.key==='Enter'||e.key===','||e.key==='，'||e.key===' '){e.preventDefault();flushTags()}
   if(e.key==='Backspace'&&!el.value&&draft.tags){draft.tags=tagString(tokens(draft.tags).slice(0,-1));refreshTags();chg()}
 });
 el.addEventListener('input',e=>{
    chg();
    if(!e.isComposing&&/[\s，,、;；]$/.test(el.value))flushTags();
    else if(!e.isComposing)refreshTags()
 });
 el.addEventListener('compositionend',refreshTags);
 el.addEventListener('paste',e=>{
   let text=e.clipboardData?.getData('text/plain');
   if(text){e.preventDefault();el.setRangeText(text,el.selectionStart,el.selectionEnd,'end');flushTags()}
 });
 el.addEventListener('blur',flushTags);
 $('#tagBox').onclick=e=>{if(e.target.matches('#tagBox,#takenTags'))el.focus()}
}
A.toggleTag=name=>{
 const el=$('#tag-input');
 if(el&&tagKey(name).includes(tagKey(el.value.replace(/^[#＃]+/,'').trim())))el.value='';
 flushTags();
 let tags=tokens(draft.tags);let idx=tags.findIndex(t=>tagKey(t)===tagKey(name));
 if(idx<0)tags.push(name);else tags.splice(idx,1);
 draft.tags=tagString(tags);refreshTags();chg()
};
A.allTags=(v,b)=>{showAllTags=!showAllTags;b.innerHTML=I('chevron-down')+(showAllTags?'收起':'全部标签');refreshTags()};
