'use strict';
const $=(s,r=document)=>r.querySelector(s), $$=(s,r=document)=>[...r.querySelectorAll(s)];
const root=$('#app'), esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const I=(name)=>name?`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linejoin="round" stroke-linecap="round" class="ic" aria-hidden="true">${ICONS[name]||ICONS.file}</svg>`:'';
const B=(a,i,t,cls='',v='',title='',extra='')=>`<button type="button" class="${cls}" data-a="${a}" data-v="${esc(v)}" ${title?`title="${esc(title)}" aria-label="${esc(title)}"`:''} ${extra}>${I(i)}${esc(t)}</button>`;
const ico=(a,i,title,v='',extra='')=>B(a,i,'','icon',v,title,extra);
const pill=(t,c='',i='')=>`<span class="pill ${c}">${I(i)}${esc(t)}</span>`;
const tile=(i,c='')=>`<span class="tile ${c}">${I(i)}</span>`;
const fmt=n=>n==null?'—':Number(n).toLocaleString('zh-CN');
function bytes(n){if(!n)return '0 B';let x=Math.min(Math.floor(Math.log(n)/Math.log(1024)),4);return +(n/1024**x).toFixed(x>1?2:1)+' '+['B','KB','MB','GB','TB'][x]}
const date=s=>s?s.slice(0,16).replace('T',' '):'未排期';
const today=()=>{let d=new Date();return new Date(d-d.getTimezoneOffset()*60000).toISOString().slice(0,10)};
const options=(pairs,value)=>pairs.map(([v,t])=>`<option value="${esc(v)}" ${v===value?'selected':''}>${esc(t)}</option>`).join('');
const select=(f,pairs,value=filters[f],attr='')=>`<select data-filter="${f}" ${attr}>${options(pairs,value)}</select>`;
const tabs=(f,pairs,value=filters[f])=>`<div class="tabs">${pairs.map(([v,t])=>B('tab','',t,value===v?'active':'',v,'',`data-field="${f}"`)).join('')}</div>`;
const match=(q,...s)=>!q||s.join(' ').toLocaleLowerCase().includes(q.trim().toLocaleLowerCase());
const total=(arr,k)=>{let x=arr.map(a=>a.data[k]).filter(n=>typeof n==='number');return x.length?x.reduce((a,b)=>a+b,0):null};
const palette={dy:['抖','#23272e'],xhs:['红','#ea4254'],wx:['视','#e99225'],bili:['B','#169bbe'],bj:['百','#3866ca'],zh:['知','#2974df'],mp:['微','#17a06d'],toutiao:['头','#df524d'],wb:['博','#ef6943'],yt:['YT','#e34440'],x:['X','#21282d'],tt:['TT','#293336'],ig:['IG','#c94d82'],fb:['f','#386acb'],li:['in','#2674a7']};
const mark=p=>`<span title="${esc(P[p])}" class="pmark" style="--p:${palette[p]?.[1]||'#738982'}">${esc(palette[p]?.[0]||P[p]?.slice(0,1)||'自')}</span>`;
const plat=p=>`<span class="plat">${mark(p)}${esc(P[p])}</span>`;
const stat=(icon,label,n)=>`<div class="stat panel"><div class="line sub">${I(icon)}${esc(label)}</div><strong class="ellipsis" title="${esc(n)}">${esc(n)}</strong></div>`;
const empty=(i,h,p,b='')=>`<div class="panel empty">${i==='folderArt'?'<img src="folder.svg" alt="">':tile(i)}<h2>${esc(h)}</h2><p>${esc(p)}</p>${b}</div>`;
const table=(headers,rows,cl='')=>`<div class="panel bleed ${cl}"><table class="table"><thead><tr>${headers.map(x=>'<th>'+esc(x)+'</th>').join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
const brand=`<div class="logo"><svg viewBox="0 0 44 44" fill="none"><rect width="44" height="44" rx="11" fill="#074844"/><path d="M5 17.5 37 7l-8.5 31-9.1-10.4-7.1 5.8 2-10.5z" fill="#9cf4ce"/><path d="M12.3 33.4 14.3 23 37 7 18.2 26.6z" fill="#17ad90"/><path d="M18.2 26.6l-5.9 6.8 7.8-5.3z" fill="#13685b"/><path d="M7 11h6M5 14h4" stroke="#63d0a9" stroke-width="1.8" stroke-linecap="round"/></svg><b>立传</b></div>`;
let db=null,P={},assets={},works={},page='works',filters={},view='grid',selected=new Set(),serial=0,salt='',toastTimer,curpage=1;
const A={},pending=new Map(),wait=$('#wait');
function toast(s){
 clearTimeout(toastTimer);
 let box=$('#toast');box.textContent=s;box.hidden=false;
 let parent=$$('dialog[open]').at(-1)||document.body;parent.append(box);
 toastTimer=setTimeout(()=>{box.hidden=true;document.body.append(box)},3000)
}
const bridge=window.chrome.webview;
function call(op,data={},title='处理中…',dropped=null){
 let n=++serial;
 const cancel=$('#cancelUpdate'),canCancel=op==='checkUpdate'||op==='downloadUpdate';
 cancel.hidden=!canCancel;cancel.disabled=false;cancel.textContent='取消';
 cancel.onclick=canCancel?()=>{
   cancel.disabled=true;cancel.textContent='正在取消…';
   bridge.postMessage({op:'stopUpdate',n});
 }:null;
 return new Promise((resolve,reject)=>{
   let timer=setTimeout(()=>{if(!wait.open){
     $('#caption').textContent=title;$('#percent').textContent='';$('#progress').removeAttribute('value');$('#progressinfo').textContent='请稍候';wait.showModal()
   }},220);
   pending.set(n,{resolve,reject,timer});
   try{
     if(dropped)bridge.postMessageWithAdditionalObjects({op,n,data,drop:true},Array.from(dropped));
     else bridge.postMessage({op,n,data})
   }catch(e){clearTimeout(timer);pending.delete(n);reject(Error('无法接收拖入内容，请改用文件选择按钮。'))}
 })
}
bridge.addEventListener('message',({data:m})=>{
 if(m.studio){Studio.message(m);return}
 if(m.progress){
  if(!wait.open)wait.showModal();
  $('#caption').textContent=m.title;
  let r=m.total?Math.min(1,m.x/m.total):0;
  $('#percent').textContent=Math.round(r*100)+'%';
  $('#progress').value=r;
  $('#progressinfo').textContent=m.total?bytes(m.x)+' / '+bytes(m.total):'请稍候';
  if(!m.total){$('#percent').textContent='';$('#progress').removeAttribute('value')}
  return
 }
 let req=pending.get(m.n);if(!req)return;
 clearTimeout(req.timer);pending.delete(m.n);if(wait.open)wait.close();
 if(m.error)req.reject(Error(m.error));else req.resolve(m.result)
});
const dirty=b=>bridge.postMessage({op:'dirty',data:b});
function releaseVideos(box){
 if(!box)return;
 for(const v of $$('video',box)){
   observer.unobserve(v);v.pause();v.removeAttribute('src');v.load()
 }
}
function close(d){if(d){releaseVideos(d);if(d.contains($('#toast')))document.body.append($('#toast'));d.close();d.remove()}}
function modal(title,body,foot='',width=610,cls='',id=''){
 let d=document.createElement('dialog');if(id)d.id=id;
 d.style.width=width+'px';
 d.innerHTML=`<div class="modal-head row"><h2 class="ellipsis" title="${esc(title)}">${esc(title)}</h2>${ico('close','x','关闭')}</div><div class="modal-body ${cls}">${body}</div>${foot?`<div class="modal-foot line">${foot}</div>`:''}`;
 d.addEventListener('cancel',e=>{e.preventDefault();dismiss(d)});
 document.body.append(d);d.showModal();return d
}
function dismiss(d){
 if(pending.size||mediaBusy)return;
 if(d.id==='reportPreview'){close(d);call('discardReport').catch(err);return}
 if(d.id==='batch-modal'){batch=[];close(d);call('discard').catch(err);return}

 if(d.id==='editor'){if(richBusy||pending.size||mediaBusy)return;const leave=()=>{dirty(false);close(d);clearDraft();call('discard').catch(err)};if(editDirty)return confirmBox('放弃本次编辑？','本次未保存的修改会丢失，库中原件始终保留。','放弃修改',leave);return leave()}
 close(d)
}
function confirmBox(title,text,ok,fn){
 let d=modal(title,`<div class="break">${esc(text)}</div>`,`<span class="gap"></span>${B('close','','取消')}${B('yes','',ok,'primary')}`,455);
 d.querySelector('[data-a=yes]').onclick=()=>{close(d);Promise.resolve().then(fn).catch(err)}
}
function message(title,text){modal(title,`<div class="break">${esc(text)}</div>`,`<span class="gap"></span>${B('close','','知道了','primary')}`,490)}
function err(e){console.error(e);message('操作未完成',e.message||String(e))}
const copy=async s=>{if(!s)return toast('还没有填写文案');await call('copy',{text:s});toast('已复制到剪贴板')};
function setDb(data){
 if(db?.path!==data.path)MediaGroups.reset();
 if(!db||db.path!==data.path||db.assets.length!==data.assets.length)salt=Date.now().toString();
 db=data;P=Object.fromEntries((data.config||data.suggested).platforms.map(p=>[p.id,p.name]));
 works=Object.fromEntries(db.works.map(w=>[w.id,w]));
 assets=Object.fromEntries(db.assets.map(a=>[a.sha,a]));
 indexMedia();
}
const mediaUrl=rel=>db.base+'/'+rel.split('/').map(encodeURIComponent).join('/')+'?lib='+salt;
const isVid=a=>/\.(mp4|mov|m4v|mkv|avi|webm|mpg|mpeg|flv|ts|mts|m2ts|wmv|mxf|3gp)$/i.test(a?.name||'');
function photo(f,mini=false,addon=''){
 let a=assets[f?.sha],src=a&&!a.missing?mediaUrl(a.preview||a.rel):f?.token?f.src:'';
 let content=src?(isVid(a||f)?`<video muted playsinline preload="metadata" data-src="${esc(src)}#t=0.1"></video>`:`<img loading="lazy" src="${esc(src)}" alt="">`):I(a?.missing?'triangle-alert':f?.role==='视频'?'clapperboard':'image');
 return `<div class="photo ${mini?'mini':''}">${content}${addon}</div>`
}
const observer=new IntersectionObserver(entries=>{for(let e of entries)if(e.isIntersecting){let v=e.target;if(v.dataset.src){v.src=v.dataset.src;delete v.dataset.src}observer.unobserve(v)}});
function observe(){observer.disconnect();$$('video[data-src]').forEach(v=>observer.observe(v))}
document.addEventListener('error',e=>{
 let p=e.target.parentElement;
 if(p?.classList.contains('preview'))p.classList.add('fail');
 if(p?.classList.contains('photo')){e.target.remove();p.insertAdjacentHTML('afterbegin',I('file'))}
},true);
const isCover=f=>['横屏封面','竖屏封面','封面'].includes(f?.role);
const mainFile=w=>w.files.find(f=>f.role==='横屏封面')||w.files.find(isCover)||w.files.find(f=>f.role==='配图')||w.files[0];
const duties=()=>db.works.filter(w=>!w.archived).flatMap(w=>w.tasks.map(t=>({w,t})));
const metrics=w=>db.summary.filter(s=>!s.account&&s.work===w.id);
const search=placeholder=>`<label class="search">${I('search')}<input id="query" type="search" placeholder="${placeholder}" value="${esc(filters.q)}"></label>`;
const platformFilter=()=>select('p',[['','全部平台'],...Object.entries(P)]);
const active=()=>db.works.filter(w=>!w.archived);
const menu={home:['folder-open','选择素材库'],convert:['arrow-right-left','格式转换'],cover:['layers-3','封面制作'],works:['layers','作品库'],media:['images','素材库'],tasks:['calendar-clock','发布清单'],tags:['tags','标签库'],catalog:['user-round','账号与平台'],stats:['chart-no-axes-combined','立记数据'],store:['database','库与迁移']};
const newBtn=()=>'<div class="line newChoices">'+B('compose','video','新建视频','primary large','视频')+B('compose','newspaper','新建图文','large','图文')+'</div>';
const batchBtn=()=>B('batch','folder-input','批量入库','primary large');
const importBtn=()=>B('inspect','file-spreadsheet','导入 Excel','primary large');
const isTool=k=>k==='convert'||k==='cover';
const libraryName=path=>path.split(/[\\/]/).pop().replace(/^LiChuan_Library(?=$|[-_ ])/i,'本地素材库');
function welcome(){
 Studio.unmount();page='home';
 const shortcut=k=>B('nav',menu[k][0],menu[k][1],'sm studioLink',k);
 root.innerHTML=`<section class="intro"><header class="row introbar">${brand}<div class="line">${shortcut('convert')}${shortcut('cover')}${B('updates','refresh-cw','检查更新','sm studioLink')}</div></header>
 <div class="introbox"><div class="introcopy"><h1>选择素材库</h1><p>把视频、图文和封面放在一起，跟踪各平台的发布进度。</p>
 ${[['make','folder-plus','新建素材库','选择存放位置，设置账号和平台'],['open','folder-open','打开已有库','选择电脑或移动硬盘上的素材库文件夹'],['restore','folder-archive','导入整库备份','换机时直接选择备份 ZIP，无需解压']].map(([a,i,t,h],j)=>`<button class="choice ${!j?'primary':''}" data-a="${a}">${I(i)}<div><b>${t}</b><small>${h}</small></div>${I('arrow-right')}</button>`).join('')}</div>
 <div class="intropic"><img src="folder.svg" alt=""></div></div>
 <div class="introfoot">${I('shield-check')}入库时复制素材，保留原文件</div></section>`
}
function nav(target=page){
 if(isTool(target)&&target===page&&Studio.current===target)return;
 MediaGroups.leave();
 page=target;curpage=1;filters={q:'',p:'',kind:'',state:'',tab:'work',group:'',linked:'',metric:'浏览量',sort:'latest'};selected.clear();draw()
}
let sidebarDay='',sidebarData=null;
function taskReminder(){
 const b=$('aside [data-v=tasks]');if(!b||!db?.config)return;
 sidebarDay=today();let due=0,late=0;
 for(const {t} of duties()){
   if(t.done||!t.when)continue;
   const d=t.when.slice(0,10);if(d===sidebarDay)due++;else if(d<sidebarDay)late++
 }
 const n=due+late;
 b.querySelector('.navnum')?.remove();b.removeAttribute('title');
 if(n){
    b.title=[due?'今日待发 '+due+' 项':'',late?'已逾期 '+late+' 项':''].filter(Boolean).join('，');
    b.insertAdjacentHTML('beforeend',`<span class="navnum alert ${late?'late':''}" aria-label="${b.title}">${n>99?'99+':n}</span>`)
 }
}
function checkTaskDate(){
 if(sidebarDay!==today()&&db?.config&&$('aside')){
    taskReminder();if(page==='tasks'&&$('#content'))list()
 }
}
window.addEventListener('focus',checkTaskDate);
setInterval(checkTaskDate,60000);
function shell(){
 let side=$('.shell>aside',root);
 if(!side){
   root.innerHTML='<div class="shell"><aside aria-label="主导航"></aside><section class="workspace"></section></div>';
   side=$('.shell>aside',root);sidebarData=undefined
 }
 if(sidebarData!==db){
   const item=k=>`<button data-a="nav" data-v="${k}">${I(menu[k][0])}${menu[k][1]}</button>`;
   const section=(label,items)=>`<div class="navlabel">${label}</div>${items.map(item).join('')}`;
   const content=db?.config?section('内容管理',['works','media','tasks','tags']):item('home');
   let bottom='';
   if(db?.config){
     bottom=`<hr>${section('数据与存储',['stats','catalog','store'])}<div class="gap"></div>
     <div class="disk" title="${esc(db.path)}"><div class="line">${I('hard-drive')}<b class="ellipsis">${esc(libraryName(db.path))}</b></div><small>可用空间 ${bytes(db.free)}</small></div>`
   }
   const offset=side.scrollTop;
   side.innerHTML=brand+content+'<hr>'+section('创作工具',['convert','cover'])+bottom;
   side.scrollTop=offset;sidebarData=db;taskReminder()
 }
 for(const b of $$('[data-a=nav]',side)){
    const on=b.dataset.v===page;
    b.classList.toggle('selected',on);
    if(on)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')
 }
 checkTaskDate();
 return $('.workspace',root)
}
function draw(keep=false){
 const tool=isTool(page);
 if(!db&&!tool)return welcome();
 if(db&&!db.config){Studio.unmount();return startConfig()}
 if(keep&&tool&&Studio.current===page){shell();return}
 const scroll=keep?$('main')?.scrollTop:0;
 Studio.unmount();observer.disconnect();
 const space=shell();releaseVideos(space);
 if(tool){
    space.innerHTML='<main id="studioArea" aria-label="'+menu[page][1]+'"></main>';
    return Studio.mount(page,$('#studioArea'))
 }
 const w=page==='works'?active():[],stats=page==='stats'?db.summary.filter(s=>!s.account):[];
 const head={
  works:[`${w.length} 条作品　·　${w.filter(x=>x.kind==='视频').length} 条视频　·　${w.filter(x=>x.kind==='图文').length} 篇图文`,newBtn()],
  media:['<span id="groupTrail"></span>','<div class="line">'+B('folder','folder-open','库目录')+batchBtn()+'</div>'],
  tasks:['',newBtn()],
  stats:[`${stats.length} 条平台作品　·　${db.summary.length-stats.length} 个账号　·　${fmt(db.snapshots)} 次采集`,importBtn()],
  catalog:[`${db.config.accounts.length} 个账号　·　${db.config.platforms.filter(p=>p.enabled).length} 个已启用平台`,B('editIndex','settings-2','编辑索引','primary large')],
  tags:[db.tagList.length?'共 '+db.tagList.length+' 个标签　·　点击复制':'',B('newTags','plus','添加标签','primary large')],
  store:['','<div class="line">'+B('updates','refresh-cw','检查更新')+B('folder','folder-open','打开库目录')+'</div>']
 }[page];
 const body='<main><div id="tools"></div><div id="content"></div></main>';
 space.innerHTML=`<div class="pagehead row"><div><h1>${menu[page][1]}</h1>${head[0]?'<p>'+head[0]+'</p>':''}</div>${head[1]}</div>`+(page==='media'?MediaGroups.layout(body):body);
 tools();list();$('main').scrollTop=scroll||0
}
async function refresh(){setDb(await call('state'));draw(true)}
function tools(){
 if(page==='media')MediaGroups.paint();
 let t='';
 if(page==='works')t=tabs('kind',[['','全部'],['视频','视频'],['图文','图文'],['归档','已归档']])+'<span class="gap"></span>'+search('搜索标题、文案、标签')+platformFilter()+select('state',[['','全部状态'],['waiting','待发布'],['done','全部已发'],['none','未安排'],['cover','缺封面']])+`<div class="modes">${B('view','layout-grid','',view==='grid'?'active':'','grid','卡片视图')}${B('view','list','',view==='list'?'active':'','list','列表视图')}</div>`;
 if(page==='media')t=mediaTools();
 if(page==='tasks')t=tabs('state',[['','全部'],['todo','待发布'],['today','今日待发'],['overdue','已逾期'],['done','已发布']])+'<span class="gap"></span>'+search('搜索作品或账号')+platformFilter();
 if(page==='stats'&&db.summary.length)t=statsTools();
 if(page==='tags')t=tabs('kind',[['','全部标签'],['pin','已置顶'],['free','未使用']])+'<span class="gap"></span>'+search('搜索标签');
 if(page==='catalog')t=accountTools();
 const byTag=page==='works'&&filters.onlyTag;
 if(byTag)t+=`<div class="tagApplied">${B('clearTag','x','#'+byTag,'sm','','取消标签筛选')}<small>精确筛选标签，全部结果含已归档作品。</small></div>`;
 $('#tools').innerHTML=t?`<div class="tools">${t}</div>`:''
}
function paginate(arr,render,n=60){
 let pages=Math.ceil(arr.length/n)||1;
 curpage=Math.min(curpage,pages);
 return render(arr.slice((curpage-1)*n,curpage*n))+(pages>1?`<div class="pager">${B('pager','chevron-left','上一页','','-1','',curpage<=1?'disabled':'')}<span class="sub">${curpage} / ${pages}</span>${B('pager','chevron-right','下一页','','1','',curpage>=pages?'disabled':'')}</div>`:'')
}
function list(){
 releaseVideos($('#content'));
 $('#content').innerHTML=({works:workList,media:mediaList,tasks:taskList,store:storage,stats:reports,catalog:catalogView,tags:tagView})[page]();
 if(page==='media')updateSelection();
 observe()
}
const none=()=>empty('search','没有符合条件的内容','可以更换关键词或清除筛选。',B('nav','rotate-ccw','清除筛选','',page));
function workStatus(w){
 let n=w.tasks.length,done=w.tasks.filter(t=>t.done).length;
 return !n?pill('未安排'):done===n?pill('全部已发','green','check-check'):pill('已发 '+done+' / '+n,'orange')
}
function workList(){
 if(!db.works.length)return empty('folderArt','添加你的第一条作品', '添加视频或图文，再选择发布平台。',newBtn());
 let {q,p,kind,state}=filters;
 let items=db.works.filter(w=>(!filters.onlyTag||tokens(w.tags).some(tag=>tagKey(tag)===tagKey(filters.onlyTag)))&&
   (kind==='归档'?w.archived:(filters.onlyTag||!w.archived)&&(!kind||w.kind===kind))&&(!p||w.tasks.some(t=>t.p===p))&&
   (!state||({none:!w.tasks.length,waiting:w.tasks.some(t=>!t.done&&(!p||p===t.p)),done:w.tasks.length&&w.tasks.every(t=>t.done),cover:!w.files.some(isCover)}[state]))&&
   match(q,w.title,w.body,w.tags,w.notes,...w.files.map(f=>f.name),...w.tasks.map(t=>[P[t.p],t.account,t.title,t.body].join(' '))));
 if(!items.length)return none();
 const row=w=>{
   let ms=metrics(w),views=total(ms,'浏览量'),missing=w.files.some(f=>assets[f.sha]?.missing);
   let ps=[...new Set(w.tasks.map(t=>t.p))],stack=`<div class="stack">${ps.slice(0,6).map(mark).join('')}</div>${ps.length>6?'<small>+'+(ps.length-6)+'</small>':''}`;
   let small=`<div class="ellipsis sub">${esc(w.tags||w.updated.slice(0,10))}　·　${w.files.length} 份素材${views!=null?'　·　'+fmt(views)+' 浏览':''}</div>`;
   let status=missing?pill('原件缺失','red'):w.archived?pill('已归档'):workStatus(w);
   if(view==='list')return `<tr class="click" data-a="detail" data-v="${w.id}"><td><div class="line">${photo(mainFile(w),true)}<div class="sname"><b class="ellipsis">${esc(w.title)}</b>${small}</div></div></td><td>${w.kind}</td><td>${stack}</td><td>${status}</td><td>${ico('edit','pencil','编辑',w.id)}</td></tr>`;
   let add=`<span class="type">${I(w.kind==='视频'?'video':'images')}${w.kind}</span>`;
   if(!w.files.length)add+='<span class="type num">仅文案</span>';
   return `<article class="card" data-a="detail" data-v="${w.id}" tabindex="0" role="button" title="${esc(w.title)}">${photo(mainFile(w),false,add)}<div class="cardinfo"><h3 class="ellipsis">${esc(w.title)}</h3>${small}</div><div class="line cardfoot">${stack}<span class="gap"></span>${status}${ico('edit','pencil','编辑作品',w.id)}</div><div class="quick line">${quickCopy(w)}</div></article>`;
 };
 return paginate(items,arr=>view==='grid'?'<div class="shelf">'+arr.map(row).join('')+'</div>':table(['作品','类型','平台','发布进度','编辑'],arr.map(row)))
}
function assetRoles(a){return a.roles||[]}
function mediaCard(a,pick=false,isPicked=false){
 let roles=assetRoles(a);
 return `<div class="card ${isPicked?'on':''}" role="button" tabindex="0" data-a="${pick?'chooseExisting':'preview'}" data-v="${a.sha}" title="${esc(a.name)}">${photo(a,false,`<span class="type">${isVid(a)?'视频':roles.join(' / ')||a.role||'图片'}</span>${pick?`<span class="pickDot">${isPicked?I('check'):''}</span>`:''}`)}<div class="cardinfo"><h3 class="ellipsis">${esc(a.name)}</h3><div class="row"><small>${a.missing?'原件缺失':bytes(a.size)}　${!roles.length?'未引用':''}</small>${!pick?ico('folder','folder-open','定位文件',a.sha):''}</div></div></div>`
}
function mediaList(){return managedGrid()}
function taskStatus(t,w){
 const day=t.when?.slice(0,10),now=today();
 const [label,color,icon]=t.done?['已发布','green','check']:
   !day?['未排期','','circle']:day===now?['今天发布','orange','clock-3']:
   day<now?['已逾期','red','triangle-alert']:['待发布','blue','clock-3'];
 if(!w)return pill(label,color,t.done?icon:'');
 const hint=t.done?'点击改为未发布':'点击标记为已发布';
 return B('toggle',icon,label,'pill taskToggle '+color,w.id+':'+t.uid,
   label+' · '+hint,`aria-pressed="${t.done}" data-done="${t.done}"`)
}
let lastChange=0,lastToggle='';
async function toggleTask(v,b){
 const [id,tid]=v.split(':'),desired=b.dataset.done!=='true';
 if(!b.isConnected||performance.now()<lastChange&&(v===lastToggle||page==='tasks'&&!$('#detail')))return;
 b.disabled=true;
 try{
   const result=await call('change',{id,tid,desired});
   Object.assign(works[id],result.work);
   for(const h of result.cleared)assets[h].planned=false;
   indexMedia();taskReminder();list();
   if($('#detail'))detail(id);
   toast(desired?'已标记为已发布':'已改为未发布');
   lastToggle=v;lastChange=performance.now()+340
 }finally{b.disabled=false}
}
function taskList(){
 let all=duties(),c=today(),day=t=>t.when?.slice(0,10),late=t=>!t.done&&t.when&&day(t)<c;
 if(!all.length)return empty('calendar-clock','还没有发布任务','新建作品并选择发布平台后，任务会显示在这里。',B('nav','layers','去作品库','primary','works'));
 let rows=all.filter(({w,t})=>(!filters.p||t.p===filters.p)&&(!filters.state||({todo:!t.done,today:!t.done&&day(t)===c,overdue:late(t),done:t.done}[filters.state]))&&match(filters.q,w.title,t.title,t.account,P[t.p]));
 rows.sort((a,b)=>a.t.done-b.t.done||(a.t.done?-1:1)*(a.t.when||'9999').localeCompare(b.t.when||'9999'));
 let count=test=>all.filter(({t})=>test(t)).length;
 return `<div class="four mb">${stat('clock-3','待发布',count(t=>!t.done))}${stat('calendar-days','今日待发',count(t=>!t.done&&day(t)===c))}${stat('triangle-alert','已逾期',count(late))}${stat('circle-check','已发布',count(t=>t.done))}</div>`+(rows.length?paginate(rows,part=>table(['作品','平台 / 账号','发布时间','状态','操作'],part.map(({w,t})=>`<tr><td><div class="sname"><button data-a="detail" data-v="${w.id}" class="link" style="max-width:100%"><span class="ellipsis">${esc(t.title||w.title)}</span></button><div class="line taskCopies">${B('copyField','copy','标题','link sm',w.id+':'+t.uid+':title','复制本平台标题')}${B('copyField','hash','标签','link sm',w.id+':'+t.uid+':tags','复制标签')}${w.kind==='视频'?B('copyField','','标题＋标签','link sm',w.id+':'+t.uid+':combined','复制本平台标题与标签'):B('richCopy','','公众号排版','link sm',w.id)}</div></div></td><td>${plat(t.p)}<div class="sub ellipsis" style="max-width:120px">${esc(t.account)}</div></td><td class="nowrap">${date(t.when)}</td><td>${taskStatus(t,w)}</td><td><div class="line">${ico('pack','folder-down','导出本平台文件',w.id+':'+t.uid)}${ico('edit','pencil','编辑排期',w.id+':'+t.uid)}</div></td></tr>`))):none())
}
function storage(){
 let used=db.assets.reduce((n,a)=>n+a.size,0),missing=db.assets.filter(a=>a.missing);
 return `<div class="panel pad hero mb"><div class="line">${tile('hard-drive')}<div class="gap"><small>当前素材库</small><h2 class="break">${esc(db.path)}</h2><p>${db.assets.length} 份原件，共 ${bytes(used)}　·　${db.groups.length} 个分组　·　${db.works.length} 条作品　·　${fmt(db.snapshots)} 次采集</p></div>${B('verify','shield-check','完整性检查','primary')}</div></div>
 ${missing.length?`<div class="note warn mb">${missing.length} 份原件缺失，请检查磁盘或使用备份。${esc(missing.slice(0,3).map(a=>a.name).join('、'))}</div>`:''}
 <div class="three mb">${[['export','folder-up','导出整库','打包原件、分组、作品、账号、标签和发布记录。','导出完整备份'],['restore','folder-down','导入整库','直接选择备份 ZIP，恢复到新目录。','导入 ZIP 备份'],['open','folder-open','打开已有库','选择已有的立传或帧库文件夹。','选择库文件夹']].map(([a,i,t,d,l],j)=>`<div class="panel pad libcard">${tile(i)}<h3>${t}</h3><p>${d}</p>${B(a,'',l,j?'':'primary')}</div>`).join('')}</div>
 <div class="row panel pad mb"><div><h3>创建一个独立的空库</h3><p class="sub mt8">可以为另一个项目单独建库。原有素材库会保留在原处。</p></div>${B('make','folder-plus','新建素材库')}</div>
 ${legacyNotice()}
 <div class="note">备份文件未加密，请妥善保管。手动迁移前请关闭立传，完整复制素材库文件夹。</div>`
}
Object.assign(A,{
 close:(v,b,d)=>dismiss(d),nav:v=>nav(v),tab:(v,b)=>{filters[b.dataset.field]=v;curpage=1;tools();list()},
 view:v=>{view=v;tools();list()},pager:v=>{curpage+=Number(v);list();$('main').scrollTop=0},
 folder:sha=>call('folder',{sha}),verify:async()=>{let failed=await call('verify',{},'检查素材与数据库');await refresh();message(failed.length?'发现 '+failed.length+' 个问题':'完整性检查通过',failed.length?failed.join('\n'):`已核对 ${db.assets.length} 份原件、${db.groups.length} 个分组、作品引用和数据库完整性。`)},
 export:async()=>{let path=await call('export',{},'选择备份位置');if(path)message('整库备份已保存并校验',path+'\n\n在新电脑安装立传，点「导入整库备份」，直接选择这个 ZIP，无需解压。\n\n备份未加密。库外的封面工程和转换结果请另行复制。')},
 pack:async v=>{let [id,tid]=v.split(':');let path=await call('pack',{id,tid},'选择作品导出位置');if(path)message('已整理到独立文件夹',path)},
 toggle:toggleTask,
});
for(const key of ['make','open','restore'])A[key]=async()=>{
 let data=await call(key,{},'选择素材库位置');
 if(data){setDb(data);nav('works');if(key==='restore'&&db.config)message('已恢复并打开新库',`${db.works.length} 条作品，${db.assets.length} 份原件，${db.groups.length} 个分组，${fmt(db.snapshots)} 次采集。\n\n${db.path}`)}
};
