'use strict';
/* Rendering and editing virtual folders. Files are linked by SHA, never by their path.
   Membership checkboxes edit direct links. The tree additionally rolls children up into
   their parents, counting a file only once even when it occurs in several branches. */
const MediaGroups=(()=>{
 const loose='ungrouped',palette=['松绿','海蓝','麦黄','珊瑚','紫藤','石青'];
 const narrow=matchMedia('(max-width: 1070px)');
 let byId=new Map(),children=new Map(),order=[],rank=new Map(),totals=new Map();
 let collapsed=new Set(),pinned=true,drawer=false,railQuery='',drag=null,lastPick='';
 const valid=id=>id===loose||byId.has(id);
 const current=()=>page==='media'&&filters.stock!=='trash'&&valid(filters.collection)?filters.collection:'';
 const name=id=>id===loose?'未分组':byId.get(id)?.name||'全部素材';
 const full=id=>{let g=byId.get(id);return g?.parent?name(g.parent)+' / '+g.name:name(id)};
 const direct=h=>db.groupLinks[h]||[];
 function visibleLinks(h){
   const filter=current();
   // Show the most specific label in this project, then use the user's folder order.
   const priority=id=>filter&&byId.get(id)?.parent===filter?0:id===filter?1:2;
   return [...direct(h)].sort((a,b)=>priority(a)-priority(b)||rank.get(a)-rank.get(b))
 }
 const childIds=id=>(children.get(id)||[]).map(g=>g.id);
 const descend=id=>[id,...childIds(id)];
 const tally=()=>({total:0,planned:0,unused:0,used:0});
 const stats=()=>totals.get(current())||stock;
 const folder=g=>`<span class="groupTint tint${g.color}">${I('folder')}</span>`;
 function reset(){collapsed.clear();railQuery='';drawer=false;lastPick='';pinned=true}
 function leave(){clearDrag();drawer=false;railQuery='';lastPick=''}
 function rebuild(){
   byId=new Map();children=new Map([['',[]]]);totals=new Map([[loose,tally()]]);
   for(const g of db.groups){
     byId.set(g.id,g);totals.set(g.id,tally());
     if(!children.has(g.parent))children.set(g.parent,[]);
     children.get(g.parent).push(g)
   }
   order=children.get('').flatMap(g=>[g,...(children.get(g.id)||[])]);
   rank=new Map(order.map((g,i)=>[g.id,i]));
   for(const a of db.assets){
     if(a.trashedAt)continue;
     const ids=direct(a.sha);
     if(!ids.length){let t=totals.get(loose);t.total++;t[a.bucket]++;continue}
     const seen=new Set();
     for(const id of ids){
       seen.add(id);
       const parent=byId.get(id)?.parent;
       if(parent)seen.add(parent)
     }
     for(const id of seen){const t=totals.get(id);if(t){t.total++;t[a.bucket]++}}
   }
   if(!valid(filters.collection))filters.collection='';
   if(order.length<9)railQuery='';
 }
 function matches(a,id=current()){
   if(!id)return true;
   const links=direct(a.sha);
   return id===loose?!links.length:links.some(i=>i===id||byId.get(i)?.parent===id)
 }
 function search(a,term){
   return !!term&&direct(a.sha).some(id=>full(id).toLocaleLowerCase().includes(term))
 }
 function choices(id='',assign=false){
   const pairs=assign?[['','不添加到分组']]:[['','全部分组'],[loose,'未分组']];
   return options(pairs.concat(order.map(g=>[g.id,full(g.id)])),id)
 }
 function pickerSelect(id,chosen=''){
   if(!order.length)return '';
   return `<select class="groupSelect" id="${id}" aria-label="按分组筛选素材">${choices(chosen)}</select>`
 }
 function targetSelect(id,chosen=''){
   return order.length?`<select id="${id}" class="groupSelect">${choices(chosen,true)}</select>`:''
 }
 function intake(group){
   return `<div class="groupIntake line wrap"><label for="batch-group">加入分组</label>
     <select id="batch-group" class="groupSelect">${choices(group,true)}</select>
     ${B('groupNew','plus','新建分组','link sm','batch')}</div>`
 }
 function showIntake(id){
   page='media';curpage=1;selected.clear();railQuery='';drawer=false;
   filters={q:'',stock:'',collection:id,order:'new'};
   if(byId.get(id)?.parent)collapsed.delete(byId.get(id).parent);
   draw()
 }
 function badge(a){
   if(a.trashedAt)return '';
   const ids=visibleLinks(a.sha),g=byId.get(ids[0]);
   const label=g?ids.map(full).join('、'):'设置分组';
   return `<button type="button" class="groupBadge ${g?'':'unset'}" data-a="groupAssign" data-v="${a.sha}" title="${esc(label)}" aria-label="设置分组，${esc(label)}">
    ${g?folder(g):I('folder-plus')}<span class="ellipsis">${g?esc(g.name):'分组'}</span>${ids.length>1?'<b>+'+(ids.length-1)+'</b>':''}</button>`
 }
 function previewLinks(a){
   if(!a?.sha||a.trashedAt)return '';
   const ids=visibleLinks(a.sha);
   return `<div id="previewGroups" data-key="${a.sha}" class="line wrap">
     ${B('groupAssign','folders',ids.length?'编辑分组':'加入分组','sm',a.sha)}
     ${ids.map(id=>`<span class="directGroup">${folder(byId.get(id))}${esc(full(id))}</span>`).join('')}</div>`
 }
 function selectionTools(){
   return B('groupAssign','folders','设置分组','sm')+
     (byId.has(current())?B('groupOut','folder-output','移出本组','sm',current()):'')
 }
 function addExisting(id){
   return B('groupCollect','list-plus','从库中添加','',id)
 }
 function emptyGroup(){
   const id=current();
   if(filters.stock&&stats().total)return empty('list-filter','本组没有符合用途的素材','可以查看这个分组中的全部素材。',B('stock','layout-grid','显示全部'));
   if(id===loose)return empty('folder-check',stock.total?'素材都已分组':'还没有素材','没有加入任何分组的素材会出现在这里。',stock.total?B('groupSelect','folders','查看全部素材'):batchBtn());
   return empty('folder-plus','分组里还没有素材','从库中选择已有素材，或将本机文件拖进来入库。',`<div class="line wrap groupEmpty">${stock.total?addExisting(id):''}${batchBtn()}</div>`)
 }

 // The panel is a local part of the library view, not an extra main navigation page.
 function layout(body){
   return `<div id="mediaArea"><button class="groupsShade" data-a="groupToggle" aria-label="收起分组" tabindex="-1"></button>
     <section id="groupPanel" aria-label="素材分组"></section>${body}</div>`
 }
 function panelState(){
   const area=$('#mediaArea');if(!area)return;
   const opened=narrow.matches?drawer:pinned;
   area.classList.toggle('groupsOpen',opened);
   $('#groupPanel').inert=!opened;
   $('main',area).inert=narrow.matches&&opened&&!drag
 }
 narrow.addEventListener('change',()=>{drawer=false;panelState()});
 function panelButton(id,icon){
   return `<button class="groupSystem" type="button" data-a="groupSelect" data-v="${id}" aria-pressed="${current()===id&&filters.stock!=='trash'}">${I(icon)}${name(id)}<span class="gap"></span><span>${fmt(id?totals.get(id).total:stock.total)}</span></button>`
 }
 function groupRow(g,expanded,hasChildren){
   const id=g.id,active=id===current(),label=esc(g.name);
   const title=full(id)+(hasChildren?'（含子分组）':'');
   return `<div class="groupRow ${g.parent?'child':''} ${active?'on':''}" data-group="${id}">
     ${hasChildren?B('groupExpand',expanded?'chevron-down':'chevron-right','','icon groupExpand',id,(expanded?'折叠':'展开')+g.name,`aria-expanded="${expanded}"`):'<span class="groupIndent"></span>'}
     <button data-a="groupSelect" data-v="${id}" aria-pressed="${active}" title="${esc(title)}" class="groupName">
        ${folder(g)}<span class="ellipsis">${label}</span><small>${fmt(totals.get(id).total)}</small></button>
     ${ico('groupEdit','ellipsis-vertical','管理分组 · '+g.name,id)}</div>`
 }
 function panelRows(){
   const q=railQuery.trim().toLocaleLowerCase(),output=[];
   for(const g of children.get('')){
     const all=children.get(g.id)||[];
     const match=!q||g.name.toLocaleLowerCase().includes(q);
     const kids=match?all:all.filter(c=>c.name.toLocaleLowerCase().includes(q));
     if(!match&&!kids.length)continue;
     const expanded=!!q||!collapsed.has(g.id);
     output.push(groupRow(g,expanded,!!all.length&&!q));
     if(expanded)for(const c of kids)output.push(groupRow(c,false,false))
   }
   return output.join('')||`<p class="groupBlank">${q?'没有匹配的分组':'按项目或栏目建立分组，方便重复使用同一份素材。'}</p>`
 }
 function trail(){
   const id=current(),g=byId.get(id);
   if(filters.stock==='trash')return '回收站 · '+fmt(stock.trash)+' 份素材';
   if(!id)return '共 '+fmt(stock.total)+' 份素材';
   const count=fmt(stats().total)+' 份素材';
   return `${B('groupSelect','','全部素材','trailLink','')}${I('chevron-right')}
     ${g?.parent?B('groupSelect','',name(g.parent),'trailLink',g.parent,name(g.parent))+I('chevron-right'):''}
     <span class="ellipsis" title="${esc(full(id))}">${esc(name(id))}</span>
     <span>· ${count}${childIds(id).length?'（含子分组）':''}</span>`
 }
 function paint(){
   const panel=$('#groupPanel');if(!panel)return;
   const top=$('#groupScroll')?.scrollTop||0;
   $('#groupTrail').innerHTML=trail();
   const actions=$('.workspace .pagehead>.line');
   $('[data-a=groupCollect]',actions)?.remove();
   if(byId.has(current())&&stats().total>0){
     $('[data-a=batch]',actions).insertAdjacentHTML('beforebegin',addExisting(current()))
   }
   panel.innerHTML=`<div class="groupHead line"><strong class="gap">素材分组</strong>
      ${ico('groupToggle','panel-left-close','收起分组')}</div>
     ${B('groupNew','plus','新建分组','groupCreate')}
     ${order.length>=9?`<label class="search groupSearch">${I('search')}<input id="groupQuery" type="search" placeholder="查找分组" value="${esc(railQuery)}"></label>`:''}
     <div class="groupStart">${panelButton('','layout-grid')}${panelButton(loose,'inbox')}</div>
     <div id="groupScroll">${panelRows()}</div>
     ${order.length?`<div class="groupHint">${I('folder-input')}拖动素材到分组</div>`:''}`;
   $('#groupScroll').scrollTop=top;
   if($('#groupQuery'))$('#groupQuery').oninput=e=>{railQuery=e.target.value;$('#groupScroll').innerHTML=panelRows()};
   panelState()
 }
 function pick(id){
   if(id&&!valid(id))return;
   filters.collection=id;drawer=false;lastPick='';
   if(byId.get(id)?.parent)collapsed.delete(byId.get(id).parent);
   if(filters.stock==='trash')filters.stock='';
   filters.q='';curpage=1;selected.clear();tools();list();$('main').scrollTop=0;
   const row=$('.groupRow.on');if(row)row.scrollIntoView({block:'nearest'})
 }
 function toggle(){
   if(narrow.matches)drawer=!drawer;else pinned=!pinned;
   panelState();
   if(narrow.matches&&drawer)$('#groupPanel [data-a=groupToggle]').focus();
   else if(!$('#mediaArea').classList.contains('groupsOpen'))$('.showGroups')?.focus()
 }

 // The backend has already committed when it returns. Mirror only the changed links.
 async function commit(change){
   if(mediaBusy||pending.size)throw Error('正在处理上一次操作，请稍后重试。');
   mediaBusy=true;
   try{
     const r=await call('groupUpdate',change,'正在整理分组');
     if(r.groups)db.groups=r.groups;
     const update=(h,add,remove)=>{
       const next=new Set(direct(h));
       for(const id of remove)next.delete(id);
       for(const id of add)next.add(id);
       if(next.size)db.groupLinks[h]=[...next].sort();
       else delete db.groupLinks[h]
     };
     if(r.removed?.length){
       const deleted=new Set(r.removed);
       for(const h of Object.keys(db.groupLinks)){
         const ids=direct(h).filter(i=>!deleted.has(i));
         if(!ids.length)delete db.groupLinks[h];else db.groupLinks[h]=ids
       }
       for(const id of deleted)collapsed.delete(id)
     }
     for(const h of r.keys||[])update(h,r.add,r.remove);
     rebuild();return r
   }finally{mediaBusy=false}
 }
 function redraw(){
   const panel=$('#previewGroups');
   if(panel)panel.outerHTML=previewLinks(assets[panel.dataset.key]);
   if(page!=='media')return;
   const top=$('main').scrollTop;
   tools();list();$('main').scrollTop=top
 }
 function manage(id='',intent=''){
   const g=byId.get(id);
   if(id&&!g)return;
   const hasKids=!!childIds(id).length;
   const parents=[['','顶级分组'],...children.get('').filter(c=>c.id!==id).map(c=>[c.id,c.name])];
   const parent=g?g.parent:(intent==='child'?current():'');
   const color=g?.color??byId.get(parent)?.color??children.get('').length%palette.length;
   const siblings=g?childIds(g.parent):[];
   const tools=g?`<div class="groupAdmin line wrap">
     ${!g.parent?B('groupChild','folder-plus','新建子分组','sm',id):''}
     ${siblings.length>1?B('groupMove','arrow-up','上移','sm','-1','',siblings[0]===id?'disabled':'')+B('groupMove','arrow-down','下移','sm','1','',siblings.at(-1)===id?'disabled':''):''}
     <span class="gap"></span>${B('groupDelete','trash-2','删除分组','link redText sm',id)}</div>`:'';
   const d=modal(g?'管理分组':'新建分组',`<div class="groupForm">
     <label for="groupName">分组名称</label>
     <input id="groupName" autocomplete="off" maxlength="48" placeholder="${parent?'例如：现场花絮、横屏封面':'例如：城市漫游、产品测评'}" value="${esc(g?.name||'')}">
     <label for="groupParent">所在位置</label>
     <select id="groupParent" ${hasKids?'disabled':''}>${options(parents,parent)}</select>
     ${hasKids?'<small>包含子分组的分组必须位于顶层。</small>':''}
     <div class="line groupColors" role="radiogroup" aria-label="文件夹颜色"><span class="gap">文件夹颜色</span>
       ${palette.map((n,i)=>`<label class="tint${i}" title="${n}"><input type="radio" name="folderColor" aria-label="${n}" value="${i}" ${i===color?'checked':''}><span>${I('check')}</span></label>`).join('')}</div>
     ${tools}
     ${order.length?'':'<p class="firstGroup">首次建组后，请用立传 2.6 或更新版本打开此库。分组不会改变磁盘文件位置。</p>'}
     <div class="groupError" role="alert"></div></div>`,
     `<span class="gap"></span>${B('close','','取消')}${B('groupSave','check',g?'保存':'创建','primary',id)}`,470,'','groupDialog');
   d.dataset.intent=intent;d.dataset.group=id;
   const input=$('#groupName',d);
   input.focus();input.select();
   input.oninput=()=>$('.groupError',d).textContent='';
   input.onkeydown=e=>{
     if(e.key==='Enter'&&!e.isComposing&&!e.repeat){e.preventDefault();$('[data-a=groupSave]',d).click()}
   }
 }
 function newChild(id,d){
   close(d);manage('','child');
   $('#groupParent').value=id;
   $('#groupDialog [name=folderColor][value="'+byId.get(id).color+'"]').checked=true
 }
 async function saveGroup(id,button,d){
   if(button.disabled)return;
   const input=$('#groupName',d),showError=s=>{button.disabled=false;$('.groupError',d).textContent=s;input.focus()};
   if(!input.value.trim())return showError('请填写分组名称。');
   const parent=$('#groupParent',d).value,intent=d.dataset.intent;
   button.disabled=true;
   let r;
   try{r=await commit({mode:id?'edit':'create',id,name:input.value,parent,color:+$('[name=folderColor]:checked',d).value})}
   catch(e){return showError(e.message)}
   close(d);railQuery='';collapsed.delete(parent);
   if(intent==='batch'){
     $('#batch-group').innerHTML=choices(r.id,true);
     redraw()
   }else if(intent==='assign'){
     $('#assignGroups').addNew(r.id);redraw()
   }else if(id){
     redraw();toast('分组已更新')
   }else{
     filters.stock='';pick(r.id);toast('已创建「'+name(r.id)+'」')
   }
 }
 async function move(delta,d){
   const id=d.dataset.group;
   await commit({mode:'move',id,delta:+delta});
   close(d);redraw();$('.groupRow[data-group="'+id+'"]')?.scrollIntoView({block:'nearest'});
   toast('分组顺序已更新')
 }
 function deleteGroup(id,d){
   const ids=descend(id),n=ids.length-1,groupName=name(id);
   const desc=(n?'将同时删除 '+n+' 个子分组。':'')+'库内素材、磁盘文件、作品引用及其他分组都会保留。';
   confirmBox('删除分组「'+groupName+'」？',desc,'删除分组',async()=>{
     const next=ids.includes(current())?byId.get(id).parent:current();
     await commit({mode:'delete',id,confirm:ids});close(d);filters.collection=next;
     selected.clear();redraw();toast('分组已删除，素材已保留')
   })
 }
 async function changeLinks(keys,add,remove,message,d=null){
   await commit({mode:'assign',keys,add,remove});
   if(d)close(d);
   selected.clear();redraw();toast(message)
 }
 function assign(h){
   const keys=h?[h]:[...selected];
   if(!keys.length||keys.some(k=>!assets[k]||assets[k].trashedAt))return;
   const counts=new Map(),changes=new Map();
   for(const key of keys)for(const id of direct(key))counts.set(id,(counts.get(id)||0)+1);
   const d=modal(keys.length===1?'设置素材分组':'批量设置分组',`
     <div class="line assignHead"><strong class="ellipsis gap">${keys.length===1?esc(assets[keys[0]].name):'已选 '+keys.length+' 份素材'}</strong>
       ${B('groupNew','plus','新建分组','sm','assign')}</div>
     <small>可加入多个分组，不会重复占用磁盘空间。</small>
     <div id="assignSearch" class="search" hidden>${I('search')}<input id="assignQuery" type="search" placeholder="查找分组"></div>
     <div id="assignRows"></div><small id="assignHint"></small>`,
     `<span class="gap"></span>${B('close','','取消')}<button id="applyGroups" type="button" class="primary" disabled>${I('check')}保存</button>`,465,'','assignGroups');
   const query=$('#assignQuery'),apply=$('#applyGroups');
   function render(){
     const needle=query.value.trim().toLocaleLowerCase();
     $('#assignSearch').hidden=order.length<9;
     const rows=order.filter(g=>full(g.id).toLocaleLowerCase().includes(needle));
     $('#assignRows').innerHTML=rows.map(g=>{
       const n=counts.get(g.id)||0,marked=changes.get(g.id);
       const mixed=marked===undefined&&n>0&&n<keys.length,on=marked??n===keys.length;
       return `<label class="assignRow ${g.parent&&!needle?'child':''}">
         <input type="checkbox" value="${g.id}" ${on?'checked':''} ${mixed?'data-part="1"':''}>
         ${folder(g)}<span class="gap ellipsis" title="${esc(full(g.id))}">${esc(needle?full(g.id):g.name)}</span>
         <small>${mixed?'部分已加入':marked===true?'将加入':marked===false?'将移出':on?'已加入':''}</small></label>`
     }).join('')||`<p class="groupBlank">${needle?'没有匹配的分组':'点击「新建分组」，按项目整理这些素材。'}</p>`;
     for(const box of $$('[data-part]',d))box.indeterminate=true;
     $('#assignHint').textContent=keys.length>1&&[...counts.values()].some(n=>n<keys.length)?'横线表示部分素材已加入。未修改的分组保持原样。':'';
     apply.disabled=!changes.size
   }
   query.oninput=render;
   d.addNew=id=>{changes.set(id,true);query.value='';render();$('#assignRows [value="'+id+'"]').scrollIntoView({block:'nearest'})};
   $('#assignRows').onchange=e=>{
     const box=e.target,id=box.value,n=counts.get(id)||0;
     const mixed=n>0&&n<keys.length;
     if(mixed&&changes.get(id)===false&&box.checked){
       changes.delete(id);box.checked=false;box.indeterminate=true
     }else if(box.checked?n===keys.length:n===0)changes.delete(id);
     else changes.set(id,box.checked);
     $('small',box.closest('label')).textContent=box.indeterminate?'部分已加入':
       changes.has(id)?box.checked?'将加入':'将移出':box.checked?'已加入':'';
     apply.disabled=!changes.size
   };
   apply.onclick=async()=>{
     if(pending.size||mediaBusy||!changes.size)return;
     const add=[],remove=[];
     for(const [id,on] of changes)(on?add:remove).push(id);
     apply.disabled=true;
     try{await changeLinks(keys,add,remove,'已更新 '+keys.length+' 份素材的分组',d)}catch(e){apply.disabled=false;err(e)}
   };
   render()
 }
 function removeHere(id){
   if(!byId.has(id)||!selected.size)return;
   const keys=[...selected],ids=descend(id);
   const note=(ids.length>1?'也会移出这个分组下的子分组。':'')+'素材仍在库中，其他分组不变。';
   confirmBox('将 '+keys.length+' 份素材移出「'+name(id)+'」？',note,'移出本组',
     ()=>changeLinks(keys,[],ids,'已移出「'+name(id)+'」'))
 }

 function collect(id){
   if(!byId.has(id))return;
   const picked=new Set();let part=1;
   const d=modal('添加到「'+name(id)+'」',`<div class="row wrap mb">
     <label class="search">${I('search')}<input id="collectQuery" type="search" placeholder="搜索文件名或分组"></label>
     <label class="line sm"><input id="collectLoose" type="checkbox">只看未分组</label></div>
     <div id="collectList"></div>`,`<small class="gap" id="collectCount">已选 0 份</small>
     ${B('close','','取消')}<button class="primary" id="collectSave" disabled>加入分组</button>`,860,'','groupCollect');
   const box=$('#collectList'),save=$('#collectSave');
   function render(){
     const q=$('#collectQuery').value.trim().toLocaleLowerCase(),only=$('#collectLoose').checked;
     const rows=db.assets.filter(a=>!a.trashedAt&&!matches(a,id)&&(!only||matches(a,loose))&&
       (match(q,a.name,a.rel)||search(a,q))).reverse();
     const pages=Math.ceil(rows.length/36);
     releaseVideos(box);
     const cards=rows.slice((part-1)*36,part*36).map(a=>`<button type="button" data-collect="${a.sha}" class="card groupPick ${picked.has(a.sha)?'on':''}" aria-pressed="${picked.has(a.sha)}">
        ${photo(a,false,'<span class="groupPickCheck">'+I('check')+'</span>')}<span class="ellipsis">${esc(a.name)}</span></button>`);
     const pager=pages>1?`<div class="pager"><button data-step="-1" ${part===1?'disabled':''}>上一页</button>${part} / ${pages}<button data-step="1" ${part===pages?'disabled':''}>下一页</button></div>`:'';
     box.innerHTML=rows.length?`<div class="mediaGrid">${cards.join('')}</div>${pager}`:empty('folder-check','暂无可添加的素材','这里仅显示还没有加入本组的素材。');
     observe()
   }
   box.onclick=e=>{
     const card=e.target.closest('[data-collect]'),step=e.target.closest('[data-step]');
     if(step){part+=+step.dataset.step;render();$('.modal-body',d).scrollTop=0;return}
     if(!card)return;
     const h=card.dataset.collect;
     if(picked.has(h))picked.delete(h);else picked.add(h);
     card.classList.toggle('on',picked.has(h));card.setAttribute('aria-pressed',String(picked.has(h)));
     $('#collectCount').textContent='已选 '+picked.size+' 份';save.disabled=!picked.size
   };
   $('#collectQuery').oninput=$('#collectLoose').onchange=()=>{part=1;render()};
   save.onclick=async()=>{
     if(!picked.size||mediaBusy||pending.size)return;
     save.disabled=true;
     try{
       await changeLinks([...picked],[id],[],picked.size+' 份素材已加入「'+name(id)+'」',d);
       if(filters.q||filters.stock||drawer)pick(id)
     }catch(e){save.disabled=false;err(e)}
   };
   render()
 }
 function active(){return page==='media'&&db?.config&&!$('dialog[open]')&&!mediaBusy&&!pending.size}
 function isExternal(e){return Array.from(e.dataTransfer?.types||[]).includes('Files')}
 function clearDrag(){
   drag=null;
   $('#mediaArea')?.classList.remove('isDragging','fileTarget');
   if($('#mediaArea'))panelState();
   for(const n of $$('.dragGroup,.dragCard'))n.classList.remove('dragGroup','dragCard')
 }
 function targetOf(e){
   return e.target.closest?.('.groupRow[data-group]')||null
 }
 document.addEventListener('dragstart',e=>{
   if(!active())return;
   const item=e.target.closest('.stockItem');
   if(!item)return;
   if(e.target.closest('button')||assets[item.dataset.id].trashedAt){e.preventDefault();return}
   clearDrag();
   drag=selected.has(item.dataset.id)?[...selected]:[item.dataset.id];
   // Send no filesystem path or internal media identifier outside this view.
   e.dataTransfer.clearData();e.dataTransfer.effectAllowed='copy';
   e.dataTransfer.setData('application/x-lichuan-selection','internal');
   item.classList.add('dragCard');$('#mediaArea').classList.add('isDragging')
 });
 document.addEventListener('dragend',clearDrag);
 document.addEventListener('dragover',e=>{
   if(!active()||(!drag&&!isExternal(e)))return;
   const area=$('#mediaArea');if(!area)return;
   e.preventDefault();
   const target=targetOf(e),files=!drag&&isExternal(e),canImport=files&&!!e.target.closest('#mediaArea main');
   if(e.target.closest('.showGroups')&&!area.classList.contains('groupsOpen'))toggle();
   const old=$('.dragGroup');
   if(old!==target){old?.classList.remove('dragGroup');target?.classList.add('dragGroup')}
   area.classList.toggle('fileTarget',canImport);
   e.dataTransfer.dropEffect=target||canImport?'copy':'none'
 });
 document.addEventListener('dragleave',e=>{
   if(page!=='media')return;
   const t=targetOf(e);
   if(t&&!t.contains(e.relatedTarget))t.classList.remove('dragGroup');
   if(!e.relatedTarget||!e.relatedTarget.closest?.('#mediaArea main'))$('#mediaArea')?.classList.remove('fileTarget')
 });
 document.addEventListener('drop',async e=>{
   if(page!=='media'||(!drag&&!isExternal(e)))return;
   e.preventDefault();
   const keys=drag,id=targetOf(e)?.dataset.group,files=Array.from(e.dataTransfer?.files||[]);
   clearDrag();if(!active())return;
   try{
     if(keys){
       if(!byId.has(id))return;
       const fresh=keys.filter(h=>!direct(h).includes(id));
       if(!fresh.length)return toast('所选素材已在「'+name(id)+'」中');
       await changeLinks(fresh,[id],[],fresh.length+' 份素材已加入「'+name(id)+'」');
       popIn($('.groupRow[data-group="'+id+'"]'))
     }else if(id||e.target.closest('#mediaArea main')){
       if(!files.length)return toast('请拖入本机视频或图片');
       const chosen=await call('choose',{role:'素材'},'读取拖入素材',files);
       if(chosen?.length)await A.batch('',null,null,chosen,id||current())
     }
   }catch(error){err(error)}
 });
 // Modifier selection and keyboard actions stay local to this page and never fire in an editor.
 document.addEventListener('click',e=>{
   if(!active())return;
   const row=e.target.closest('.stockItem');if(!row)return;
   const pick=e.target.closest('.checkAsset');
   if(e.target.closest('button')&&!pick)return;
   const id=row.dataset.id;
   if(e.shiftKey&&lastPick&&cardKey(lastPick)){
     const hashes=$$('.stockItem').map(n=>n.dataset.id);
     const a=hashes.indexOf(lastPick),b=hashes.indexOf(id);
     for(const h of hashes.slice(Math.min(a,b),Math.max(a,b)+1))selected.add(h);
     updateSelection();e.stopImmediatePropagation();e.preventDefault();return
   }
   lastPick=id;
   if((e.ctrlKey||e.shiftKey)&&!pick){
     e.stopImmediatePropagation();e.preventDefault();A.stockPick(id)
   }
 },true);
 document.addEventListener('keydown',e=>{
   if(!active()||e.repeat||e.isComposing)return;
   if(e.key==='Escape'&&drawer){e.preventDefault();toggle();return}
   if(e.target.closest('input,select,textarea,[contenteditable=true]')||e.altKey||e.ctrlKey||e.metaKey)return;
   if(e.key==='Escape'&&selected.size){selected.clear();updateSelection();return}
   const row=e.target.closest('.stockItem'),focus=row?.dataset.id;
   const id=selected.size===1?[...selected][0]:focus;
   if(!id||!assets[id])return;
   if(e.key==='F2'&&!assets[id].trashedAt&&!assets[id].missing){
     e.preventDefault();renameAsset(id)
   }else if(e.key===' '&&(!e.target.closest('button,a')||e.target.closest('.checkAsset'))&&(!focus||id===focus)){
     e.preventDefault();e.stopImmediatePropagation();stockOpen(id)
   }
 },true);
 Object.assign(A,{
   groupToggle:toggle,groupSelect:pick,groupAssign:assign,groupOut:removeHere,groupCollect:collect,
   groupEdit:id=>manage(id),groupNew:intent=>manage('',intent),groupSave:saveGroup,
   groupChild:(id,b,d)=>newChild(id,d),groupMove:(v,b,d)=>move(v,d),groupDelete:(id,b,d)=>deleteGroup(id,d),
   groupExpand:id=>{
     if(collapsed.has(id))collapsed.delete(id);else collapsed.add(id);
     paint();$('.groupRow[data-group="'+id+'"] .groupExpand')?.focus({preventScroll:true})
   }
 });
 return {reset,leave,rebuild,current,stats,matches,search,pickerSelect,targetSelect,intake,showIntake,
         badge,previewLinks,selectionTools,addExisting,emptyGroup,layout,paint}
})();
