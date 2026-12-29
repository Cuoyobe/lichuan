'use strict';
let draft=null,editDirty=false,existing=new Map(),pickerRole='',pickerBucket='',pickerPage=1,swap=null,baseDone=[];
function clearDraft(){
 draft=null;savedRange=null;swap=null;existing.clear();baseDone=[];resetHistory()
}
const fkey=f=>f.sha||f.token;
const chg=()=>{if(!editDirty){editDirty=true;dirty(true)}};
const canOrient=()=>draft.kind==='视频';
function stripPending(f){return f.token?{name:f.name,token:f.token,role:f.role}:{name:f.name,sha:f.sha,role:f.role}}
const asTags=w=>tagString(w.tags);
const combined=(w,t)=>{let title=t?.title||w.title||'';let labels=asTags(w);return title+(title&&labels?' ':'')+labels};
function quickCopy(w){
 return B('copyField','copy','标题','link sm',w.id+'::title')+B('copyField','hash','标签','link sm',w.id+'::tags')+(w.kind==='视频'?
  B('copyField','','标题＋标签','link sm',w.id+'::combined'):
  B('richCopy','book-open-text','公众号排版','link sm',w.id))
}

function titleBlock(w){
 const name=w.kind==='视频'?'视频标题':'文章标题';
 return `<div class="titleField"><div class="row"><h4>${name} <em>*</em></h4>${B('flushCopy','copy','复制标题','link sm','title')}</div>
 <input aria-label="${name}" data-key="title" id="ed-title" maxlength="2000" placeholder="输入${name}" value="${esc(w.title)}"></div>`
}
function editor(kind='视频',id='',tid='',initial=null){
 if($('#detail'))close($('#detail'));
 if($('#editor'))return;
 let a=mainAccount();
 draft=id?structuredClone(works[id]):{id:'',kind,title:'',tags:'',when:localMinute(),accountId:a.id,body:'',files:[],tasks:[],theme:'jade',doc:[],notes:'',archived:false};
 const w=draft;
 if(!w.doc)w.doc=lettersToDoc(w.body);
 editDirty=!!initial;showAllTags=false;swap=null;richBusy=false;
 if(initial)seedMedia(w,Array.isArray(initial)?initial:[initial]);
 baseDone=w.tasks.filter(t=>t.done).map(t=>t.uid);
 dirty(editDirty);scheduleStart(tid);
 let video=w.kind==='视频';
 const groupInput=MediaGroups.targetSelect('ed-group',MediaGroups.current());
 const groupField=groupInput?`<label class="line wrap" id="edGroupField" hidden>本次导入的素材${groupInput}</label>`:'';
 let source=`<div class="column composeFiles"><section class="panel pad"><div class="row"><h3>${video?'视频与封面':'图文封面'}</h3>${B('reuse','layers','从库中选','link sm',video?'视频':'封面')}</div><div id="ed-files"></div>${groupField}</section>${!video?`<section class="panel pad column form">${editTags()}</section>`:''}</div>`;
 let details=video?`<section class="panel pad column composeMeta form">${titleBlock(w)}${editTags()}
 <div class="field"><div class="row"><h4>发布文案 <small>选填</small></h4><div class="line tight">${B('text','file-text','读取文本','link sm')}${B('flushCopy','copy','复制文案','link sm','body')}</div></div>
 <textarea id="ed-body" rows="3" data-key="body" maxlength="1000000" placeholder="可填写简介或说明，标题和标签单独保存">${esc(w.body)}</textarea></div>
 <label class="field">其他备注 <small>仅供自己查看，不会写进发布文案</small>
 <textarea id="notes" data-key="notes" rows="2" maxlength="100000" placeholder="例如，剪辑版本、版权说明、需要补充的素材">${esc(w.notes)}</textarea></label></section>`:
 `<section class="panel pad articlePanel">${titleBlock(w)}<div class="mt">${richTools()}</div></section>`;
 let body=`<div class="composeGrid ${video?'videoGrid':'articleGrid'}">${video?source+details:details+source}</div><section id="schedule" class="panel pad mt"></section>`;
 const d=modal((w.id?'编辑':'新建')+w.kind,body,`<span class="sub gap">${I('shield-check')} 保存时复制入库，可先保存草稿</span>${B('toPlan','calendar-clock','发布平台','basic')}${B('close','','取消')}${B('save','check',w.id?'保存修改':'保存'+w.kind,'primary large')}`,video?1120:1210,'panelgroup','editor');
 d.addEventListener('input',e=>{
  let el=e.target;
  if(el.dataset.key){w[el.dataset.key]=el.value;chg()}
  if(el.dataset.task)updateTask(el)
 });
 d.addEventListener('change',e=>{
  const el=e.target;
  if(el.dataset.frole!=null){
    let f=draft.files[+el.dataset.frole];
    if(draft.kind==='图文'&&el.value==='封面'&&!isCover(f))removeDocMedia(fkey(f));
    f.role=el.value;syncFiles()
  }
 });
 d.addEventListener('mousedown',e=>{if(e.target.closest('.tagEditor button'))e.preventDefault()});
 fileList();bindTagInput();schedule();
 if(!video)bindArticle();
 if(tid){$('[data-uid="'+tid+'"]',d)?.scrollIntoView({block:'nearest'})}
 else $('#ed-title').focus();
}
function videoSlot(role,sub){
 let f=draft.files.find(a=>a.role===role),idx=f?draft.files.indexOf(f):-1;
 let content=f?
 `<div class="assetSlot hasFile" role="button" tabindex="0" data-a="lookFile" data-v="${idx}" title="预览 · ${esc(f.name)}">${photo(f)}<div class="slotTitle">${I(role==='视频'?'circle-play':'image')}${role}</div>
 <div class="slotBottom"><span class="ellipsis">${esc(f.name)}</span></div></div>`:
 `<button type="button" class="assetSlot addSlot" data-a="addFiles" data-v="${role}"><span class="assetIcon">${I(role==='视频'?'video':role==='竖屏封面'?'rectangle-vertical':role==='封面'?'image-plus':'rectangle-horizontal')}</span><b>${role==='视频'?'选择视频':role==='封面'?'选择封面图':role}</b><small>${esc(sub)}</small></button>`;
 return `<div class="slotWrap">${content}<div class="row tiny slotBtns">
 ${f?B('addFiles','plus','添加','link sm',role,'保留现有版本并添加'):B('reuse','images','从库中选','link sm',role)}
 ${f?B('swapFile','refresh-cw','替换','basic sm',idx):''}
 ${f?ico('removeFile','x','移除此项',idx):''}</div></div>`
}
function attachment(f,i){
 let all=canOrient()?['横屏封面','竖屏封面','封面','配图','界面素材']:['配图','界面素材','封面'];
 let use=canOrient()||f.role==='视频'||f.role==='封面'?'':ico('inlineAgain','image-plus','在光标位置插入图片',i);
 return `<div class="line fileline"><button class="thumbBtn" data-a="lookFile" data-v="${i}" title="预览">${photo(f,true)}</button><div class="gap"><b class="ellipsis" title="${esc(f.name)}">${esc(f.name)}</b><small>${bytes(assets[f.sha]?.size||f.size)} · ${f.sha?'库内':'待入库'}</small></div>
 ${f.role==='视频'?pill('视频'):`<select data-frole="${i}" aria-label="素材角色">${options(all.map(r=>[r,r]),f.role)}</select>`}
 ${use}${ico('move','arrow-up','前移',i+':-1',i===0?'disabled':'')}${ico('move','arrow-down','后移',i+':1',i===draft.files.length-1?'disabled':'')}${ico('removeFile','x','移出作品',i)}</div>`
}
function fileList(){
 let w=draft,video=canOrient();
 if($('#edGroupField'))$('#edGroupField').hidden=!w.files.some(f=>f.token);
 let slots=video?videoSlot('视频','本机文件 · 支持多版本')+`<div class="coverSlots">${videoSlot('横屏封面','横版图片')}${videoSlot('竖屏封面','竖版图片')}</div>`:videoSlot('封面','封面图在正文外单独保存');
 let all=w.files,att=all.map((f,i)=>[f,i]).filter(([f])=>video||f!==w.files.find(t=>t.role==='封面'));
 let tail=video?`<div class="row mt8"><small>同类第一份为默认版本</small>${B('reuse','layers','选择其他版本','link sm','视频')}</div>`:
 `<div class="row mt8"><h4>配图与 UI 素材 <small>选填</small></h4><div class="line tiny">${ico('addFiles','image-plus','插入配图','配图')}${ico('reuse','layers','从库中选择配图','配图')}</div></div>`;
 $('#ed-files').innerHTML=`<div class="slotBox ${video?'':'coverOnly'}">${slots}</div>${tail}
 ${att.length?`${video?'<details class="versionBox" '+(new Set(all.map(f=>f.role)).size<all.length||all.some(f=>['配图','封面','界面素材'].includes(f.role))?'open':'')+'><summary>管理版本与顺序 · '+all.length+' 份素材</summary>':''}<div class="filelist mt8">${att.map(([f,i])=>attachment(f,i)).join('')}</div>${video?'</details>':''}`:video?'':`<div class="note mt8">图片跟随正文中的位置一起复制。配图可选，纯文字文章也能保存。</div>`}
 ${video&&w.files.some(f=>f.role==='封面')?'<div class="note mt8">旧版通用封面会保留，可在上方列表指定为横屏或竖屏。</div>':''}
 ${video?'':'<small>在正文中点图片可以调整宽度或单独复制。</small>'}`;
 observe()
}
function syncFiles(){fileList();schedule();chg()}
function appendFiles(arr){
 if(!arr?.length)return;
 let isArticle=!canOrient(),toInsert=[];
 for(let item of arr){
  let f=draft.files.find(f=>item.sha&&f.sha===item.sha&&f.role===item.role);
  if(f&&swap==null){if(isArticle&&!isCover(f))toInsert.push(f);continue}
  if(swap!=null){
   let old=draft.files[swap];
   for(let t of draft.tasks)for(let k of ['video','cover'])if(t[k]===fkey(old))t[k]=fkey(item);
   draft.files[swap]=item;swap=null
  }else draft.files.push(item);
  if(isArticle&&!isCover(item)&&item.role!=='视频')toInsert.push(item)
 }
 if(!draft.title&&!isArticle&&arr[0].role==='视频'){
   draft.title=arr[0].name.replace(/\.[^.]*$/,'');$('#ed-title').value=draft.title
 }
 if(toInsert.length)insertMedia(toInsert);
 syncFiles();
 const keys=new Set(arr.map(fkey));
 for(let e of $$('#ed-files [data-a="lookFile"]'))if(keys.has(fkey(draft.files[+e.dataset.v])))popIn(e.closest('.assetSlot,.fileline')||e);
}
async function chooseFiles(role,idx=null){
 if(richBusy)return;saveCaret();swap=idx;
 try{let result=await call('choose',{role,single:idx!=null},'选择'+role);appendFiles(result)}
 finally{swap=null}
}
function removeFile(index){
 let f=draft.files[index];
 if(!canOrient()&&!isCover(f)&&!draft.files.some(x=>x!==f&&!isCover(x)&&fkey(x)===fkey(f)))removeDocMedia(fkey(f));
 draft.files.splice(index,1);
 for(let t of draft.tasks)for(let key of ['video','cover'])if(t[key]===fkey(f)&&!draft.files.some(x=>fkey(x)===t[key]))t[key]='';
 syncFiles()
}
function picker(){
 releaseVideos($('#existing-list'));
 let scope=$('#existing-group')?.value||'',q=$('#existing-q').value,arr=db.assets.filter(a=>!a.trashedAt&&!a.missing&&(!pickerBucket||a.bucket===pickerBucket)&&MediaGroups.matches(a,scope)&&match(q,a.name,a.rel)&&isVid(a)===(pickerRole==='视频')).reverse(),pages=Math.ceil(arr.length/36);
 pickerPage=Math.min(pickerPage,pages||1);
 $('#existing-list').innerHTML=arr.length?`<div class="mediaGrid">${arr.slice((pickerPage-1)*36,pickerPage*36).map(a=>mediaCard(a,true,existing.has(a.sha))).join('')}</div>${pages>1?`<div class="pager">${B('pickpage','chevron-left','上页','','-1','',pickerPage===1?'disabled':'')}${pickerPage}/${pages}${B('pickpage','chevron-right','下页','','1','',pickerPage===pages?'disabled':'')}</div>`:''}`:empty('images','没有可选的'+pickerRole,'可更换类型或直接添加本机文件。');
 $('#existing-count').textContent='已选 '+existing.size+' 份';
 observe()
}
function player(a){
 if(!a||a.missing)return '<div class="preview"><span class="blank">暂无可预览的文件</span></div>';
 let src=esc(a.token?a.src:mediaUrl(a.rel));
 return `<div class="preview">${isVid(a)?`<video playsinline controls preload="metadata" src="${src}"></video>`:`<img src="${src}" alt="">`}<span class="failure">当前系统无法预览此格式，请定位原件后打开。</span></div>`
}
function preview(a,pendingFile=false){
 let refs=!pendingFile?db.works.filter(w=>w.files.some(f=>f.sha===a.sha)):[];
 const imageCopy=!isVid(a)?B('copyImage','copy','复制图片','',fkey(a)):'';
 let choices=isVid(a)?B('newFrom','video','新建视频','primary',a.sha+':视频'):B('newFrom','newspaper','用于图文','primary',a.sha+':图文')+B('newFrom','image','用于视频封面','',a.sha+':视频');
 modal(a.name,player(a)+(pendingFile?'':mediaPathInfo(a)+MediaGroups.previewLinks(a))+`<div class="row mt"><small>原件大小　${bytes(a.size)}</small><small>${pendingFile?'作品素材':refs.length+' 条关联作品'}</small></div><div class="line wrap mt8">${refs.map(w=>B('fromPreview','',w.title.slice(0,36),'sm',w.id)).join('')}</div>`,`${a.sha?B('folder','folder-open','定位原件','',a.sha):''}${!pendingFile&&!a.missing?B('renameAsset','pencil','重命名','',a.sha):''}${imageCopy}<span class="gap"></span>${pendingFile?B('close','','完成','primary'):choices}`,820,'','asset')
}
function chosenFiles(w,t){
 let files=w.files;
 let v=files.find(x=>x.role==='视频'&&(!t.video||x.sha===t.video));
 let covers=files.filter(isCover);
 if(t.cover)covers=covers.filter(x=>x.sha===t.cover);
 let mode=t.coverMode||channel(t.p)?.cover;
 if(covers.length&&!t.cover&&mode!=='all'){
    let role=w.kind==='图文'?'封面':mode==='tall'?'竖屏封面':'横屏封面';
    covers=[covers.find(x=>x.role===role)||covers[0]]
 }
 if(w.kind==='图文')covers=covers.slice(0,1);
 return [...(v?[v]:[]),...covers]
}
function taskCard(w,t,ms){
 let task=w.id+':'+t.uid,linked=ms.filter(s=>s.p===t.p&&((t.remote&&s.remote===t.remote)||w.tasks.filter(x=>x.p===t.p).length===1));
 return `<div class="taskcard"><div class="row"><div class="line">${plat(t.p)}<span class="sub ellipsis" title="${esc(t.account)}">${esc(t.account)}</span></div>${taskStatus(t,w)}</div>
 <div class="sub mt8">${I('calendar-clock')}　${esc(date(t.when))}${linked.length&&total(linked,'浏览量')!=null?'　·　'+fmt(total(linked,'浏览量'))+' 浏览':''}</div>
 ${t.title?`<h4 class="break mt8">${esc(t.title)}</h4>`:''}${t.body?`<div class="bodytext mt8">${esc(t.body)}</div>`:''}
 <div class="chips mt8">${chosenFiles(w,t).map(f=>B('folder','folder-open',f.role,'sm',f.sha,f.name)).join('')}${t.url?B('copyField','link-2','复制链接','sm',task+':url'):''}${taskHome(t)?B('copyHome','link','主页','sm',taskHome(t),'复制主页链接'):''}</div>
 <div class="line wrap mt8 tight">${B('copyField','copy','标题','link sm',task+':title')}${B('copyField','hash','标签','link sm',task+':tags')}${w.kind==='视频'?B('copyField','','标题＋标签','link sm',task+':combined'):B('richCopy','newspaper','公众号排版','link sm',w.id)}${B('copyField','','文案','link sm',task+':body')}</div>
 <div class="row mt8">${B('pack','folder-down','导出文件','sm',task,'按本平台设置导出')}<span class="gap"></span>${ico('edit','settings-2','编辑此平台',task)}</div></div>`
}
function detail(wid,index=null){
 const w=works[wid],ms=metrics(w),first=w.files.findIndex(f=>f.role==='视频'),video=w.kind==='视频';
 if(index==null)index=first<0?0:first;
 const f=w.files[index],a=assets[f?.sha],old=$('#detail'),scroll=old?$('.modal-body',old).scrollTop:0;
 if(old)close(old);
 const tasks=w.tasks.map(t=>taskCard(w,t,ms)).join('');
 let contentMedia=video||w.files.length?`${video?player(a):''}
 ${video&&f?`<div class="line mt8">${pill(f.role)}<small class="gap ellipsis" title="${esc(f.name)}">${esc(f.name)}</small>${B('folder','folder-open','定位原件','link sm',f.sha)}</div>`:''}
 <div class="thumbline">${w.files.map((file,n)=>`<button data-a="${video?'viewfile':'preview'}" title="${esc(file.role+' · '+file.name)}" data-v="${video?w.id+':'+n:file.sha}" class="${video&&n===index?'active':''}">${photo(file,true)}</button>`).join('')}</div>`:'';
 const content=`<div class="detailColumns"><section><div class="row mb wrap"><div class="line">${pill(w.kind,'green')}<strong>发布内容</strong></div><div class="line tight">${quickCopy(w)}</div></div>
 ${contentMedia}
 ${w.tags?`<div class="break hashtagText">${esc(w.tags)}</div>`:''}
 <div class="row mt"><h3>${video?'发布文案':'文章正文'}</h3><div>${video?'':B('readArticle','smartphone','预览','link sm',w.id)}${B('copyField','copy',video?'复制文案':'复制纯文字','link sm',wid+'::body')}</div></div>
 ${video?`<div class="bodytext mt8">${esc(w.body||'暂无文案')}</div>`:`<div class="paper detailPaper mt8" style="--accent:${accents[w.theme]}">${displayDoc(w.doc,w.files)}</div>`}
 ${w.notes?`<div class="note mt break">${I('lock-keyhole')} 个人备注　${esc(w.notes)}</div>`:''}
 </section><section><div class="row"><h3>发布安排 · ${w.tasks.length}</h3>${workStatus(w)}</div>${tasks||'<p class="note mt">编辑作品并选择平台，即可添加发布任务。</p>'}
 <div class="row mt"><h3>立记数据</h3>${B('statsOf','arrow-up-right','查看数据','link')}</div>
 ${ms.length?`<div class="two mt8">${stat('eye','作品浏览量',fmt(total(ms,'浏览量')))}${stat('chart-column','累计点赞',fmt(total(ms,'点赞')))}</div>`:'<div class="note mt8">导入报表后，可使用作品 ID 匹配，或在立记数据页手动关联。</div>'}</section></div>`;
 let d=modal(w.title,content,`${B('archive',w.archived?'archive-restore':'archive',w.archived?'恢复作品':'归档','basic',wid)}<span class="gap"></span>${B('pack','folder-down','导出作品','',wid)}${B('edit','pencil','编辑作品','primary',wid)}`,1140,'','detail');d.dataset.work=wid;
 $('.modal-body',d).scrollTop=scroll;observe()
}
function copyPart(w,key,t){
 const text=key==='combined'?combined(w,t):key==='tags'?asTags(w):t?.[key]||w[key];
 if(!text)return toast(key==='tags'?'请先添加标签':key==='title'?'请先填写标题':'内容为空');
 return copy(text)
}
async function saveEditor(skipRemoval=false){
 if(richBusy||pending.size||mediaBusy)return;
 if(!draft.title.trim()){$('#ed-title').focus();return toast('请先填写标题')}
 flushTags();if(!canOrient())pullDoc();
 let seen=new Set();
 for(let t of draft.tasks){
  const k=t.p+'|'+(t.accountId||t.account)+'|'+t.when+'|'+t.remote+'|'+t.url;
  if(seen.has(k))return message('请核对账号和时间',P[t.p]+' 的同一账号和时间有重复任务。请展开单独设置，选择不同账号或改为独立时间。');
  seen.add(k)
 }
 if(!skipRemoval&&baseDone.some(id=>!draft.tasks.some(t=>t.uid===id))){
   return confirmBox('移除已发布的任务？','本次变更包含已发布记录。保存后对应的发布链接和状态会从作品中移除，立记数据仍会保留。','继续保存',()=>saveEditor(true))
 }
 const group=$('#ed-group')?.value;
 let data={...draft,files:draft.files.map(stripPending),groupIds:group&&draft.files.some(f=>f.token)?[group]:[]};
 let saved=await call('save',data,'正在保存'+draft.kind);
 dirty(false);close($('#editor'));editDirty=false;
 setDb(await call('state'));
 if(page==='tasks')draw(true);
 else if(page==='works'&&draft.id)draw(true);
 else nav('works');
 if(!draft.id)popIn($('[data-a="detail"][data-v="'+saved.id+'"]'));
 toast('作品已保存'+(saved.added?' · 新增 '+saved.added+' 份原件':'')+(saved.reused?' · 复用 '+saved.reused+' 份':''));
 clearDraft();return saved
}
Object.assign(A,{
 new:()=>{if(filters.kind==='图文'||filters.kind==='视频')return editor(filters.kind);
  modal('选择作品类型',`<div class="two">${B('kindNew','clapperboard','新建视频','large primary','视频')}${B('kindNew','newspaper','新建图文','large','图文')}</div>`,'',470)
 },
 kindNew:(kind,b,d)=>{close(d);editor(kind)},compose:k=>editor(k),
 edit:v=>{let [id,t]=v.split(':');editor(works[id].kind,id,t)},detail:v=>detail(v),viewfile:v=>{let [id,n]=v.split(':');detail(id,Number(n))},
 preview:v=>preview(assets[v]),lookFile:i=>{let f=draft.files[+i];preview(f.token?f:assets[f.sha],true)},
 newFrom:v=>{let [h,k]=v.split(':');close($('#asset'));if($('#detail'))close($('#detail'));editor(k,'','',assets[h])},
 fromPreview:v=>{close($('#asset'));detail(v)},
 statsOf:()=>{close($('#detail'));nav('stats')},
 copyField:v=>{let [id,uid,key]=v.split(':'),w=works[id];return copyPart(w,key,w.tasks.find(x=>x.uid===uid))},
 flushCopy:key=>{flushTags();if(!canOrient())pullDoc();return copyPart(draft,key)},
 archive:async id=>{await call('change',{id,desired:!works[id].archived});close($('#detail'));await refresh();toast(works[id].archived?'作品已归档，素材和数据保留':'作品已恢复')},
 text:async()=>{
   let text=await call('text');if(text==null)return;
   let apply=()=>{
     draft.body=text;
     if(canOrient())$('#ed-body').value=text;
     else{keepUndo();draft.doc=lettersToDoc(text);$('#article-edit').innerHTML=displayDoc(draft.doc,draft.files,true);savedRange=null;pullDoc()}
     chg()
   };
   if(draft.body||draft.doc.length)confirmBox('替换当前内容？','将用所选文件的文字替换现有正文。图片仍保留在素材列表中。','替换',apply);
   else apply()
 },
 addFiles:r=>chooseFiles(r),
 swapFile:i=>chooseFiles(draft.files[+i].role,+i),
 inlineAgain:i=>insertMedia([draft.files[+i]]),
 move:v=>{let [i,n]=v.split(':').map(Number),a=draft.files;[a[i],a[i+n]]=[a[i+n],a[i]];syncFiles()},
 removeFile:async(i,b)=>{let element=b.closest('.slotWrap,.fileline');mediaBusy=true;try{if(element)await shatter(element);removeFile(+i)}finally{mediaBusy=false}},
 reuse:role=>{
   saveCaret();existing.clear();pickerPage=1;pickerRole=role;pickerBucket='';
   let roles=canOrient()?['视频','横屏封面','竖屏封面']:['封面','配图','界面素材'];
   modal('从库中选择素材',`<div class="row wrap mb"><div class="line wrap">用作 <select id="existing-role">${options(roles.map(r=>[r,r]),role)}</select><select id="existing-bucket" aria-label="按用途选择素材">${options([['','全部用途'],['planned','待发布'],['unused','未使用'],['used','已使用']],'')}</select>${MediaGroups.pickerSelect("existing-group",MediaGroups.current())}</div><label class="search">${I('search')}<input id="existing-q" type="search" placeholder="搜索文件名"></label></div><div id="existing-list"></div>`,`<span class="sub gap" id="existing-count"></span>${B('close','','取消')}${B('usePicked','check','添加到作品','primary')}`,910,'','picker');
   if($('#existing-group'))$('#existing-group').onchange=()=>{pickerPage=1;picker()};
   $('#existing-bucket').onchange=e=>{pickerBucket=e.target.value;pickerPage=1;picker()};
   $('#existing-q').oninput=()=>{pickerPage=1;picker()};
   $('#existing-role').onchange=e=>{pickerRole=e.target.value;existing.clear();pickerPage=1;picker()};
   picker()
 },
 chooseExisting:h=>{if(existing.has(h))existing.delete(h);else existing.set(h,assets[h]);picker()},
 pickpage:v=>{pickerPage+=Number(v);picker();$('#picker .modal-body').scrollTop=0},
 usePicked:()=>{
   if(!existing.size)return toast('请先选择素材');
   let fields=[...existing.values()].map(a=>({sha:a.sha,name:a.name,role:pickerRole}));
   close($('#picker'));appendFiles(fields)
 },
 toPlan:()=>$('#schedule').scrollIntoView({block:'start',behavior:'smooth'}),
 save:()=>saveEditor()
});
