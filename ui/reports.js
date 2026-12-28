'use strict';
const wm=['浏览量','点赞','评论','收藏','分享','转发','弹幕','投币','赞同'],am=['粉丝数','账号累计播放'];
const keySet=x=>x.account?am:wm;
function statsTools(){
 let g=[...new Set(db.summary.map(x=>x.group))];
 let acct=filters.tab==='account';
 return tabs('tab',[['work','作品表现'],['account','账号表现']])+'<span class="gap"></span>'+search('搜索名称或作品 ID')+platformFilter()+select('group',[['','全部分组'],...g.map(x=>[x,x])])+(!acct?select('linked',[['','全部关联状态'],['yes','已关联'],['no','待关联']]):'')
}
function reports(){
 if(!db.summary.length)return `<div class="panel empty">${tile('file-spreadsheet')}<h2>从立记导入采集记录</h2><p>选择立记导出的 .xlsx 工作簿。可以一次选择多份，先预览识别结果，再确认入库。</p>${importBtn()}</div>
 <div class="three mt">${[['layers','保留每次采集','已导入的同一条采集记录会更新，不会重复累加。'],['link-2','关联本地作品','按平台和唯一作品 ID 匹配。仅标题相似的记录需手动确认。'],['chart-column','区分两类数据','作品浏览量与账号累计播放分别统计，可按平台和分组筛选。']].map(([i,h,d])=>`<div class="panel pad libcard">${tile(i)}<h3>${h}</h3><p>${d}</p></div>`).join('')}</div>`;
 let acct=filters.tab==='account',keys=acct?am:wm,k=keys.includes(filters.metric)?filters.metric:keys[0];
 let rows=db.summary.filter(s=>s.account===acct&&(!filters.p||s.p===filters.p)&&(!filters.group||s.group===filters.group)&&(acct||!filters.linked||((filters.linked==='yes')===!!s.work))&&match(filters.q,s.name,s.remote,s.series,s.group,works[s.work]?.title));
 if(!rows.length)return none();
 let totals=[...new Set(rows.map(s=>s.p))].map(p=>[p,total(rows.filter(s=>s.p===p),k)]).filter(([p,n])=>n!=null).sort((a,b)=>b[1]-a[1]);
 let cards=acct?stat('user-round','账号记录',rows.length)+stat('users','粉丝数',fmt(total(rows,am[0])))+stat('eye','账号累计播放',fmt(total(rows,am[1]))):keys.slice(0,4).map((m,j)=>stat(['eye','chart-column','message-square','archive'][j],m,fmt(total(rows,m)))).join('');
 let approx=rows.some(s=>s.approx);
 let head=`<div class="${acct?'three':'four'} mb">${cards}</div><div class="panel pad mb"><div class="row mb"><h3>平台对比</h3>${select('metric',keys.map(m=>[m,m]),k)}</div>
 <div class="column">${totals.map(([p,n])=>`<div class="rank">${plat(p)}<div class="bar"><i style="width:${n*100/(totals[0][1]||1)}%"></i></div><b>${fmt(n)}</b></div>`).join('')||'<small>筛选范围内没有这个指标的读数。</small>'}</div>
 <p class="sub mt">${acct?'同组同平台取最近有效值。跨平台粉丝可能重合，账号播放不计入作品浏览量。':'同一分组和平台内按作品 ID 去重，每项优先取后台最近有效值，再补公开页。'} 缺失显示为 —。${approx?'部分记录含约数。':''}</p></div>`;
 let sort=filters.sort;
 if(sort==='metric')rows.sort((a,b)=>(b.data[k]??-1)-(a.data[k]??-1));
 return head+`<div class="row mb"><h3>${acct?'账号':'作品'}明细　<span class="sub">${rows.length} 条</span></h3>${select('sort',[['latest','最近采集优先'],['metric','按'+k+'从高到低']])}</div>`+paginate(rows,part=>table(acct?['账号 / 分组','平台','粉丝数','累计播放','最近采集','明细']:['平台作品 / 分组','平台','浏览量','点赞','评论','收藏','本地作品','明细'],part.map(s=>{
   let w=works[s.work];
   return `<tr><td><div class="sname" style="max-width:clamp(145px,16vw,310px)"><b class="ellipsis" title="${esc(s.name)}">${esc(s.name)}</b><div class="sub ellipsis">${esc(s.group)}${acct?'':' · '+esc(s.kind)}${s.approx?' · 含约数':''}</div></div></td><td>${plat(s.p)}</td>${keys.slice(0,acct?2:4).map(m=>'<td>'+fmt(s.data[m])+'</td>').join('')}<td>${acct?esc(date(s.at)):`<button style="max-width:142px" data-a="bind" data-v="${s.key}" class="link sm" title="${esc(w?.title||'选择本地作品')}">${I(w?'link-2':'plus')}<span class="ellipsis">${esc(w?.title||'关联作品')}</span></button>`}</td><td>${ico('history','history','查看采集历史',s.key)}</td></tr>`
 })))
}
async function inspect(){
 let data=await call('inspect',{},'读取立记工作簿');if(!data)return;
 let body=table(['Excel 文件','读取工作表','有效采集','跳过'],data.docs.map(d=>`<tr><td class="break">${esc(d.name)}</td><td class="nowrap">${esc(d.tab)}</td><td>${fmt(d.count)}</td><td>${fmt(d.skip)}</td></tr>`));
 let legacy=data.docs.some(d=>d.tab==='账号历史');
 modal('导入立记数据',`<div class="four mb">${stat('video','平台作品',data.works)}${stat('user-round','账号',data.accounts)}${stat('plus','新增采集',data.new)}${stat('refresh-cw','重复采集',data.repeat)}</div>${body}
 <div class="chips mt">${data.platforms.map(plat).join('　')}</div><div class="note mt">已排除或无法识别的行会跳过。重复记录按分组、平台、对象、来源和采集时间合并，优先保留规范明细。只导入表中数据，不改变本地发布状态。</div>
 ${legacy?'<div class="note warn">旧版跨平台总览只读取账号历史。如需作品指标，请另外导入同版「作品」报表。</div>':''}`,`<span class="gap"></span>${B('close','','取消')}${B('accept','check','确认导入','primary')}`,720,'','reportPreview')
}
function bind(key){
 let s=db.summary.find(x=>x.key===key);
 if(!db.works.length)return message('还没有本地作品','采集数据已保存在本库。请先在作品库中新建作品，再回来关联。');
 const normalized=t=>t?.normalize('NFKC').toLowerCase().replace(/\s+/g,'');
 const ranks=db.works.map(w=>[w,[s.series,s.name].some(n=>normalized(n)===normalized(w.title))]).sort((a,b)=>b[1]-a[1]);
 let d=modal('关联本地作品',`<div class="row">${plat(s.p)}<span class="sub">${esc(s.group)}　·　${esc(s.remote)}</span></div><h3 class="break mt8">${esc(s.name)}</h3>${s.series?`<div class="sub">共同作品名　${esc(s.series)}</div>`:''}
 <div class="note mt">${s.auto?'已根据平台作品 ID 自动关联。':'选择对应的作品，今后再次导入该平台作品的数据时会沿用关联。'} 仅关联数据，不修改发布进度。</div>
 <label class="search mt mb">${I('search')}<input id="bind-query" placeholder="搜索作品名称或标签" type="search"></label><div id="bind-list"></div>`,`${s.work?B('bindTo','link-2-off','解除关联','basic danger',key+':'):''}<span class="gap"></span>${B('close','','取消')}`,610);
 const update=()=>{
  let items=ranks.filter(([w])=>match($('#bind-query').value,w.title,w.tags));
  $('#bind-list').innerHTML=items.slice(0,60).map(([w,same])=>`<div class="line fileline">${photo(mainFile(w),true)}<div class="gap"><b class="ellipsis">${esc(w.title)}</b><small>${w.kind}　${w.archived?'已归档':w.created.slice(0,10)} ${same?'· 标题一致':''}</small></div>${B('bindTo',w.id===s.work?'check':'link-2',w.id===s.work?'已关联':'关联','sm',key+':'+w.id)}</div>`).join('')+(items.length>60?'<div class="sub mt8">仅展示前 60 条，可搜索完整标题缩小范围。</div>':'')||'<small>没有匹配的作品</small>';observe()
 };
 $('#bind-query').oninput=update;update()
}
async function historyView(key){
 let rows=await call('history',{key}),s=db.summary.find(a=>a.key===key);
 let keys=keySet(s).filter(k=>s.data[k]!=null);
 let body=`<div class="row">${plat(s.p)}<span class="sub">${esc(s.group)}　·　${s.account?'账号记录':esc(s.remote)}</span></div><h3 class="mt8 break">${esc(s.name)}</h3><div class="sub mt8">${esc([s.series,s.account?'':s.kind,s.lang,s.published&&'发布于 '+s.published].filter(Boolean).join('　·　'))}</div>`;
 if(keys.length)body+=`<div class="four mt">${keys.map(k=>stat('',k,fmt(s.data[k]))).join('')}</div>`;
 body+=`<div class="row mt mb"><h3>采集历史 · ${fmt(rows.length)} 次</h3><small>按采集时间倒序，空白指标显示为 —</small></div>`;
 body+=table(['采集时间','来源',...keys],rows.map(r=>`<tr><td class="nowrap">${esc(r.at.slice(0,19))}</td><td class="nowrap">${esc(r.source)}${r.approx?' · 含约数':''}</td>${keys.map(k=>'<td>'+fmt(r.data[k])+'</td>').join('')}</tr>`));
 modal('数据详情',body,`${s.link?B('copyLink','link','复制记录链接','',key):''}<span class="gap"></span>${!s.account?B('bind','link-2',s.work?'更改关联':'关联本地作品','primary',key):''}${B('close','','关闭')}`,930,'','history')
}
Object.assign(A,{inspect,bind,history:historyView,copyLink:key=>copy(db.summary.find(s=>s.key===key).link),
 accept:async(v,b,d)=>{await call('accept',{},'正在写入采集记录');close(d);setDb(await call('state'));nav('stats');if(!db.summary.some(s=>!s.account)){filters.tab='account';tools();list()}toast('采集记录已合并')},
 bindTo:async(v,b,d)=>{let [key,work]=v.split(':');await call('link',{key,work});close(d);close($('#history'));await refresh();toast(work?'已关联本地作品':'已解除关联')}
});
