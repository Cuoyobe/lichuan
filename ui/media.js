'use strict';
let mediaBusy=false,stock={},batch=[];
const stockLabels={planned:'待发布',unused:'未使用',used:'已使用',trash:'回收站'};
const fileLabels={'视频':'Video','配图':'Image','封面':'Cover','横屏封面':'Cover-H','竖屏封面':'Cover-V','界面素材':'UI'};
const fileTypes=['配图','封面','横屏封面','竖屏封面','界面素材'];
const dayCode=a=>a.addedAt?.slice(0,10)||'legacy';
const dayLabel=day=>day==='legacy'?'旧库素材':day;
const hasMotion=()=>!matchMedia('(prefers-reduced-motion: reduce)').matches;
function indexMedia(){
 stock={planned:0,unused:0,used:0,trash:0,total:0,legacy:0,legacySize:0};
 for(let a of db.assets){a.refs=[];a.roles=[];a.inPlan=false}
 for(const w of db.works){
   const pendingWork=!w.archived&&(!w.tasks.length||w.tasks.some(t=>!t.done));
   for(const f of w.files){
     const a=assets[f.sha];if(!a)continue;
     if(a.refs.at(-1)!==w.id)a.refs.push(w.id);
     if(!a.roles.includes(f.role))a.roles.push(f.role);
     if(pendingWork)a.inPlan=true
   }
 }
 for(let a of db.assets){
   a.bucket=a.trashedAt?'trash':a.inPlan||a.planned?'planned':a.refs.length?'used':'unused';
   stock[a.bucket]++;if(!a.trashedAt)stock.total++;
   if(!a.addedAt){stock.legacy++;stock.legacySize+=a.size}
 }
 MediaGroups.rebuild();
}
function seedMedia(w,arr){
 const video=w.kind==='视频';
 let first=arr.find(isVid)||arr[0];
 w.title=first.name.replace(/\.[^.]*$/,'');
 w.files=arr.map(a=>{
    let role;
    if(isVid(a))role='视频';
    else if(video)role=a.role==='竖屏封面'?'竖屏封面':'横屏封面';
    else role=isCover(a)?'封面':a.role==='界面素材'?'界面素材':'配图';
    return {sha:a.sha,name:a.name,role}
 });
 if(!video)for(let f of w.files)if(!isCover(f)){
   w.doc.push({tag:'p',children:[{tag:'img',ref:f.sha,style:{width:f.role==='界面素材'?'50%':'100%'}}]},{tag:'p',children:[{tag:'br'}]})
 }
}
function mediaPathInfo(a){
 return `<div class="fileMeta"><div class="line wrap">${pill(stockLabels[a.bucket],a.bucket==='planned'?'orange':'green')}<span class="sub">${a.addedAt?'入库时间　'+date(a.addedAt):'沿用旧库位置，首次入库时间未知'}</span></div><div class="line break">${I('folder-open')}<span>${esc(a.rel)}</span></div></div>`
}
function legacyNotice(){
 return stock.legacy?`<section class="panel pad mb"><div class="row wrap"><h3>${stock.legacy} 份旧库素材沿用原路径</h3>${B('organize','folders','整理旧素材')}</div><p class="sub mt8">旧版没有记录首次入库时间。整理时按当天日期及类型生成副本，立传将使用新目录。旧版数据库和文件继续保留，需要额外约 ${bytes(stock.legacySize)} 空间。</p></section>`:''
}
function mediaTools(){
 const range=filters.stock||'';
 const counts=MediaGroups.stats();
 const tab=(id,icon,t,n)=>`<button class="sTab ${range===id?'current':''} ${id}" data-a="stock" data-v="${id}" aria-pressed="${range===id}">${I(icon)}${t}<b>${n}</b></button>`;
 const orders=[['type','按类型排序'],['name','按名称排序'],['size','按文件大小排序'],['old','按入库时间正序'],['new','按入库时间倒序']];
 return `<div class="stockTools">
 <div class="stockTabs">${tab('','layout-grid','全部',counts.total)}${tab('planned','send','待发布',counts.planned)}${tab('unused','inbox','未使用',counts.unused)}${tab('used','circle-check','已使用',counts.used)}<div class="gap"></div>${tab('trash','trash-2','回收站',stock.trash)}</div>
 <div class="row wrap stockFilters"><div class="line">${B('groupToggle','panel-left','分组','sm showGroups','','展开素材分组','aria-controls="groupPanel"')}<label class="line mediaOrder">分类${select('order',orders,filters.order||'new','aria-label="素材分类与排序"')}</label></div><div class="line tight">${search('名称、编号、分组或作品')}${B('pageSelect','list-checks','全选本页','sm')}</div></div>
 <div id="stockSelection" hidden></div>
 </div>`
}
function cardKey(key){return $('.stockItem[data-id="'+key+'"]')}
function managedCard(a){
 const role=mediaRole(a);
 const status=stockLabels[a.bucket],title=esc(a.name);
 const cmd=(op,icon,label,cl='')=>B('manage',icon,label,cl+' sm',op+'|'+a.sha);
 let action='',deletion='';
 if(a.trashedAt){
   action=cmd('restore','rotate-ccw','恢复','link');
   deletion=cmd('purge','trash-2','彻底删除','link redText')
 }else{
   if(a.inPlan)action=B('detail','layers',a.refs.length>1?'关联作品 · '+a.refs.length:'查看作品','link sm',a.refs.find(id=>!works[id].archived&&(!works[id].tasks.length||works[id].tasks.some(t=>!t.done))));
   else if(a.planned)action=B('stockNew','circle-plus','新建作品','link sm',a.sha)+ico('manage','bookmark-minus','取消待发布','unplan|'+a.sha);
   else action=cmd('plan','bookmark-plus',a.refs.length?'再次安排':'加入待发布','link');
   deletion=a.refs.length?ico('showRefs','link-2','查看关联作品',a.sha):ico('manage','trash-2','删除到回收站','trash|'+a.sha)
 }
 return `<article class="card stockItem ${role==='竖屏封面'?'portraitAsset':''} ${selected.has(a.sha)?'on':''}" data-id="${a.sha}" data-a="stockOpen" data-v="${a.sha}" draggable="${!a.trashedAt}" tabindex="0" role="button" title="${title}&#10;${esc(a.rel)}">
 ${photo(a,false,`<span class="thumbType">${I(isVid(a)?'video':'image')}${esc(role)}</span>${MediaGroups.badge(a)}<button type="button" class="checkAsset" aria-label="选择 ${title}" aria-pressed="${selected.has(a.sha)}" data-a="stockPick" data-v="${a.sha}">${I('check')}</button>`)}
 <div class="cardinfo"><h3 class="ellipsis">${title}</h3>
 <div class="row"><span class="stockState ${a.bucket}">${status}</span><small>${a.missing?'原件缺失':bytes(a.size)}</small></div></div>
 <div class="stockFoot">${action}<span class="gap"></span>${a.missing||a.trashedAt?'':ico('renameAsset','pencil','重命名',a.sha)}${a.missing?'':ico('folder','folder-open','定位库中副本',a.sha)}${deletion}</div></article>`
}
const mediaNames=new Intl.Collator('zh-CN',{numeric:true,sensitivity:'base'});
const roleIndex=['视频','封面','横屏封面','竖屏封面','配图','界面素材'];
const mediaRole=a=>a.role||a.roles[0]||(isVid(a)?'视频':'配图');
function orderedAssets(bucket,order,query){
 const q=query.trim().toLocaleLowerCase();
 const rows=db.assets.filter(a=>(bucket?bucket===a.bucket:!a.trashedAt)&&MediaGroups.matches(a)&&
   (!q||a.name.toLocaleLowerCase().includes(q)||a.rel.toLocaleLowerCase().includes(q)||
    MediaGroups.search(a,q)||a.refs.some(id=>works[id].title.toLocaleLowerCase().includes(q))));
 const byName=(a,b)=>mediaNames.compare(a.name,b.name)||a.sha.localeCompare(b.sha);
 if(order==='name')return rows.sort(byName);
 if(order==='size')return rows.sort((a,b)=>b.size-a.size||byName(a,b));
 if(order==='type')return rows.sort((a,b)=>roleIndex.indexOf(mediaRole(a))-roleIndex.indexOf(mediaRole(b))||byName(a,b));
 if(order!=='old')rows.reverse();
 return rows.sort((a,b)=>{
   if(!a.addedAt||!b.addedAt)return Number(!a.addedAt)-Number(!b.addedAt);
   return (order==='old'?1:-1)*a.addedAt.localeCompare(b.addedAt)
 })
}
function managedGrid(){
 const bucket=filters.stock||'',rows=orderedAssets(bucket,filters.order,filters.q);
 const hint={planned:'手动加入的素材、草稿和仍有待发平台的作品素材都会显示在这里。',unused:'还没有选入作品的素材，可以先入库，日后再安排。',used:'全部平台已发布或已归档的作品素材会保留在这里。',trash:'回收站里的副本仍占用空间，可随时恢复。彻底删除后无法在立传内找回。'};
 let message=hint[bucket]||'';
 let info=message?`<div class="stockTip">${I(bucket==='trash'?'trash-2':'info')}${message}</div>`:'';
 if(stock.legacy)info+=`<div class="legacyStrip">${I('folder')} ${stock.legacy} 份素材沿用旧库位置<span class="gap"></span>${B('organize','','整理旧素材','link sm')}</div>`;
 if(!rows.length){
   if(filters.q)return info+empty('search','没有匹配的素材','试试其他名称、编号、分组或作品名。',B('stock','rotate-ccw','清除搜索','',bucket));
   if(MediaGroups.current())return MediaGroups.emptyGroup();
   return info+empty(({planned:'send',unused:'inbox',used:'circle-check',trash:'trash-2'})[bucket]||'folderArt',
   ({planned:'还没有待发布的素材',unused:'还没有未使用的素材',used:'还没有使用记录',trash:'回收站是空的'})[bucket]||'把本机素材集中到一个库',
   ({planned:'从未使用的素材中挑选，或在批量入库时选择待发布。',unused:'新素材可以先放在这里，选好后加入待发布。',used:'作品全部发布或归档后，用过的素材仍可再次使用。',trash:'从素材库中删除的文件可以在这里恢复。'})[bucket]||'选定本地视频、封面或配图，确认后按日期和类型复制入库。外部原文件保留在原处。',bucket==='used'||bucket==='trash'?'':batchBtn())
 }
 return info+paginate(rows,part=>{
    if(['type','size','name'].includes(filters.order))return `<div class="mediaGrid stockGrid">${part.map(managedCard).join('')}</div>`;
    let groups=new Map();for(let a of part){let key=dayCode(a);if(!groups.has(key))groups.set(key,[]);groups.get(key).push(a)}
    return Array.from(groups,([day,items])=>`<section class="dayBlock"><div class="dayLine">${I('calendar-days')}<b>${dayLabel(day)}</b>${day===today()?pill('今天','green'):''}<span class="barRule"></span><small>${items.length} 份 · ${bytes(items.reduce((n,a)=>n+a.size,0))}</small></div>
    <div class="mediaGrid stockGrid">${items.map(managedCard).join('')}</div></section>`).join('')
 },48)
}
function updateSelection(){
 const controls=$('#stockSelection');if(!controls)return;
 const keys=$$('.stockItem').map(b=>b.dataset.id);
 for(let h of selected)if(!keys.includes(h))selected.delete(h);
 const chosen=[...selected].map(h=>assets[h]);
 for(const e of $$('.stockItem')){
    const pick=selected.has(e.dataset.id);
    e.classList.toggle('on',pick);$('.checkAsset',e).setAttribute('aria-pressed',String(pick))
 }
 controls.hidden=!chosen.length;
 const pickPage=$('[data-a="pageSelect"]');pickPage.disabled=!keys.length;
 pickPage.innerHTML=I('list-checks')+(chosen.length&&chosen.length===keys.length?'取消全选':'全选本页');
 if(!chosen.length){controls.innerHTML='';return}
 let btn=(op,icon,name,cls='')=>B('manage',icon,name,'sm '+cls,op);
 const trash=chosen[0].trashedAt;
 let actions=trash?btn('restore','rotate-ccw','恢复')+btn('purge','trash-2','彻底删除','redText'):
   MediaGroups.selectionTools()+
   (chosen.some(a=>!a.inPlan&&!a.planned)?btn('plan','bookmark-plus','加入待发布'):'')+
   (chosen.some(a=>!a.inPlan&&a.planned)?btn('unplan','bookmark-minus','取消待发布'):'')+
   (!chosen.some(a=>a.refs.length)?btn('trash','trash-2','移入回收站','redText'):'')+
   B('stockNew','circle-plus','合为一条作品','primary sm');
 controls.innerHTML=`<div class="line wrap"><b>已选 ${chosen.length} 份</b><small>${bytes(chosen.reduce((s,a)=>s+a.size,0))}</small><span class="gap"></span>${actions}${ico('clearAssets','x','取消选择')}</div>`
}
function popIn(el,delay=0){
 if(!el||!hasMotion())return;
 el.animate([{opacity:0,transform:'translateY(14px) scale(.79)'},{opacity:1,transform:'translateY(-3px) scale(1.04)',offset:.6},{opacity:1,transform:'translateY(1px) scale(.985)',offset:.82},{opacity:1,transform:'none'}],{duration:440,easing:'cubic-bezier(.18,.65,.28,1)',delay,fill:'backwards'})
}
function popKeys(keys){
 keys.slice(0,16).forEach((h,i)=>popIn(cardKey(h),i*35))
}

// A short, local particle effect from the visible preview. No screen capture or
// file data is read back. Each fragment has a separate path and rotation.
function shatter(el){
 if(!el||!hasMotion())return Promise.resolve();
 const frame=el.getBoundingClientRect();
 if(frame.bottom<0||frame.top>innerHeight||!frame.width||!frame.height)return Promise.resolve();
 let surface=document.createElement('canvas');
 try{
    const view=el.querySelector('.photo')||el;
    const r=view.getBoundingClientRect(),w=r.width,h=r.height;
    const layer=document.createElement('canvas');layer.width=w;layer.height=h;
    const ctx=layer.getContext('2d');
    let bg=ctx.createLinearGradient(0,0,w,h);bg.addColorStop(0,'#86c8b4');bg.addColorStop(1,'#156460');
    ctx.fillStyle=bg;ctx.fillRect(0,0,w,h);
    const image=view.querySelector('img,video');
    const iw=image?.naturalWidth||image?.videoWidth,ih=image?.naturalHeight||image?.videoHeight;
    if(iw&&ih){
       const scale=Math.max(w/iw,h/ih);ctx.drawImage(image,(w-iw*scale)/2,(h-ih*scale)/2,iw*scale,ih*scale)
    }
    let host=el.closest('dialog')||document.body;
    surface.className='shardCanvas';
    const rw=Math.round(w+180),rh=Math.round(h+200);
    surface.style.cssText=`position:fixed;left:${r.left-90}px;top:${r.top-48}px;width:${rw}px;height:${rh}px;z-index:9990;pointer-events:none;`;
    surface.width=rw;surface.height=rh;
    const g=surface.getContext('2d');
    const nx=7,ny=4;
    const points=Array.from({length:ny+1},(_,i)=>Array.from({length:nx+1},(_,j)=>[
      (j+(j>0&&j<nx?(Math.random()-.5)*.55:0))*w/nx,
      (i+(i>0&&i<ny?(Math.random()-.5)*.55:0))*h/ny]));
    let particles=[];
    function fragment(vertices){
       let x=vertices.reduce((s,v)=>s+v[0],0)/vertices.length,y=vertices.reduce((s,v)=>s+v[1],0)/vertices.length;
       let path=new Path2D();vertices.forEach(([a,b],i)=>i?path.lineTo(a-x,b-y):path.moveTo(a-x,b-y));path.closePath();
       particles.push({path,x,y,vx:130*(x/w-.5)+(Math.random()-.5)*65,vy:-35-Math.random()*95,angle:(Math.random()-.5)*8,lag:Math.random()*.09+y/h*.14})
    }
    for(let i=0;i<ny;i++)for(let j=0;j<nx;j++){
      let a=points[i][j],b=points[i][j+1],c=points[i+1][j+1],d=points[i+1][j];
      if((i+j)%2){fragment([a,b,c]);fragment([a,c,d])}else{fragment([a,b,d]);fragment([b,c,d])}
    }
    host.append(surface);
    el.animate([{opacity:1,transform:'scale(1)'},{opacity:.05,transform:'scale(.94)'},{opacity:0,transform:'scale(.9)'}],{duration:175,fill:'forwards'});
    return new Promise(resolve=>{
      let start=performance.now(),done=false;
      const finish=()=>{if(done)return;done=true;surface.remove();resolve()};
      function draw(t){
        if(done)return;
        const f=(t-start)/496;
        g.clearRect(0,0,rw,rh);
        for(let p of particles){
           const u=Math.min(1,Math.max(0,f-p.lag)),k=1-.81*u*u;
           if(u>=1)continue;
           g.save();g.globalAlpha=Math.min(1,2.5*(1-u));
           g.translate(90+p.x+p.vx*u,48+p.y+p.vy*u+252*u*u);
           g.rotate(u*p.angle);g.scale(k,k);g.clip(p.path);
           g.drawImage(layer,-p.x,-p.y);g.restore()
        }
        if(f<1.23)requestAnimationFrame(draw);else finish()
      }
      draw(start);setTimeout(finish,730)
    })
 }catch(e){surface.remove();return Promise.resolve()}
}
async function applyMedia(op,keys){
 if(mediaBusy)return;
 mediaBusy=true;
 try{
   let data=await call('mediaUpdate',{mode:op,keys},op==='purge'?'正在核对并清理库内副本':'更新素材');
   if(op==='trash'||op==='purge'){
      const visible=keys.map(cardKey).filter(el=>el&&el.getBoundingClientRect().bottom>0&&el.getBoundingClientRect().top<innerHeight);
      await Promise.all(visible.slice(0,6).map(shatter))
   }
   selected.clear();setDb(data);draw(true);
   if(['plan','unplan','restore'].includes(op))popKeys(keys);
   const dest={plan:'planned',unplan:'unused',restore:'',trash:'trash',purge:'trash'}[op];
   popIn($('.sTab[data-v="'+dest+'"] b'));
   toast(keys.length+' 份素材'+({plan:'已加入待发布',unplan:'已取消待发布',trash:'已移入回收站，可以恢复',restore:'已恢复',purge:'已从本库彻底移除'})[op])
 }finally{mediaBusy=false}
}
function manageMedia(v){
 let [op,key]=v.split('|');
 let keys=key?[key]:[...selected];
 if(op==='plan'||op==='unplan')keys=keys.filter(h=>!assets[h].inPlan&&!!assets[h].planned!==(op==='plan'));
 if(!keys.length)return toast('没有需要更改的素材');
 if(op==='trash'||op==='purge'){
    let purge=op==='purge',tip=keys.length===1?'「'+assets[keys[0]].name+'」':keys.length+' 份素材';
    const old=keys.some(h=>!assets[h].addedAt);
    return confirmBox(purge?'彻底删除'+tip+'？':'将'+tip+'移入回收站？',
       purge?'此操作无法撤销。将删除立传管理的库内副本，不会改动外部原文件。'+(old?'与旧版库共用的文件只移除本库索引。':''):
       '稍后可以从素材库的回收站恢复。外部原文件不受影响。',
       purge?'彻底删除':'移入回收站',()=>applyMedia(op,keys))
 }
 return applyMedia(op,keys)
}
function startFromStock(key){
 const values=(key?[key]:[...selected]).map(h=>assets[h]).filter(a=>a&&!a.trashedAt);
 if(!values.length)return;
 if(values.some(a=>a.missing))return toast('有原件缺失，请先找回文件');
 if(values.some(isVid))return editor('视频','','',values);
 const d=modal('选用 '+values.length+' 份图片',`<p class="sub mb">图文会按选择顺序插入配图，封面单独保存。用于视频时可在编辑器中调整横竖版。</p><div class="two"><button id="asset-article" class="primary large">${I('newspaper')}新建图文</button><button id="asset-video" class="large">${I('video')}用于视频封面</button></div>`,'',500);
 for(let [id,kind] of [['article','图文'],['video','视频']])$('#asset-'+id).onclick=()=>{close(d);editor(kind,'','',values)}
}
function stockOpen(h){
 const a=assets[h];
 if(a.trashedAt){
   const d=modal('回收站 · '+a.name,player(a)+mediaPathInfo(a),`<div class="gap sub">删除时间　${date(a.trashedAt)}</div><button id="restore-one" class="primary">${I('rotate-ccw')}恢复素材</button>`,780,'','trashedPreview');
   $('#restore-one').onclick=()=>{close(d);applyMedia('restore',[h]).catch(err)}
 }else preview(a)
}
function renameAsset(h,button,source){
 const a=assets[h];if(!a||a.trashedAt||a.missing)return;
 const ext=a.rel.slice(a.rel.lastIndexOf('.'));
 const stem=a.name.slice(0,a.name.lastIndexOf('.'));
 const d=modal('重命名素材',`<label for="assetStem">文件名</label>
   <div class="nameInput"><input type="text" id="assetStem" maxlength="120" autocomplete="off" value="${esc(stem)}"><span>${esc(ext)}</span></div>
   <small>同步修改库内文件和作品引用，保留外部原文件。${db.customNames||db.groups.length?'':'<br>首次改名后，请使用立传 2.5 或更高版本打开这个库。'}</small><div id="renameError" role="alert"></div>`,
   `<span class="gap"></span>${B('close','','取消')}${B('renameSave','check','保存','primary',h)}`,465,'','renameDialog');
 const field=$('#assetStem',d);
 field.focus();field.select();
 field.onkeydown=e=>{
   if(e.key==='Enter'&&!e.isComposing&&!e.repeat){e.preventDefault();$('[data-a=renameSave]',d).click()}
 };
 field.oninput=()=>$('#renameError',d).textContent='';
}
async function renameSave(h,b,d){
 const a=assets[h],input=$('#assetStem',d),error=$('#renameError',d);
 if(!input.value.trim()){error.textContent='请输入文件名';input.focus();return}
 if(b.disabled)return;
 b.disabled=true;
 const fromPreview=$('#asset');
 try{
   for(const v of [...$$('video',cardKey(h)||d),...(fromPreview?$$('video',fromPreview):[])]){
     observer.unobserve(v);v.pause();v.removeAttribute('src');v.load()
   }
   const res=await call('rename',{sha:h,stem:input.value},'正在重命名');
   Object.assign(a,res.asset);if(a.renamed)db.customNames=true;
   for(const id of a.refs)for(const f of works[id].files)if(f.sha===h)f.name=a.name;
   for(const row of Studio.queue.rows)if(res.inputs.includes(row.id)){row.name=a.name;row.folder=res.folder}
   close(d);if(fromPreview)close(fromPreview);
   if(page==='media'){
     if(filters.q&&!orderedAssets(filters.stock,filters.order,filters.q).includes(a)){
       filters.q='';$('#query').value=''
     }
     list();
   }else if(!isTool(page))list();
   if($('#detail')&&a.refs.length)detail($('#detail').dataset.work||a.refs[0]);
   if(fromPreview)preview(a);
   toast('已重命名为 '+a.name)
 }catch(e){
   b.disabled=false;error.textContent=e.message||'无法重命名，请重试。';input.focus();
   for(const v of [...$$('video',cardKey(h)||d),...(fromPreview?$$('video',fromPreview):[])])v.src=mediaUrl(a.rel)
 }
}
function showShelf(scope){
 if(scope==='trash')filters.collection='';
 filters.stock=scope;filters.q='';curpage=1;selected.clear();tools();list();$('main').scrollTop=0
}
Object.assign(A,{
 stock:showShelf,stockOpen,renameAsset,renameSave,
 stockNew:startFromStock,manage:manageMedia,
 stockPick:h=>{if(selected.has(h))selected.delete(h);else selected.add(h);updateSelection()},
 pageSelect:()=>{const hashes=$$('.stockItem').map(e=>e.dataset.id),all=hashes.every(h=>selected.has(h));selected.clear();if(!all)for(let h of hashes)selected.add(h);updateSelection()},
 clearAssets:()=>{selected.clear();updateSelection()},
 showRefs:h=>preview(assets[h]),
 organize:()=>confirmBox('按今天的日期整理旧素材？','将 '+stock.legacy+' 份旧素材复制到当前库的 Media 目录，约需额外 '+bytes(stock.legacySize)+'。由于旧版没有记录入库时间，将按今天的日期和文件类型归档。原目录与旧版索引均会保留。','整理副本',async()=>{
    const data=await call('organize',{},'正在整理旧库素材');
    selected.clear();setDb(data);nav('media');toast('旧素材已整理到新的日期目录')
 }),
 batch:async(v,b,dlg,provided=null,group=MediaGroups.current())=>{
   let chosen=provided||await call('choose',{role:'素材'},'选择视频和图片');
   if(!chosen?.length)return;
   batch=chosen;const defaultPlan=filters.stock==='planned';
   for(let f of batch)f.planned=defaultPlan;
   let total=batch.reduce((n,f)=>n+f.size,0);
   const planOpts=on=>options([['0','未使用'],['1','待发布']],on?'1':'0');
   let d=modal('批量入库',`<div class="batchHead"><div><b>${chosen.length} 份素材 · ${bytes(total)}</b><p class="sub">复制到本库，外部原文件保留。相同内容复用首次入库的文件。</p></div>
   <label>统一用途<select id="batch-use">${planOpts(defaultPlan)}<option value="mixed" disabled>分别设置</option></select></label></div>
   ${MediaGroups.intake(group)}
   <div class="destLabel">${I('folder-open')}<span>Media / ${today()} / <b id="batch-types"></b></span></div>
   ${table(['文件名','大小','素材类型','用途'],batch.map((f,j)=>`<tr><td><b class="ellipsis" style="max-width:clamp(168px,26vw,355px)" title="${esc(f.name)}">${esc(f.name)}</b></td><td class="nowrap">${bytes(f.size)}</td><td>${f.role==='视频'?pill('视频','blue'):`<select aria-label="素材类型" data-rolefile="${j}">${options(fileTypes.map(r=>[r,r]),f.role)}</select>`}</td><td><select aria-label="用途" data-planfile="${j}">${planOpts(f.planned)}</select></td></tr>`))}
   <small class="batchHint">已用于作品的素材跟随作品状态。回收站里的重复项会恢复到素材库。</small>`,
   `<span class="gap sub">可在入库后调整用途</span>${B('close','','取消')}${B('ingest','check','确认入库','primary')}`,860,'','batch-modal');
   const typeText=()=>$('#batch-types').textContent=[...new Set(batch.map(f=>fileLabels[f.role]))].join(' · ');
   typeText();
   d.onchange=e=>{
     let el=e.target;
     if(el.id==='batch-use'){
       for(let f of batch)f.planned=el.value==='1';
       for(let q of $$('[data-planfile]'))q.value=el.value
     }else if(el.dataset.planfile!==undefined){
       batch[+el.dataset.planfile].planned=el.value==='1';
       $('#batch-use').value=batch.every(x=>x.planned===batch[0].planned)?el.value:'mixed'
     }else if(el.dataset.rolefile!==undefined){batch[+el.dataset.rolefile].role=el.value;typeText()}
   }
 },
 ingest:async(v,b,d)=>{
    const group=$('#batch-group',d).value;
    const result=await call('ingest',{files:batch,groupIds:group?[group]:[]},'正在复制素材');
    close(d);batch=[];setDb(result.state);
    if(page==='convert')draw(true);
    else {MediaGroups.showIntake(group);popKeys(result.items)}
    toast('已入库 · 新增 '+result.added+' 份，复用 '+result.reused+' 份')
 }
});
